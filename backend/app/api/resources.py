from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.domain import LearningResource
from app.models.links import ProjectResource, TrackResource
from app.schemas.core import ResourceCreate, ResourceProgressUpdate, ResourceUpdate
from app.services.activity import log_activity
from app.services.recycle_bin import upsert_deleted_item
from app.sync.registry import serialize_model
from app.utils.errors import AppError
from app.utils.validators import check_base_version, utcnow, validate_http_url

router = APIRouter(prefix="/resources", tags=["resources"])


@router.get("")
def list_resources(
    status: str | None = None,
    resource_type: str | None = None,
    category: str | None = None,
    track_id: UUID | None = None,
    project_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(LearningResource).where(
        LearningResource.user_id == ctx.user.id,
        LearningResource.deleted_at.is_(None),
    )
    if status:
        stmt = stmt.where(LearningResource.status == status)
    if resource_type:
        stmt = stmt.where(LearningResource.resource_type == resource_type)
    if category:
        stmt = stmt.where(LearningResource.category == category)
    if track_id:
        stmt = stmt.join(
            TrackResource,
            (TrackResource.resource_id == LearningResource.id)
            & (TrackResource.user_id == ctx.user.id)
            & (TrackResource.track_id == track_id)
            & (TrackResource.deleted_at.is_(None)),
        )
    if project_id:
        stmt = stmt.join(
            ProjectResource,
            (ProjectResource.resource_id == LearningResource.id)
            & (ProjectResource.user_id == ctx.user.id)
            & (ProjectResource.project_id == project_id)
            & (ProjectResource.deleted_at.is_(None)),
        )
    rows = db.execute(
        stmt.order_by(LearningResource.last_studied_at.desc().nullslast(), LearningResource.updated_at.desc())
        .offset(offset)
        .limit(limit)
    ).scalars().all()
    return [serialize_model(r) for r in rows]


@router.post("", status_code=201)
def create_resource(
    payload: ResourceCreate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    now = utcnow()
    res = LearningResource(
        id=payload.id or uuid4(),
        user_id=ctx.user.id,
        title=payload.title.strip(),
        url=validate_http_url(payload.url, "url"),
        resource_type=payload.resource_type,
        category=payload.category,
        creator_platform=payload.creator_platform,
        status=payload.status,
        progress_percent=payload.progress_percent,
        resume_point=payload.resume_point,
        resume_seconds=payload.resume_seconds,
        start_date=payload.start_date,
        last_studied_at=payload.last_studied_at,
        completed_at=now if payload.status == "completed" else None,
        notes=payload.notes,
        next_action=payload.next_action,
        version=1,
        sync_seq=0,
        created_at=now,
        updated_at=now,
    )
    db.add(res)
    db.flush()
    log_activity(
        db,
        user_id=ctx.user.id,
        action_type="resource_added",
        entity_type="resource",
        entity_id=res.id,
        summary=f"Added learning resource: {res.title}",
        occurred_at=now,
    )
    db.commit()
    db.refresh(res)
    return serialize_model(res)


@router.get("/{resource_id}")
def get_resource(
    resource_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = db.execute(
        select(LearningResource).where(
            LearningResource.user_id == ctx.user.id,
            LearningResource.id == resource_id,
            LearningResource.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if res is None:
        raise AppError(status_code=404, code="not_found", message="Learning resource not found.")
    return serialize_model(res)


@router.patch("/{resource_id}")
def update_resource(
    resource_id: UUID,
    payload: ResourceUpdate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = db.execute(
        select(LearningResource).where(
            LearningResource.user_id == ctx.user.id,
            LearningResource.id == resource_id,
            LearningResource.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if res is None:
        raise AppError(status_code=404, code="not_found", message="Learning resource not found.")
    check_base_version(res.version, payload.base_version)

    now = utcnow()
    old_status = res.status
    data = payload.model_dump(exclude_unset=True, exclude={"base_version"})
    if "url" in data:
        data["url"] = validate_http_url(data["url"], "url")
    if "title" in data and data["title"] is not None:
        data["title"] = data["title"].strip()

    for k, v in data.items():
        setattr(res, k, v)

    if res.status == "completed" and old_status != "completed":
        res.completed_at = now
        log_activity(
            db,
            user_id=ctx.user.id,
            action_type="resource_completed",
            entity_type="resource",
            entity_id=res.id,
            summary=f"Completed resource: {res.title}",
            occurred_at=now,
        )
    elif res.status != "completed" and old_status == "completed":
        res.completed_at = None

    if res.status == "paused" and old_status != "paused":
        log_activity(
            db,
            user_id=ctx.user.id,
            action_type="resource_paused",
            entity_type="resource",
            entity_id=res.id,
            summary=f"Paused resource: {res.title}",
            occurred_at=now,
        )

    res.version += 1
    res.updated_at = now
    db.commit()
    db.refresh(res)
    return serialize_model(res)


@router.post("/{resource_id}/progress")
def update_resource_progress(
    resource_id: UUID,
    payload: ResourceProgressUpdate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = db.execute(
        select(LearningResource).where(
            LearningResource.user_id == ctx.user.id,
            LearningResource.id == resource_id,
            LearningResource.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if res is None:
        raise AppError(status_code=404, code="not_found", message="Learning resource not found.")
    check_base_version(res.version, payload.base_version)

    now = utcnow()
    old_pct = res.progress_percent
    res.progress_percent = payload.progress_percent
    if payload.resume_point is not None:
        res.resume_point = payload.resume_point
    if payload.resume_seconds is not None:
        res.resume_seconds = payload.resume_seconds
    if payload.next_action is not None:
        res.next_action = payload.next_action
    res.last_studied_at = now
    if res.status == "not_started" and payload.progress_percent > 0:
        res.status = "in_progress"
    if payload.progress_percent == 100 and res.status != "completed":
        res.status = "completed"
        res.completed_at = now
    res.version += 1
    res.updated_at = now

    log_activity(
        db,
        user_id=ctx.user.id,
        action_type="progress_updated",
        entity_type="resource",
        entity_id=res.id,
        summary=f"Updated {res.title} progress {old_pct}% → {payload.progress_percent}%",
        metadata_json={"old_progress": old_pct, "new_progress": payload.progress_percent, "resume_point": res.resume_point},
        study_minutes=payload.study_minutes,
        occurred_at=now,
    )
    db.commit()
    db.refresh(res)
    return serialize_model(res)


@router.post("/{resource_id}/reopen")
def reopen_resource(
    resource_id: UUID,
    base_version: int | None = Query(default=None, ge=1),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = db.execute(
        select(LearningResource).where(
            LearningResource.user_id == ctx.user.id,
            LearningResource.id == resource_id,
            LearningResource.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if res is None:
        raise AppError(status_code=404, code="not_found", message="Learning resource not found.")
    check_base_version(res.version, base_version)

    now = utcnow()
    res.status = "in_progress"
    res.completed_at = None
    res.last_studied_at = now
    res.version += 1
    res.updated_at = now
    log_activity(
        db,
        user_id=ctx.user.id,
        action_type="resource_resumed",
        entity_type="resource",
        entity_id=res.id,
        summary=f"Reopened resource: {res.title}",
        occurred_at=now,
    )
    db.commit()
    db.refresh(res)
    return serialize_model(res)


@router.delete("/{resource_id}")
def delete_resource(
    resource_id: UUID,
    base_version: int | None = Query(default=None, ge=1),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = db.execute(
        select(LearningResource).where(
            LearningResource.user_id == ctx.user.id,
            LearningResource.id == resource_id,
            LearningResource.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if res is None:
        raise AppError(status_code=404, code="not_found", message="Learning resource not found.")
    check_base_version(res.version, base_version)

    now = utcnow()
    res.deleted_at = now
    res.version += 1
    res.updated_at = now
    upsert_deleted_item(db, user=ctx.user, table_name="learning_resources", obj=res, now=now)
    db.commit()
    return {"status": "deleted", "id": str(resource_id)}
