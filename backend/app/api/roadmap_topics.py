from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.domain import LearningTrack, RoadmapTopic
from app.schemas.core import TopicCreate, TopicUpdate
from app.services.recycle_bin import upsert_deleted_item
from app.sync.registry import serialize_model
from app.utils.errors import AppError
from app.utils.validators import check_base_version, utcnow

router = APIRouter(prefix="/roadmap-topics", tags=["roadmap_topics"])


def _verify_parent_same_track_and_no_cycle(
    db: Session,
    user_id: UUID,
    track_id: UUID,
    topic_id: UUID | None,
    parent_topic_id: UUID | None,
) -> None:
    if parent_topic_id is None:
        return
    if topic_id is not None and parent_topic_id == topic_id:
        raise AppError(
            status_code=422,
            code="validation_error",
            message="A topic cannot be its own parent.",
        )
    parent = db.execute(
        select(RoadmapTopic).where(
            RoadmapTopic.user_id == user_id,
            RoadmapTopic.id == parent_topic_id,
            RoadmapTopic.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if parent is None:
        raise AppError(status_code=404, code="not_found", message="Parent topic not found.")
    if parent.track_id != track_id:
        raise AppError(
            status_code=422,
            code="cross_track_parent",
            message="Parent topic must belong to the same learning track.",
        )
    if topic_id is not None:
        # Walk upward to prevent indirect cycles (A -> B -> A)
        seen: set[UUID] = {topic_id}
        curr: UUID | None = parent.parent_topic_id
        while curr is not None:
            if curr in seen:
                raise AppError(
                    status_code=422,
                    code="cycle_detected",
                    message="Moving this topic would create a circular hierarchy.",
                )
            seen.add(curr)
            curr = db.execute(
                select(RoadmapTopic.parent_topic_id).where(
                    RoadmapTopic.user_id == user_id, RoadmapTopic.id == curr
                )
            ).scalar_one_or_none()


@router.get("")
def list_topics(
    track_id: UUID | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(RoadmapTopic).where(
        RoadmapTopic.user_id == ctx.user.id,
        RoadmapTopic.deleted_at.is_(None),
    )
    if track_id:
        stmt = stmt.where(RoadmapTopic.track_id == track_id)
    rows = db.execute(
        stmt.order_by(RoadmapTopic.sort_order.asc(), RoadmapTopic.created_at.asc())
        .offset(offset)
        .limit(limit)
    ).scalars().all()
    return [serialize_model(r) for r in rows]


@router.post("", status_code=201)
def create_topic(
    payload: TopicCreate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    track = db.execute(
        select(LearningTrack.id).where(
            LearningTrack.user_id == ctx.user.id,
            LearningTrack.id == payload.track_id,
            LearningTrack.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if track is None:
        raise AppError(status_code=404, code="not_found", message="Learning track not found.")

    _verify_parent_same_track_and_no_cycle(
        db, ctx.user.id, payload.track_id, None, payload.parent_topic_id
    )
    now = utcnow()
    topic = RoadmapTopic(
        id=payload.id or uuid4(),
        user_id=ctx.user.id,
        track_id=payload.track_id,
        parent_topic_id=payload.parent_topic_id,
        title=payload.title.strip(),
        description=payload.description,
        status=payload.status,
        progress_percent=payload.progress_percent,
        notes=payload.notes,
        next_action=payload.next_action,
        sort_order=payload.sort_order,
        version=1,
        sync_seq=0,
        created_at=now,
        updated_at=now,
    )
    db.add(topic)
    db.commit()
    db.refresh(topic)
    return serialize_model(topic)


@router.get("/{topic_id}")
def get_topic(
    topic_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    topic = db.execute(
        select(RoadmapTopic).where(
            RoadmapTopic.user_id == ctx.user.id,
            RoadmapTopic.id == topic_id,
            RoadmapTopic.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if topic is None:
        raise AppError(status_code=404, code="not_found", message="Roadmap topic not found.")
    return serialize_model(topic)


@router.patch("/{topic_id}")
def update_topic(
    topic_id: UUID,
    payload: TopicUpdate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    topic = db.execute(
        select(RoadmapTopic).where(
            RoadmapTopic.user_id == ctx.user.id,
            RoadmapTopic.id == topic_id,
            RoadmapTopic.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if topic is None:
        raise AppError(status_code=404, code="not_found", message="Roadmap topic not found.")
    check_base_version(topic.version, payload.base_version)

    data = payload.model_dump(exclude_unset=True, exclude={"base_version"})
    if "parent_topic_id" in data:
        _verify_parent_same_track_and_no_cycle(
            db, ctx.user.id, topic.track_id, topic.id, data["parent_topic_id"]
        )
    if "title" in data and data["title"] is not None:
        data["title"] = data["title"].strip()
    for k, v in data.items():
        setattr(topic, k, v)
    topic.version += 1
    topic.updated_at = utcnow()
    db.commit()
    db.refresh(topic)
    return serialize_model(topic)


@router.delete("/{topic_id}")
def delete_topic(
    topic_id: UUID,
    base_version: int | None = Query(default=None, ge=1),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    topic = db.execute(
        select(RoadmapTopic).where(
            RoadmapTopic.user_id == ctx.user.id,
            RoadmapTopic.id == topic_id,
            RoadmapTopic.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if topic is None:
        raise AppError(status_code=404, code="not_found", message="Roadmap topic not found.")
    check_base_version(topic.version, base_version)

    now = utcnow()
    topic.deleted_at = now
    topic.version += 1
    topic.updated_at = now
    upsert_deleted_item(db, user=ctx.user, table_name="roadmap_topics", obj=topic, now=now)
    db.commit()
    return {"status": "deleted", "id": str(topic_id)}
