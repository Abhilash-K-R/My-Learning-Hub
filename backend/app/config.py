from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "My Learning Hub"
    app_env: str = "development"
    allowed_frontend_origin: str = "http://localhost:5173"
    backend_cors_origins: str = "http://localhost:5173"

    # Database & OAuth are intentionally optional during Phase 1 local scaffold.
    database_url: str | None = None
    migration_database_url: str | None = None
    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_redirect_uri: str = "http://localhost:5173/api/auth/callback"
    allowed_google_sub: str | None = None

    session_ttl_hours: int = 168
    session_cookie_secure: bool = False

    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.backend_cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
