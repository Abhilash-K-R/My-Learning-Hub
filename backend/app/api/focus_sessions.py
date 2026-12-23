from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.domain import FocusSession, LearningResource, Task
from app.schemas.core import FocusSessionComplete, FocusSessionCreate
from app.services.activity import log_activity
from app.services.recycle_bin import upsert_deleted_item
from app.sync.registry import serialize_model
from app.utils.errors import AppError
from app.utils.validators import utcnow

router = APIRouter(prefix="/focus-sessions", tags=["focus_sessions"])


def _get_session_or_404(db: Session, user_id: UUID, session_id: UUID) -> FocusSession:
    fs = db.execute(
        select(FocusSession).where(
            FocusSession.user_id == user_id,
            FocusSession.id == session_id,
            FocusSession.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if fs is None:
        raise AppError(status_code=404, code="not_found", message="Focus session not found.")
    return fs


@router.get("")
def list_focus_sessions(
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(FocusSession).where(
        FocusSession.user_id == ctx.user.id, FocusSession.deleted_at.is_(None)
    )
    if status:
        stmt = stmt.where(FocusSession.status == status)
    rows = db.execute(
        stmt.order_by(FocusSession.started_at.desc()).offset(offset).limit(limit)
    ).scalars().all()
    return [serialize_model(r) for r in rows]


@router.post("", status_code=201)
def start_focus_session(
    payload: FocusSessionCreate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.resource_id is not None:
        exists = db.execute(
            select(LearningResource.id).where(
                LearningResource.user_id == ctx.user.id,
                LearningResource.id == payload.resource_id,
                LearningResource.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if exists is None:
            raise AppError(status_code=404, code="not_found", message="Linked resource not found.")
    if payload.task_id is not None:
        exists = db.execute(
            select(Task.id).where(
                Task.user_id == ctx.user.id,
                Task.id == payload.task_id,
                Task.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if exists is None:
            raise AppError(status_code=404, code="not_found", message="Linked task not found.")

    now = utcnow()
    fs = FocusSession(
        id=payload.id or uuid4(),
        user_id=ctx.user.id,
        resource_id=payload.resource_id,
        task_id=payload.task_id,
        objective=payload.objective.strip(),
        status="running",
        started_at=now,
        active_segment_started_at=now,
        elapsed_seconds=0,
        session_notes=payload.session_notes,
        version=1,
        sync_seq=0,
        created_at=now,
        updated_at=now,
    )
    db.add(fs)
    db.commit()
    db.refresh(fs)
    return serialize_model(fs)


@router.get("/{session_id}")
def get_focus_session(
    session_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return serialize_model(_get_session_or_404(db, ctx.user.id, session_id))


@router.post("/{session_id}/pause")
def pause_focus_session(
    session_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fs = _get_session_or_404(db, ctx.user.id, session_id)
    now = utcnow()
    if fs.status == "running" and fs.active_segment_started_at is not None:
        delta = max(0, int((now - fs.active_segment_started_at).total_seconds()))
        fs.elapsed_seconds += delta
        fs.active_segment_started_at = None
    fs.status = "paused"
    fs.version += 1
    fs.updated_at = now
    db.commit()
    db.refresh(fs)
    return serialize_model(fs)


@router.post("/{session_id}/resume")
def resume_focus_session(
    session_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fs = _get_session_or_404(db, ctx.user.id, session_id)
    if fs.status in ("completed", "abandoned"):
        raise AppError(
            status_code=409,
            code="conflict",
            message="Completed or abandoned focus sessions cannot be resumed.",
        )
    now = utcnow()
    if fs.status != "running":
        fs.active_segment_started_at = now
    fs.status = "running"
    fs.version += 1
    fs.updated_at = now
    db.commit()
    db.refresh(fs)
    return serialize_model(fs)


@router.post("/{session_id}/complete")
def complete_focus_session(
    session_id: UUID,
    payload: FocusSessionComplete | None = None,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fs = _get_session_or_404(db, ctx.user.id, session_id)
    now = utcnow()
    if fs.status == "running" and fs.active_segment_started_at is not None:
        delta = max(0, int((now - fs.active_segment_started_at).total_seconds()))
        fs.elapsed_seconds += delta
    fs.active_segment_started_at = None
    fs.status = "completed"
    fs.ended_at = now
    if payload and payload.session_notes is not None:
        fs.session_notes = payload.session_notes
    fs.version += 1
    fs.updated_at = now

    if payload is None or payload.log_activity:
        mins = max(0, fs.elapsed_seconds // 60)
        log_activity(
            db,
            user_id=ctx.user.id,
            action_type="focus_completed",
            entity_type="focus_session",
            entity_id=fs.id,
            summary=f"Completed focus session: {fs.objective}",
            study_minutes=mins,
            occurred_at=now,
        )
    db.commit()
    db.refresh(fs)
    return serialize_model(fs)


@router.delete("/{session_id}")
def delete_focus_session(
    session_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    fs = _get_session_or_404(db, ctx.user.id, session_id)
    now = utcnow()
    fs.deleted_at = now
    fs.active_segment_started_at = None
    fs.version += 1
    fs.updated_at = now
    upsert_deleted_item(db, user=ctx.user, table_name="focus_sessions", obj=fs, now=now)
    db.commit()
    return {"status": "deleted", "id": str(session_id)}
