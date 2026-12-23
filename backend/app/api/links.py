from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.links import (
    ProjectConversation,
    ProjectResource,
    ResourceAccount,
    TaskLink,
    TrackConversation,
    TrackProject,
    TrackResource,
)
from app.sync.registry import serialize_model
from app.utils.errors import AppError
from app.utils.validators import utcnow

router = APIRouter(prefix="/links", tags=["links"])

JOIN_MODELS = {
    "track_resources": TrackResource,
    "track_conversations": TrackConversation,
    "track_projects": TrackProject,
    "project_resources": ProjectResource,
    "project_conversations": ProjectConversation,
    "resource_accounts": ResourceAccount,
    "task_links": TaskLink,
}

PAIR_FIELDS: dict[str, tuple[str, str]] = {
    "track_resources": ("track_id", "resource_id"),
    "track_conversations": ("track_id", "conversation_id"),
    "track_projects": ("track_id", "project_id"),
    "project_resources": ("project_id", "resource_id"),
    "project_conversations": ("project_id", "conversation_id"),
    "resource_accounts": ("resource_id", "account_id"),
}


@router.post("/{join_type}", status_code=201)
def create_link(
    join_type: str,
    payload: dict[str, Any],
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    model = JOIN_MODELS.get(join_type)
    if model is None:
        raise AppError(status_code=404, code="not_found", message=f"Unknown link type '{join_type}'.")

    now = utcnow()
    allowed_fields = {c.name for c in model.__table__.columns} - {
        "id", "user_id", "version", "sync_seq", "created_at", "updated_at", "deleted_at"
    }
    clean = {k: UUID(str(v)) if k.endswith("_id") and v is not None else v for k, v in payload.items() if k in allowed_fields}

    # Return existing active link idempotently when already linked.
    if join_type in PAIR_FIELDS:
        f1, f2 = PAIR_FIELDS[join_type]
        if f1 not in clean or f2 not in clean:
            raise AppError(status_code=422, code="validation_error", message=f"Both {f1} and {f2} are required.")
        existing = db.execute(
            select(model).where(
                model.user_id == ctx.user.id,
                getattr(model, f1) == clean[f1],
                getattr(model, f2) == clean[f2],
                model.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if existing is not None:
            return serialize_model(existing)
    elif join_type == "task_links":
        if "task_id" not in clean:
            raise AppError(status_code=422, code="validation_error", message="task_id is required.")
        target_keys = [k for k in ("resource_id", "project_id", "track_id", "conversation_id", "topic_id") if clean.get(k) is not None]
        if len(target_keys) != 1:
            raise AppError(
                status_code=422,
                code="validation_error",
                message="Exactly one target (resource_id, project_id, track_id, conversation_id, topic_id) is required.",
            )
        tk = target_keys[0]
        existing = db.execute(
            select(TaskLink).where(
                TaskLink.user_id == ctx.user.id,
                TaskLink.task_id == clean["task_id"],
                getattr(TaskLink, tk) == clean[tk],
                TaskLink.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if existing is not None:
            return serialize_model(existing)

    link = model(
        id=UUID(str(payload["id"])) if payload.get("id") else uuid4(),
        user_id=ctx.user.id,
        version=1,
        sync_seq=0,
        created_at=now,
        updated_at=now,
        **clean,
    )
    db.add(link)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status_code=404,
            code="invalid_reference",
            message="One or more linked entities do not exist or are not accessible.",
        ) from exc
    db.refresh(link)
    return serialize_model(link)


@router.delete("/{join_type}/{link_id}")
def delete_link(
    join_type: str,
    link_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    model = JOIN_MODELS.get(join_type)
    if model is None:
        raise AppError(status_code=404, code="not_found", message=f"Unknown link type '{join_type}'.")

    link = db.execute(
        select(model).where(
            model.user_id == ctx.user.id,
            model.id == link_id,
            model.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if link is None:
        raise AppError(status_code=404, code="not_found", message="Link not found.")

    # Soft-delete link row ONLY — linked entities remain completely untouched!
    now = utcnow()
    link.deleted_at = now
    link.version += 1
    link.updated_at = now
    db.commit()
    return {"status": "unlinked", "id": str(link_id)}
