from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.streams import ActivityLog
from app.schemas.core import ActivityCreate
from app.sync.registry import serialize_model
from app.utils.validators import utcnow

router = APIRouter(prefix="/activity", tags=["activity"])


@router.get("")
def list_activity(
    entity_type: str | None = None,
    entity_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Read immutable append-only Activity Timeline (no edit/delete endpoints)."""
    stmt = select(ActivityLog).where(ActivityLog.user_id == ctx.user.id)
    if entity_type:
        stmt = stmt.where(ActivityLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(ActivityLog.entity_id == entity_id)
    rows = db.execute(
        stmt.order_by(ActivityLog.occurred_at.desc()).offset(offset).limit(limit)
    ).scalars().all()
    return [serialize_model(r) for r in rows]


@router.post("", status_code=201)
def create_manual_activity(
    payload: ActivityCreate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Append a manual study log entry to the immutable Activity Timeline."""
    entry = ActivityLog(
        id=payload.id or uuid4(),
        user_id=ctx.user.id,
        action_type=payload.action_type.strip(),
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        summary=payload.summary.strip(),
        metadata_json=payload.metadata_json,
        study_minutes=payload.study_minutes,
        occurred_at=payload.occurred_at or utcnow(),
        sync_seq=0,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return serialize_model(entry)
