import base64
import hashlib
import hmac
import secrets
from urllib.parse import urlparse


def generate_opaque_token(nbytes: int = 32) -> str:
    """Return a URL-safe CSPRNG token (default 256 bits of entropy)."""
    return secrets.token_urlsafe(nbytes)


def sha256_hex(value: str) -> str:
    """Hash sensitive opaque tokens with SHA-256 before storing in PostgreSQL."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    """Constant-time string comparison to avoid timing side channels."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def generate_pkce_pair() -> tuple[str, str]:
    """Generate RFC 7636 PKCE (code_verifier, S256 code_challenge)."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def extract_origin(url: str | None) -> str | None:
    """Extract normalized scheme://host[:port] origin from an Origin or Referer header."""
    if not url:
        return None
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}".lower()


def is_safe_relative_redirect(target: str | None) -> bool:
    """Allow only same-origin relative paths (prevents open redirect attacks)."""
    if not target:
        return False
    return target.startswith("/") and not target.startswith("//") and "\\" not in target
