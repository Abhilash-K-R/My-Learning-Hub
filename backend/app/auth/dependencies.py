from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import constant_time_equals, extract_origin, sha256_hex
from app.config import Settings, get_settings
from app.database.session import get_db
from app.models.identity import User, UserSession
from app.utils.errors import AppError

SESSION_COOKIE_NAME = "mlh_session"
CSRF_COOKIE_NAME = "mlh_csrf"
OAUTH_TX_COOKIE_NAME = "mlh_oauth_tx"
STATE_CHANGING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass(frozen=True)
class AuthenticatedContext:
    user: User
    session: UserSession


def _validate_request_origin(request: Request, settings: Settings) -> None:
    expected = extract_origin(settings.allowed_frontend_origin)
    origin = extract_origin(request.headers.get("origin"))
    if origin is None:
        origin = extract_origin(request.headers.get("referer"))
    if not expected or not origin or not constant_time_equals(origin, expected):
        raise AppError(
            status_code=403,
            code="csrf_invalid",
            message="Request origin is not allowed.",
        )


def get_current_context(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedContext:
    """Validate opaque `mlh_session` cookie, expiry, single-user `ALLOWED_GOOGLE_SUB`, and CSRF."""
    raw_session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_session_token:
        raise AppError(
            status_code=401,
            code="unauthenticated",
            message="Authentication required. Please sign in.",
        )

    token_hash = sha256_hex(raw_session_token)
    now = datetime.now(timezone.utc)

    row = db.execute(
        select(UserSession, User)
        .join(User, User.id == UserSession.user_id)
        .where(UserSession.token_hash == token_hash)
    ).first()

    if row is None:
        raise AppError(
            status_code=401,
            code="unauthenticated",
            message="Session is invalid or has been revoked. Please sign in again.",
        )

    session_obj, user_obj = row
    if session_obj.expires_at <= now:
        db.delete(session_obj)
        db.commit()
        raise AppError(
            status_code=401,
            code="unauthenticated",
            message="Session has expired. Please sign in again.",
        )

    # Enforce single authorized user on EVERY authenticated request.
    if not settings.allowed_google_sub or not constant_time_equals(
        user_obj.google_sub, settings.allowed_google_sub
    ):
        raise AppError(
            status_code=403,
            code="unauthorized_user",
            message="This Google account is not authorized to access My Learning Hub.",
        )

    # Enforce Origin + double-submit CSRF token on every state-changing method.
    if request.method.upper() in STATE_CHANGING_METHODS:
        _validate_request_origin(request, settings)
        csrf_header = request.headers.get("x-csrf-token")
        csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
        if not csrf_header or not csrf_cookie:
            raise AppError(
                status_code=403,
                code="csrf_invalid",
                message="Missing CSRF token.",
            )
        if not constant_time_equals(csrf_header, csrf_cookie) or not constant_time_equals(
            sha256_hex(csrf_header), session_obj.csrf_token_hash
        ):
            raise AppError(
                status_code=403,
                code="csrf_invalid",
                message="Invalid CSRF token.",
            )

    session_obj.last_used_at = now
    db.commit()
    return AuthenticatedContext(user=user_obj, session=session_obj)
