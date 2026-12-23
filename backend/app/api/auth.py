from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    CSRF_COOKIE_NAME,
    OAUTH_TX_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    AuthenticatedContext,
    get_current_context,
)
from app.auth.oidc import (
    build_google_auth_url,
    exchange_code_for_tokens,
    fetch_google_jwks,
    verify_google_id_token,
)
from app.auth.security import (
    constant_time_equals,
    generate_opaque_token,
    generate_pkce_pair,
    is_safe_relative_redirect,
    sha256_hex,
)
from app.config import Settings, get_settings
from app.database.session import get_db
from app.models.identity import User, UserSession
from app.schemas.auth import UpdatePreferencesRequest, UserProfileResponse
from app.utils.errors import AppError

router = APIRouter(prefix="/auth", tags=["auth"])


def _cookie_secure(settings: Settings) -> bool:
    return settings.session_cookie_secure or settings.app_env.lower() == "production"


def _set_auth_cookies(
    response: Response,
    settings: Settings,
    raw_session_token: str,
    raw_csrf_token: str,
    max_age_seconds: int,
) -> None:
    secure = _cookie_secure(settings)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_session_token,
        max_age=max_age_seconds,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    # Non-HttpOnly double-submit CSRF token read by frontend and echoed in X-CSRF-Token.
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=raw_csrf_token,
        max_age=max_age_seconds,
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    secure = _cookie_secure(settings)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/", httponly=True, secure=secure, samesite="lax")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/", httponly=False, secure=secure, samesite="lax")


def _encode_oauth_tx(state: str, nonce: str, verifier: str, next_path: str) -> str:
    return f"{state}.{nonce}.{verifier}.{next_path}"


def _decode_oauth_tx(raw: str | None) -> tuple[str, str, str, str] | None:
    if not raw:
        return None
    parts = raw.split(".", 3)
    if len(parts) != 4:
        return None
    state, nonce, verifier, next_path = parts
    if not state or not nonce or not verifier or not is_safe_relative_redirect(next_path):
        return None
    return state, nonce, verifier, next_path


@router.get("/login")
async def login(
    next_path: str = Query(default="/", alias="next"),
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    """Start Google OAuth 2.0 Authorization Code + PKCE flow."""
    safe_next = next_path if is_safe_relative_redirect(next_path) else "/"
    state = generate_opaque_token(24)
    nonce = generate_opaque_token(24)
    code_verifier, code_challenge = generate_pkce_pair()

    auth_url = build_google_auth_url(
        settings=settings,
        state=state,
        nonce=nonce,
        code_challenge=code_challenge,
    )
    redirect = RedirectResponse(url=auth_url, status_code=302)
    redirect.set_cookie(
        key=OAUTH_TX_COOKIE_NAME,
        value=_encode_oauth_tx(state, nonce, code_verifier, safe_next),
        max_age=600,
        httponly=True,
        secure=_cookie_secure(settings),
        samesite="lax",
        path="/api/auth/callback",
    )
    return redirect


@router.get("/callback")
async def oauth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    """Verify Google OIDC callback, enforce ALLOWED_GOOGLE_SUB, and issue hashed session."""
    if error:
        raise AppError(
            status_code=401,
            code="oauth_denied",
            message="Google Sign-In was cancelled or denied.",
        )

    tx = _decode_oauth_tx(request.cookies.get(OAUTH_TX_COOKIE_NAME))
    if not tx or not code or not state:
        raise AppError(
            status_code=401,
            code="invalid_oauth_state",
            message="Missing or invalid OAuth transaction state. Please sign in again.",
        )

    expected_state, expected_nonce, code_verifier, safe_next = tx
    if not constant_time_equals(state, expected_state):
        raise AppError(
            status_code=401,
            code="invalid_oauth_state",
            message="OAuth state mismatch. Please sign in again.",
        )

    if not settings.allowed_google_sub or not settings.google_client_id:
        raise AppError(
            status_code=503,
            code="oauth_not_configured",
            message="Single-user Google authorization is not configured on this server.",
        )

    token_data = await exchange_code_for_tokens(settings, code=code, code_verifier=code_verifier)
    jwks = await fetch_google_jwks()
    claims = verify_google_id_token(
        id_token=token_data["id_token"],
        jwks=jwks,
        expected_client_id=settings.google_client_id,
        expected_nonce=expected_nonce,
    )

    google_sub = str(claims["sub"])
    # Authorize strictly by Google's immutable `sub`, NEVER by email alone.
    if not constant_time_equals(google_sub, settings.allowed_google_sub):
        raise AppError(
            status_code=403,
            code="unauthorized_user",
            message="This Google account is not authorized to access My Learning Hub.",
        )

    now = datetime.now(timezone.utc)
    user = db.execute(select(User).where(User.google_sub == google_sub)).scalar_one_or_none()
    if user is None:
        user = User(
            google_sub=google_sub,
            email=str(claims["email"]).strip().lower(),
            full_name=str(claims.get("name") or claims["email"]).strip(),
            avatar_url=claims.get("picture"),
            last_login_at=now,
        )
        db.add(user)
        db.flush()
    else:
        user.email = str(claims["email"]).strip().lower()
        if claims.get("name"):
            user.full_name = str(claims["name"]).strip()
        if claims.get("picture"):
            user.avatar_url = str(claims["picture"])
        user.last_login_at = now
        user.updated_at = now

    raw_session_token = generate_opaque_token(32)
    raw_csrf_token = generate_opaque_token(32)
    ttl_seconds = max(3600, settings.session_ttl_hours * 3600)
    expires_at = now + timedelta(seconds=ttl_seconds)

    user_session = UserSession(
        user_id=user.id,
        token_hash=sha256_hex(raw_session_token),
        csrf_token_hash=sha256_hex(raw_csrf_token),
        device_label=(request.headers.get("user-agent") or "")[:120] or None,
        expires_at=expires_at,
        last_used_at=now,
    )
    db.add(user_session)
    db.commit()

    redirect = RedirectResponse(url=safe_next, status_code=302)
    redirect.delete_cookie(OAUTH_TX_COOKIE_NAME, path="/api/auth/callback")
    _set_auth_cookies(redirect, settings, raw_session_token, raw_csrf_token, ttl_seconds)
    return redirect


@router.get("/me", response_model=UserProfileResponse)
def get_me(ctx: AuthenticatedContext = Depends(get_current_context)) -> UserProfileResponse:
    """Return the authenticated owner's profile & session expiry."""
    return UserProfileResponse(
        id=ctx.user.id,
        email=ctx.user.email,
        full_name=ctx.user.full_name,
        avatar_url=ctx.user.avatar_url,
        timezone=ctx.user.timezone,
        weekly_review_day=ctx.user.weekly_review_day,
        recycle_bin_retention_days=ctx.user.recycle_bin_retention_days,
        notification_prefs=ctx.user.notification_prefs,
        session_expires_at=ctx.session.expires_at,
    )


@router.patch("/me/preferences", response_model=UserProfileResponse)
def update_preferences(
    payload: UpdatePreferencesRequest,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Update allowed profile/preference fields only (immutable id & google_sub rejected)."""
    user = ctx.user
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.timezone is not None:
        try:
            ZoneInfo(payload.timezone)
        except ZoneInfoNotFoundError as exc:
            raise AppError(
                status_code=422,
                code="validation_error",
                message="Invalid IANA timezone.",
                details=[{"field": "timezone", "issue": "Unknown timezone identifier"}],
            ) from exc
        user.timezone = payload.timezone
    if payload.weekly_review_day is not None:
        user.weekly_review_day = payload.weekly_review_day
    if payload.recycle_bin_retention_days is not None:
        user.recycle_bin_retention_days = payload.recycle_bin_retention_days
    if payload.notification_prefs is not None:
        user.notification_prefs = payload.notification_prefs

    user.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        avatar_url=user.avatar_url,
        timezone=user.timezone,
        weekly_review_day=user.weekly_review_day,
        recycle_bin_retention_days=user.recycle_bin_retention_days,
        notification_prefs=user.notification_prefs,
        session_expires_at=ctx.session.expires_at,
    )


@router.post("/logout")
def logout(
    response: Response,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Revoke the current server-side session and clear auth/CSRF cookies."""
    db.delete(ctx.session)
    db.commit()
    _clear_auth_cookies(response, settings)
    return {"status": "revoked"}


@router.post("/logout-all")
def logout_all(
    response: Response,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    """Revoke every active server-side session belonging to the authorized user."""
    result = db.execute(delete(UserSession).where(UserSession.user_id == ctx.user.id))
    db.commit()
    _clear_auth_cookies(response, settings)
    return {"status": "all_revoked", "revoked_count": result.rowcount or 0}
