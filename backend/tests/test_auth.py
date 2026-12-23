"""Phase 2 comprehensive authentication, session, CSRF & ownership tests.

Uses a real ephemeral RSA keypair and RS256 JWTs signed like Google's ID tokens,
mocking ONLY Google's HTTP endpoints while exercising the REAL FastAPI routes,
security checks, CSRF/Origin validation, and live PostgreSQL 17.12 (`mlh_app`).
"""
import json
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import select

from app.api import auth as auth_module
from app.auth.dependencies import CSRF_COOKIE_NAME, SESSION_COOKIE_NAME
from app.auth.security import sha256_hex
from app.config import Settings, get_settings
from app.database.session import get_session_factory
from app.main import create_app
from app.models.identity import User, UserSession

TEST_CLIENT_ID = "test-google-client-id.apps.googleusercontent.com"
TEST_CLIENT_SECRET = "test-google-secret-local-only"
TEST_ALLOWED_SUB = "112233445566778899001"
TEST_FRONTEND_ORIGIN = "http://localhost:5173"
TEST_REDIRECT_URI = "http://localhost:5173/api/auth/callback"


def _generate_rsa_jwk(kid: str = "test-kid-1"):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk["kid"] = kid
    public_jwk["use"] = "sig"
    public_jwk["alg"] = "RS256"
    return private_key, {"keys": [public_jwk]}, kid


def _sign_id_token(
    private_key,
    kid: str,
    *,
    sub: str = TEST_ALLOWED_SUB,
    email: str = "owner@example.test",
    name: str = "Owner User",
    email_verified: bool = True,
    iss: str = "https://accounts.google.com",
    aud: str = TEST_CLIENT_ID,
    nonce: str = "nonce-placeholder",
    exp_offset: int = 3600,
) -> str:
    now = int(time.time())
    payload = {
        "iss": iss,
        "aud": aud,
        "sub": sub,
        "email": email,
        "email_verified": email_verified,
        "name": name,
        "nonce": nonce,
        "iat": now,
        "exp": now + exp_offset,
    }
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": kid})


@pytest.fixture(scope="module")
def rsa_keys():
    return _generate_rsa_jwk("test-kid-1")


@pytest.fixture(scope="module")
def wrong_rsa_key():
    priv, _, _ = _generate_rsa_jwk("test-kid-1")
    return priv


def _test_settings(*, prod: bool = False) -> Settings:
    base = get_settings()
    return base.model_copy(
        update={
            "app_env": "production" if prod else "development",
            "allowed_frontend_origin": TEST_FRONTEND_ORIGIN,
            "backend_cors_origins": TEST_FRONTEND_ORIGIN,
            "google_client_id": TEST_CLIENT_ID,
            "google_client_secret": TEST_CLIENT_SECRET,
            "google_redirect_uri": TEST_REDIRECT_URI,
            "allowed_google_sub": TEST_ALLOWED_SUB,
            "session_cookie_secure": prod,
            "session_ttl_hours": 24,
        }
    )


@pytest.fixture()
def auth_client(monkeypatch):
    base = get_settings()
    if not base.database_url or not base.migration_database_url:
        pytest.skip("PostgreSQL env vars not configured")

    settings = _test_settings(prod=False)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings

    client = TestClient(app, base_url=TEST_FRONTEND_ORIGIN, follow_redirects=False)
    yield client, settings

    # Clean up test user(s) created under TEST_ALLOWED_SUB as mlh_migrator
    mig_dsn = base.migration_database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(mig_dsn, autocommit=True) as conn:
        conn.execute(
            "DELETE FROM public.users WHERE google_sub = %s OR google_sub LIKE %s",
            (TEST_ALLOWED_SUB, "other-sub-%"),
        )


def _start_login_and_get_state_nonce(client: TestClient) -> tuple[str, str]:
    resp = client.get("/api/auth/login?next=/")
    assert resp.status_code == 302
    parsed = urlparse(resp.headers["location"])
    qs = parse_qs(parsed.query)
    assert qs["code_challenge_method"] == ["S256"]
    assert "code_challenge" in qs
    return qs["state"][0], qs["nonce"][0]


def _mock_google(monkeypatch, id_token: str, jwks: dict) -> None:
    async def fake_exchange(settings, code, code_verifier):
        assert code == "valid-code"
        assert len(code_verifier) >= 40
        return {"id_token": id_token}

    async def fake_jwks():
        return jwks

    monkeypatch.setattr(auth_module, "exchange_code_for_tokens", fake_exchange)
    monkeypatch.setattr(auth_module, "fetch_google_jwks", fake_jwks)


def _complete_login(client: TestClient, monkeypatch, rsa_keys, **token_overrides):
    priv, jwks, kid = rsa_keys
    state, nonce = _start_login_and_get_state_nonce(client)
    token_overrides.setdefault("nonce", nonce)
    id_token = _sign_id_token(priv, kid, **token_overrides)
    _mock_google(monkeypatch, id_token, jwks)
    resp = client.get(f"/api/auth/callback?code=valid-code&state={state}")
    return resp


def test_health_db_endpoint(auth_client) -> None:
    client, _ = auth_client
    resp = client.get("/api/health/db")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "db": "connected"}


def test_successful_login_hashed_session_and_cookie_attrs(auth_client, monkeypatch, rsa_keys) -> None:
    client, _ = auth_client
    resp = _complete_login(client, monkeypatch, rsa_keys)
    assert resp.status_code == 302
    assert resp.headers["location"] == "/"

    set_cookies = resp.headers.get_list("set-cookie")
    session_hdr = next(c for c in set_cookies if c.startswith(f"{SESSION_COOKIE_NAME}="))
    csrf_hdr = next(c for c in set_cookies if c.startswith(f"{CSRF_COOKIE_NAME}="))
    assert "HttpOnly" in session_hdr
    assert "SameSite=lax" in session_hdr.replace("Lax", "lax")
    assert "HttpOnly" not in csrf_hdr
    assert "SameSite=lax" in csrf_hdr.replace("Lax", "lax")

    raw_session = client.cookies.get(SESSION_COOKIE_NAME)
    raw_csrf = client.cookies.get(CSRF_COOKIE_NAME)
    assert raw_session and raw_csrf

    # Verify DB stores ONLY SHA-256 hashes (never raw tokens!)
    db = get_session_factory()()
    try:
        sess = db.execute(
            select(UserSession).where(UserSession.token_hash == sha256_hex(raw_session))
        ).scalar_one()
        assert sess.token_hash != raw_session
        assert sess.csrf_token_hash == sha256_hex(raw_csrf)
        assert sess.csrf_token_hash != raw_csrf
    finally:
        db.close()

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "owner@example.test"


def test_production_cookies_include_secure_flag(monkeypatch, rsa_keys) -> None:
    base = get_settings()
    if not base.database_url or not base.migration_database_url:
        pytest.skip("PostgreSQL env vars not configured")

    prod_settings = _test_settings(prod=True).model_copy(
        update={
            "allowed_frontend_origin": "https://mlh.pages.dev",
            "google_redirect_uri": "https://mlh.pages.dev/api/auth/callback",
        }
    )
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: prod_settings
    client = TestClient(app, base_url="https://mlh.pages.dev", follow_redirects=False)

    try:
        resp = _complete_login(client, monkeypatch, rsa_keys)
        assert resp.status_code == 302
        for c in resp.headers.get_list("set-cookie"):
            if c.startswith(f"{SESSION_COOKIE_NAME}=") or c.startswith(f"{CSRF_COOKIE_NAME}="):
                assert "Secure" in c
    finally:
        mig_dsn = base.migration_database_url.replace("postgresql+psycopg://", "postgresql://", 1)
        with psycopg.connect(mig_dsn, autocommit=True) as conn:
            conn.execute("DELETE FROM public.users WHERE google_sub = %s", (TEST_ALLOWED_SUB,))


def test_invalid_state_rejected(auth_client, monkeypatch, rsa_keys) -> None:
    client, _ = auth_client
    priv, jwks, kid = rsa_keys
    _start_login_and_get_state_nonce(client)
    id_token = _sign_id_token(priv, kid, nonce="any")
    _mock_google(monkeypatch, id_token, jwks)
    resp = client.get("/api/auth/callback?code=valid-code&state=wrong-state")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "invalid_oauth_state"


def test_invalid_nonce_rejected(auth_client, monkeypatch, rsa_keys) -> None:
    client, _ = auth_client
    resp = _complete_login(client, monkeypatch, rsa_keys, nonce="wrong-nonce")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "invalid_nonce"


def test_invalid_issuer_rejected(auth_client, monkeypatch, rsa_keys) -> None:
    client, _ = auth_client
    resp = _complete_login(client, monkeypatch, rsa_keys, iss="https://evil.example.com")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "invalid_issuer"


def test_invalid_audience_rejected(auth_client, monkeypatch, rsa_keys) -> None:
    client, _ = auth_client
    resp = _complete_login(client, monkeypatch, rsa_keys, aud="wrong-client-id")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "invalid_audience"


def test_invalid_signature_rejected(auth_client, monkeypatch, rsa_keys, wrong_rsa_key) -> None:
    client, _ = auth_client
    _, jwks, kid = rsa_keys
    state, nonce = _start_login_and_get_state_nonce(client)
    bad_token = _sign_id_token(wrong_rsa_key, kid, nonce=nonce)
    _mock_google(monkeypatch, bad_token, jwks)
    resp = client.get(f"/api/auth/callback?code=valid-code&state={state}")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "invalid_id_token"


def test_expired_id_token_rejected(auth_client, monkeypatch, rsa_keys) -> None:
    client, _ = auth_client
    resp = _complete_login(client, monkeypatch, rsa_keys, exp_offset=-120)
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "expired_id_token"


def test_unapproved_google_sub_rejected_even_with_same_email(
    auth_client, monkeypatch, rsa_keys
) -> None:
    """NEVER authorize by email alone — different `sub` must get 403."""
    client, _ = auth_client
    resp = _complete_login(
        client,
        monkeypatch,
        rsa_keys,
        sub="other-sub-999999",
        email="owner@example.test",
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "unauthorized_user"


def test_unverified_email_rejected(auth_client, monkeypatch, rsa_keys) -> None:
    client, _ = auth_client
    resp = _complete_login(client, monkeypatch, rsa_keys, email_verified=False)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "email_not_verified"


def test_missing_authentication_rejected(auth_client) -> None:
    client, _ = auth_client
    resp = client.get("/api/auth/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthenticated"


def test_csrf_and_origin_enforcement(auth_client, monkeypatch, rsa_keys) -> None:
    client, _ = auth_client
    assert _complete_login(client, monkeypatch, rsa_keys).status_code == 302
    csrf = client.cookies.get(CSRF_COOKIE_NAME)

    # Missing Origin -> 403
    r1 = client.patch(
        "/api/auth/me/preferences",
        json={"full_name": "Nope"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r1.status_code == 403
    assert r1.json()["error"]["code"] == "csrf_invalid"

    # Bad Origin -> 403
    r2 = client.patch(
        "/api/auth/me/preferences",
        json={"full_name": "Nope"},
        headers={"Origin": "https://evil.example.com", "X-CSRF-Token": csrf},
    )
    assert r2.status_code == 403

    # Missing X-CSRF-Token -> 403
    r3 = client.patch(
        "/api/auth/me/preferences",
        json={"full_name": "Nope"},
        headers={"Origin": TEST_FRONTEND_ORIGIN},
    )
    assert r3.status_code == 403

    # Wrong X-CSRF-Token -> 403
    r4 = client.patch(
        "/api/auth/me/preferences",
        json={"full_name": "Nope"},
        headers={"Origin": TEST_FRONTEND_ORIGIN, "X-CSRF-Token": "wrong-token"},
    )
    assert r4.status_code == 403

    # Immutable field rejected by Pydantic extra="forbid" -> 422
    r5 = client.patch(
        "/api/auth/me/preferences",
        json={"google_sub": "tamper"},
        headers={"Origin": TEST_FRONTEND_ORIGIN, "X-CSRF-Token": csrf},
    )
    assert r5.status_code == 422

    # Valid Origin + CSRF + allowed field -> 200
    r6 = client.patch(
        "/api/auth/me/preferences",
        json={"full_name": "Verified Owner", "timezone": "Asia/Kolkata"},
        headers={"Origin": TEST_FRONTEND_ORIGIN, "X-CSRF-Token": csrf},
    )
    assert r6.status_code == 200
    assert r6.json()["full_name"] == "Verified Owner"


def test_session_expiration_and_revocation_and_logout(auth_client, monkeypatch, rsa_keys) -> None:
    client, _ = auth_client
    assert _complete_login(client, monkeypatch, rsa_keys).status_code == 302
    csrf = client.cookies.get(CSRF_COOKIE_NAME)
    raw_session = client.cookies.get(SESSION_COOKIE_NAME)

    # Logout revokes session server-side
    logout_resp = client.post(
        "/api/auth/logout",
        headers={"Origin": TEST_FRONTEND_ORIGIN, "X-CSRF-Token": csrf},
    )
    assert logout_resp.status_code == 200
    assert logout_resp.json() == {"status": "revoked"}

    # Re-sending old revoked cookie must fail with 401
    client.cookies.set(SESSION_COOKIE_NAME, raw_session)
    assert client.get("/api/auth/me").status_code == 401

    # Fresh login, then expire session in DB
    client.cookies.clear()
    assert _complete_login(client, monkeypatch, rsa_keys).status_code == 302
    expired_token = client.cookies.get(SESSION_COOKIE_NAME)
    db = get_session_factory()()
    try:
        sess = db.execute(
            select(UserSession).where(UserSession.token_hash == sha256_hex(expired_token))
        ).scalar_one()
        sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    finally:
        db.close()

    assert client.get("/api/auth/me").status_code == 401


def test_authenticated_user_cannot_switch_to_other_sub(auth_client, monkeypatch, rsa_keys) -> None:
    """Even a pre-existing DB session for another user `sub` is rejected with 403."""
    client, _ = auth_client
    db = get_session_factory()()
    other_sub = f"other-sub-{uuid4()}"
    raw_tok = f"tok-{uuid4()}"
    try:
        other_user = User(
            google_sub=other_sub,
            email="other@example.test",
            full_name="Other User",
        )
        db.add(other_user)
        db.flush()
        db.add(
            UserSession(
                user_id=other_user.id,
                token_hash=sha256_hex(raw_tok),
                csrf_token_hash=sha256_hex("csrf-other"),
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
        )
        db.commit()
    finally:
        db.close()

    client.cookies.set(SESSION_COOKIE_NAME, raw_tok)
    resp = client.get("/api/auth/me")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "unauthorized_user"
