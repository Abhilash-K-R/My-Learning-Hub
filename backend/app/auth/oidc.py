import json
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from jwt.algorithms import RSAAlgorithm

from app.auth.security import constant_time_equals
from app.config import Settings
from app.utils.errors import AppError

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_ENDPOINT = "https://www.googleapis.com/oauth2/v3/certs"
ALLOWED_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}


def build_google_auth_url(
    settings: Settings,
    state: str,
    nonce: str,
    code_challenge: str,
) -> str:
    """Build the Google OAuth 2.0 Authorization Code + PKCE redirect URL."""
    if not settings.google_client_id:
        raise AppError(
            status_code=503,
            code="oauth_not_configured",
            message="Google Sign-In is not configured on this server yet.",
        )
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}"


async def exchange_code_for_tokens(
    settings: Settings,
    code: str,
    code_verifier: str,
) -> dict[str, Any]:
    """Exchange Google authorization code server-to-server using PKCE verifier."""
    if not settings.google_client_id or not settings.google_client_secret:
        raise AppError(
            status_code=503,
            code="oauth_not_configured",
            message="Google Sign-In is not configured on this server yet.",
        )
    payload = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.google_redirect_uri,
        "client_id": settings.google_client_id,
        "client_secret": settings.google_client_secret,
        "code_verifier": code_verifier,
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(GOOGLE_TOKEN_ENDPOINT, data=payload)
    except httpx.HTTPError as exc:
        raise AppError(
            status_code=502,
            code="upstream_unavailable",
            message="Unable to reach Google authentication servers. Please try again.",
        ) from exc

    if resp.status_code != 200:
        raise AppError(
            status_code=401,
            code="invalid_oauth_code",
            message="Google authorization code exchange failed. Please sign in again.",
        )
    data = resp.json()
    if not data.get("id_token"):
        raise AppError(
            status_code=401,
            code="missing_id_token",
            message="Google did not return an ID token.",
        )
    return data


async def fetch_google_jwks() -> dict[str, Any]:
    """Fetch Google's public JWKS keys for RS256 ID token verification."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(GOOGLE_JWKS_ENDPOINT)
            resp.raise_for_status()
            return resp.json()
    except httpx.HTTPError as exc:
        raise AppError(
            status_code=502,
            code="upstream_unavailable",
            message="Unable to verify Google signing keys right now.",
        ) from exc


def verify_google_id_token(
    id_token: str,
    jwks: dict[str, Any],
    expected_client_id: str,
    expected_nonce: str,
) -> dict[str, Any]:
    """Strictly verify RS256 signature, issuer, audience, expiry, nonce & email_verified."""
    try:
        header = jwt.get_unverified_header(id_token)
    except jwt.PyJWTError as exc:
        raise AppError(
            status_code=401,
            code="invalid_id_token",
            message="Malformed Google ID token header.",
        ) from exc

    kid = header.get("kid")
    alg = header.get("alg")
    if alg != "RS256" or not kid:
        raise AppError(
            status_code=401,
            code="invalid_id_token",
            message="Unsupported ID token algorithm or missing key ID.",
        )

    matching_jwk = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
    if not matching_jwk:
        raise AppError(
            status_code=401,
            code="invalid_id_token",
            message="Signing key not found in Google JWKS.",
        )

    public_key = RSAAlgorithm.from_jwk(json.dumps(matching_jwk))

    try:
        claims = jwt.decode(
            id_token,
            key=public_key,
            algorithms=["RS256"],
            audience=expected_client_id,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError(
            status_code=401,
            code="expired_id_token",
            message="Google ID token has expired. Please sign in again.",
        ) from exc
    except jwt.InvalidAudienceError as exc:
        raise AppError(
            status_code=401,
            code="invalid_audience",
            message="Google ID token audience mismatch.",
        ) from exc
    except jwt.PyJWTError as exc:
        raise AppError(
            status_code=401,
            code="invalid_id_token",
            message="Google ID token verification failed.",
        ) from exc

    issuer = claims.get("iss")
    if issuer not in ALLOWED_ISSUERS:
        raise AppError(
            status_code=401,
            code="invalid_issuer",
            message="Google ID token issuer is not trusted.",
        )

    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not constant_time_equals(token_nonce, expected_nonce):
        raise AppError(
            status_code=401,
            code="invalid_nonce",
            message="Google ID token nonce validation failed.",
        )

    if claims.get("email_verified") is not True:
        raise AppError(
            status_code=403,
            code="email_not_verified",
            message="Your Google account email must be verified.",
        )

    if not claims.get("sub") or not claims.get("email"):
        raise AppError(
            status_code=401,
            code="invalid_id_token",
            message="Google ID token is missing required identity claims.",
        )

    return claims
