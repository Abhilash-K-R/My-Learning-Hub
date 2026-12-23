from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserProfileResponse(BaseModel):
    id: UUID
    email: str
    full_name: str
    avatar_url: str | None
    timezone: str
    weekly_review_day: int
    recycle_bin_retention_days: int
    notification_prefs: dict[str, Any]
    session_expires_at: datetime


class UpdatePreferencesRequest(BaseModel):
    """Strict allowlist: forbids unknown fields including `id`, `google_sub`, `created_at`."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    weekly_review_day: int | None = Field(default=None, ge=0, le=6)
    recycle_bin_retention_days: int | None = Field(default=None, ge=7, le=365)
    notification_prefs: dict[str, Any] | None = None
