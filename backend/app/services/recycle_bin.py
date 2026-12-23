from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import RoadmapTopic
from app.models.identity import User
from app.models.sync import DeletedItem
from app.sync.registry import RECYCLE_BIN_ENTITY_TYPES, extract_display_title, serialize_model


def upsert_deleted_item(
    db: Session,
    *,
    user: User,
    table_name: str,
    obj: Any,
    now: datetime,
    extra_snapshot: dict[str, Any] | None = None,
) -> DeletedItem:
    singular = RECYCLE_BIN_ENTITY_TYPES[table_name]
    purge_after = now + timedelta(days=user.recycle_bin_retention_days)
    snapshot = serialize_model(obj)
    if extra_snapshot:
        snapshot.update(extra_snapshot)
    title = extract_display_title(table_name, obj)

    existing = db.execute(
        select(DeletedItem).where(
            DeletedItem.user_id == user.id,
            DeletedItem.entity_type == singular,
            DeletedItem.entity_id == obj.id,
        )
    ).scalar_one_or_none()
    if existing is None:
        item = DeletedItem(
            user_id=user.id,
            entity_type=singular,
            entity_id=obj.id,
            display_title=title,
            snapshot_json=snapshot,
            deleted_at=now,
            purge_after=purge_after,
            sync_seq=0,
        )
        db.add(item)
        return item

    existing.display_title = title
    existing.snapshot_json = snapshot
    existing.deleted_at = now
    existing.purge_after = purge_after
    return existing


def remove_deleted_item(
    db: Session,
    *,
    user_id: UUID,
    table_name: str,
    entity_id: UUID,
) -> None:
    singular = RECYCLE_BIN_ENTITY_TYPES[table_name]
    existing = db.execute(
        select(DeletedItem).where(
            DeletedItem.user_id == user_id,
            DeletedItem.entity_type == singular,
            DeletedItem.entity_id == entity_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        db.delete(existing)


def soft_delete_track_group(
    db: Session,
    *,
    user: User,
    track: Any,
    now: datetime,
) -> dict[str, Any]:
    """Soft-delete a learning track AND its active child roadmap_topics as ONE deletion group."""
    active_topics = db.execute(
        select(RoadmapTopic).where(
            RoadmapTopic.user_id == user.id,
            RoadmapTopic.track_id == track.id,
            RoadmapTopic.deleted_at.is_(None),
        )
    ).scalars().all()

    grouped_topics = [
        {
            "id": str(t.id),
            "parent_topic_id": str(t.parent_topic_id) if t.parent_topic_id else None,
            "title": t.title,
        }
        for t in active_topics
    ]

    for t in active_topics:
        t.deleted_at = now
        t.version += 1
        t.updated_at = now

    track.deleted_at = now
    track.version += 1
    track.updated_at = now

    upsert_deleted_item(
        db,
        user=user,
        table_name="learning_tracks",
        obj=track,
        now=now,
        extra_snapshot={
            "grouped_topic_ids": [str(t.id) for t in active_topics],
            "grouped_topics_hierarchy": grouped_topics,
        },
    )
    return {"grouped_topics_count": len(active_topics)}
