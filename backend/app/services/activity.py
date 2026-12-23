from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.streams import ActivityLog
from app.utils.validators import utcnow


def log_activity(
    db: Session,
    *,
    user_id: UUID,
    action_type: str,
    summary: str,
    entity_type: str | None = None,
    entity_id: UUID | None = None,
    metadata_json: dict[str, Any] | None = None,
    study_minutes: int | None = None,
    occurred_at: datetime | None = None,
) -> ActivityLog:
    """Append an immutable meaningful activity event (trigger assigns sync_seq)."""
    entry = ActivityLog(
        user_id=user_id,
        action_type=action_type,
        entity_type=entity_type,
        entity_id=entity_id,
        summary=summary,
        metadata_json=metadata_json or {},
        study_minutes=study_minutes,
        occurred_at=occurred_at or utcnow(),
        sync_seq=0,
    )
    db.add(entry)
    return entry
