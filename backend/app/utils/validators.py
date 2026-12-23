from datetime import datetime, timezone
from urllib.parse import urlparse

from app.utils.errors import AppError


def validate_http_url(url: str | None, field_name: str = "url") -> str | None:
    """Allow only http:// or https:// URLs (blocks javascript:, data:, file:, etc.)."""
    if url is None:
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise AppError(
            status_code=422,
            code="validation_error",
            message=f"{field_name} must be a valid http:// or https:// URL.",
            details=[{"field": field_name, "issue": "Only http:// and https:// URLs are allowed"}],
        )
    return cleaned


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def check_base_version(current_version: int, base_version: int | None) -> None:
    """Enforce optimistic locking when a client provides `base_version`."""
    if base_version is not None and current_version != base_version:
        raise AppError(
            status_code=409,
            code="conflict",
            message=(
                f"Version conflict: expected version {base_version}, "
                f"but server is at version {current_version}."
            ),
            details=[
                {
                    "field": "base_version",
                    "issue": f"server_version={current_version}",
                }
            ],
        )
