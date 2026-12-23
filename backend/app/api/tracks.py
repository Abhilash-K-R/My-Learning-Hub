from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.domain import (
    AIConversation,
    LearningResource,
    LearningTrack,
    Project,
    RoadmapTopic,
)
from app.models.links import TrackConversation, TrackProject, TrackResource
from app.schemas.core import TrackCreate, TrackUpdate
from app.services.recycle_bin import soft_delete_track_group
from app.sync.registry import serialize_model
from app.utils.errors import AppError
from app.utils.validators import check_base_version, utcnow

router = APIRouter(prefix="/tracks", tags=["tracks"])


@router.get("")
def list_tracks(
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(LearningTrack).where(
        LearningTrack.user_id == ctx.user.id,
        LearningTrack.deleted_at.is_(None),
    )
    if status:
        stmt = stmt.where(LearningTrack.status == status)
    rows = db.execute(
        stmt.order_by(LearningTrack.sort_order.asc(), LearningTrack.created_at.asc())
        .offset(offset)
        .limit(limit)
    ).scalars().all()
    return [serialize_model(r) for r in rows]


@router.post("", status_code=201)
def create_track(
    payload: TrackCreate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    now = utcnow()
    track = LearningTrack(
        id=payload.id or uuid4(),
        user_id=ctx.user.id,
        title=payload.title.strip(),
        description=payload.description,
        color_hex=payload.color_hex,
        status=payload.status,
        progress_percent=payload.progress_percent,
        sort_order=payload.sort_order,
        version=1,
        sync_seq=0,
        created_at=now,
        updated_at=now,
    )
    db.add(track)
    db.commit()
    db.refresh(track)
    return serialize_model(track)


@router.get("/{track_id}")
def get_track(
    track_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    track = db.execute(
        select(LearningTrack).where(
            LearningTrack.user_id == ctx.user.id,
            LearningTrack.id == track_id,
            LearningTrack.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if track is None:
        raise AppError(status_code=404, code="not_found", message="Learning track not found.")

    topics = db.execute(
        select(RoadmapTopic)
        .where(
            RoadmapTopic.user_id == ctx.user.id,
            RoadmapTopic.track_id == track_id,
            RoadmapTopic.deleted_at.is_(None),
        )
        .order_by(RoadmapTopic.sort_order.asc(), RoadmapTopic.created_at.asc())
    ).scalars().all()

    resources = db.execute(
        select(LearningResource)
        .join(
            TrackResource,
            (TrackResource.resource_id == LearningResource.id)
            & (TrackResource.user_id == ctx.user.id)
            & (TrackResource.track_id == track_id)
            & (TrackResource.deleted_at.is_(None)),
        )
        .where(LearningResource.user_id == ctx.user.id, LearningResource.deleted_at.is_(None))
    ).scalars().all()

    conversations = db.execute(
        select(AIConversation)
        .join(
            TrackConversation,
            (TrackConversation.conversation_id == AIConversation.id)
            & (TrackConversation.user_id == ctx.user.id)
            & (TrackConversation.track_id == track_id)
            & (TrackConversation.deleted_at.is_(None)),
        )
        .where(AIConversation.user_id == ctx.user.id, AIConversation.deleted_at.is_(None))
    ).scalars().all()

    projects = db.execute(
        select(Project)
        .join(
            TrackProject,
            (TrackProject.project_id == Project.id)
            & (TrackProject.user_id == ctx.user.id)
            & (TrackProject.track_id == track_id)
            & (TrackProject.deleted_at.is_(None)),
        )
        .where(Project.user_id == ctx.user.id, Project.deleted_at.is_(None))
    ).scalars().all()

    data = serialize_model(track)
    data["topics"] = [serialize_model(t) for t in topics]
    data["resources"] = [serialize_model(r) for r in resources]
    data["conversations"] = [serialize_model(c) for c in conversations]
    data["projects"] = [serialize_model(p) for p in projects]
    return data


@router.patch("/{track_id}")
def update_track(
    track_id: UUID,
    payload: TrackUpdate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    track = db.execute(
        select(LearningTrack).where(
            LearningTrack.user_id == ctx.user.id,
            LearningTrack.id == track_id,
            LearningTrack.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if track is None:
        raise AppError(status_code=404, code="not_found", message="Learning track not found.")
    check_base_version(track.version, payload.base_version)

    data = payload.model_dump(exclude_unset=True, exclude={"base_version"})
    if "title" in data and data["title"] is not None:
        data["title"] = data["title"].strip()
    for k, v in data.items():
        setattr(track, k, v)
    track.version += 1
    track.updated_at = utcnow()
    db.commit()
    db.refresh(track)
    return serialize_model(track)


@router.delete("/{track_id}")
def delete_track(
    track_id: UUID,
    base_version: int | None = Query(default=None, ge=1),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    track = db.execute(
        select(LearningTrack).where(
            LearningTrack.user_id == ctx.user.id,
            LearningTrack.id == track_id,
            LearningTrack.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if track is None:
        raise AppError(status_code=404, code="not_found", message="Learning track not found.")
    check_base_version(track.version, base_version)

    # Single deletion group: soft-deletes track + child roadmap_topics under ONE deleted_items entry.
    # Linked resources, conversations, projects, and tasks remain 100% untouched!
    meta = soft_delete_track_group(db, user=ctx.user, track=track, now=utcnow())
    db.commit()
    return {"status": "deleted", "id": str(track_id), **meta}
