from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.domain import RoadmapTopic
from app.models.sync import DeletedItem
from app.sync.registry import MUTABLE_ENTITY_MODELS, RECYCLE_BIN_ENTITY_TYPES, serialize_model
from app.utils.errors import AppError
from app.utils.validators import utcnow

router = APIRouter(prefix="/recycle-bin", tags=["recycle_bin"])

SINGULAR_TO_TABLE = {v: k for k, v in RECYCLE_BIN_ENTITY_TYPES.items()}


def _purge_single_deleted_item(db: Session, user_id: UUID, item: DeletedItem) -> dict[str, Any]:
    table_name = SINGULAR_TO_TABLE.get(item.entity_type)
    model = MUTABLE_ENTITY_MODELS.get(table_name or "")
    if model is None:
        db.delete(item)
        return {"entity_type": item.entity_type, "entity_id": str(item.entity_id)}

    target = db.execute(
        select(model).where(model.user_id == user_id, model.id == item.entity_id)
    ).scalar_one_or_none()

    if target is not None:
        if table_name == "learning_tracks":
            # Delete grouped child roadmap_topics first (track FK is ON DELETE RESTRICT).
            # Linked resources, conversations, projects, and tasks SURVIVE untouched!
            # Delete children bottom-up (leaves first) to respect parent FK RESTRICT.
            remaining = list(
                db.execute(
                    select(RoadmapTopic).where(
                        RoadmapTopic.user_id == user_id, RoadmapTopic.track_id == target.id
                    )
                ).scalars().all()
            )
            while remaining:
                parent_ids = {t.parent_topic_id for t in remaining if t.parent_topic_id is not None}
                leaves = [t for t in remaining if t.id not in parent_ids]
                if not leaves:
                    leaves = remaining  # defensive break if malformed cycle
                for leaf in leaves:
                    db.delete(leaf)
                    db.flush()
                leaf_ids = {t.id for t in leaves}
                remaining = [t for t in remaining if t.id not in leaf_ids]

        elif table_name == "roadmap_topics":
            # Explicit reparenting transaction: promote direct children to grandparent G (or NULL).
            grandparent_id = target.parent_topic_id
            children = db.execute(
                select(RoadmapTopic).where(
                    RoadmapTopic.user_id == user_id,
                    RoadmapTopic.parent_topic_id == target.id,
                )
            ).scalars().all()
            for child in children:
                child.parent_topic_id = grandparent_id
                child.version += 1
                child.updated_at = utcnow()
            db.flush()

        # Hard-delete target (SECURITY DEFINER trigger emits sync_tombstones automatically!)
        db.delete(target)
        db.flush()

    db.delete(item)
    return {"entity_type": item.entity_type, "entity_id": str(item.entity_id)}


@router.get("")
def list_recycle_bin(
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.execute(
        select(DeletedItem)
        .where(DeletedItem.user_id == ctx.user.id)
        .order_by(DeletedItem.deleted_at.desc())
    ).scalars().all()
    results = []
    for r in rows:
        data = serialize_model(r)
        grouped = (r.snapshot_json or {}).get("grouped_topic_ids")
        if isinstance(grouped, list):
            data["grouped_topics_count"] = len(grouped)
        results.append(data)
    return results


@router.post("/{deleted_item_id}/restore")
def restore_recycle_bin_item(
    deleted_item_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    item = db.execute(
        select(DeletedItem).where(
            DeletedItem.user_id == ctx.user.id, DeletedItem.id == deleted_item_id
        )
    ).scalar_one_or_none()
    if item is None:
        raise AppError(status_code=404, code="not_found", message="Recycle Bin item not found.")

    table_name = SINGULAR_TO_TABLE.get(item.entity_type)
    model = MUTABLE_ENTITY_MODELS.get(table_name or "")
    if model is None:
        raise AppError(status_code=400, code="bad_request", message="Unsupported Recycle Bin entity.")

    target = db.execute(
        select(model).where(model.user_id == ctx.user.id, model.id == item.entity_id)
    ).scalar_one_or_none()
    if target is None:
        db.delete(item)
        db.commit()
        raise AppError(status_code=404, code="not_found", message="Original record no longer exists.")

    now = utcnow()
    target.deleted_at = None
    target.version += 1
    target.updated_at = now

    restored_topics = 0
    if table_name == "learning_tracks":
        grouped_ids = (item.snapshot_json or {}).get("grouped_topic_ids") or []
        if grouped_ids:
            uuid_ids = [UUID(str(gid)) for gid in grouped_ids]
            topics = db.execute(
                select(RoadmapTopic).where(
                    RoadmapTopic.user_id == ctx.user.id,
                    RoadmapTopic.track_id == target.id,
                    RoadmapTopic.id.in_(uuid_ids),
                )
            ).scalars().all()
            for t in topics:
                t.deleted_at = None
                t.version += 1
                t.updated_at = now
                restored_topics += 1
    elif table_name == "reminders":
        # Avoid spamming missed past reminders upon restore.
        if target.remind_at < now and target.status in ("scheduled", "snoozed"):
            target.status = "missed"

    # Deleting `deleted_items` triggers SECURITY DEFINER tombstone so other devices drop it from bin!
    db.delete(item)
    db.commit()
    return {
        "status": "restored",
        "entity_type": item.entity_type,
        "entity_id": str(item.entity_id),
        "restored_topics_count": restored_topics,
    }


@router.delete("/{deleted_item_id}")
def purge_recycle_bin_item(
    deleted_item_id: UUID,
    confirm: bool = Query(default=False),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not confirm:
        raise AppError(
            status_code=400,
            code="confirmation_required",
            message="Pass confirm=true to permanently delete this record.",
        )
    item = db.execute(
        select(DeletedItem).where(
            DeletedItem.user_id == ctx.user.id, DeletedItem.id == deleted_item_id
        )
    ).scalar_one_or_none()
    if item is None:
        raise AppError(status_code=404, code="not_found", message="Recycle Bin item not found.")

    purged = _purge_single_deleted_item(db, ctx.user.id, item)
    db.commit()
    return {"status": "purged", **purged}


@router.post("/empty")
def empty_recycle_bin(
    payload: dict[str, Any],
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.get("confirm") is not True:
        raise AppError(
            status_code=400,
            code="confirmation_required",
            message="Explicit confirm=true is required to empty the Recycle Bin.",
        )
    items = db.execute(
        select(DeletedItem).where(DeletedItem.user_id == ctx.user.id)
    ).scalars().all()
    count = 0
    for item in items:
        _purge_single_deleted_item(db, ctx.user.id, item)
        count += 1
    db.commit()
    return {"status": "emptied", "purged_count": count}
