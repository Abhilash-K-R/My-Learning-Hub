"""Core transactional offline-sync engine implementing Draft v1.5 guarantees.

Key invariants:
- `enforce_user_sync_seq()` PostgreSQL trigger acquires exclusive per-user advisory
  lock and assigns monotonic `sync_seq` on EVERY INSERT/UPDATE.
- `GET /api/sync/pull` runs inside an explicit `READ COMMITTED` transaction holding
  `pg_advisory_xact_lock_shared` until the query finishes and commits.
- Original op key `K1` is cached verbatim in `sync_operations` and stops retrying on conflict.
- Conflict resolution uses a BRAND-NEW key `K2` stored in BOTH `sync_operations`
  (`operation_type = 'resolve_conflict'`) AND `sync_conflicts.resolution_idempotency_key`.
- Stale-again resolution marks C1 as `resolved` / `superseded` and opens C2.
- Application code NEVER inserts into `sync_tombstones` directly (SECURITY DEFINER trigger).
"""
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.identity import User
from app.models.sync import DeletedItem, SyncConflict, SyncOperation, SyncTombstone
from app.schemas.sync import (
    SyncConflictResolveRequest,
    SyncOperationIn,
    SyncPullChange,
    SyncPullResponse,
    SyncPushResultItem,
    SyncTombstoneOut,
)
from app.sync.registry import (
    ALL_PULL_MODELS,
    MUTABLE_ENTITY_MODELS,
    RECYCLE_BIN_ENTITY_TYPES,
    extract_display_title,
    filter_mutable_fields,
    serialize_model,
)
from app.utils.errors import AppError


def _lock_user_exclusive(db: Session, user_id: UUID) -> None:
    db.execute(
        text("SELECT pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(:uid, 0))"),
        {"uid": str(user_id)},
    )


def _upsert_deleted_item(db: Session, user: User, entity_type: str, obj: Any, now: datetime) -> None:
    singular = RECYCLE_BIN_ENTITY_TYPES.get(entity_type)
    if not singular:
        return
    purge_after = now + timedelta(days=user.recycle_bin_retention_days)
    existing = db.execute(
        select(DeletedItem).where(
            DeletedItem.user_id == user.id,
            DeletedItem.entity_type == singular,
            DeletedItem.entity_id == obj.id,
        )
    ).scalar_one_or_none()
    snapshot = serialize_model(obj)
    title = extract_display_title(entity_type, obj)
    if existing is None:
        db.add(
            DeletedItem(
                user_id=user.id,
                entity_type=singular,
                entity_id=obj.id,
                display_title=title,
                snapshot_json=snapshot,
                deleted_at=now,
                purge_after=purge_after,
                sync_seq=0,  # overwritten by enforce_user_sync_seq() trigger
            )
        )
    else:
        existing.display_title = title
        existing.snapshot_json = snapshot
        existing.deleted_at = now
        existing.purge_after = purge_after


def _remove_deleted_item(db: Session, user_id: UUID, entity_type: str, entity_id: UUID) -> None:
    singular = RECYCLE_BIN_ENTITY_TYPES.get(entity_type)
    if not singular:
        return
    existing = db.execute(
        select(DeletedItem).where(
            DeletedItem.user_id == user_id,
            DeletedItem.entity_type == singular,
            DeletedItem.entity_id == entity_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        db.delete(existing)


def _record_operation(
    db: Session,
    *,
    user_id: UUID,
    device_id: UUID,
    idempotency_key: UUID,
    entity_type: str,
    entity_id: UUID,
    operation_type: str,
    base_version: int | None,
    resulting_version: int | None,
    result_status: str,
    response_payload: dict[str, Any],
) -> None:
    db.add(
        SyncOperation(
            user_id=user_id,
            device_id=device_id,
            idempotency_key=idempotency_key,
            entity_type=entity_type,
            entity_id=entity_id,
            operation_type=operation_type,
            base_version=base_version,
            resulting_version=resulting_version,
            result_status=result_status,
            response_payload=response_payload,
        )
    )


def _process_single_op(
    db: Session,
    user: User,
    device_id: UUID,
    op: SyncOperationIn,
) -> SyncPushResultItem:
    """Process one operation inside its own SAVEPOINT so partial batch failures stay isolated."""
    # 1. Check idempotency ledger BEFORE acquiring/modifying rows.
    existing_op = db.execute(
        select(SyncOperation).where(
            SyncOperation.user_id == user.id,
            SyncOperation.idempotency_key == op.idempotency_key,
        )
    ).scalar_one_or_none()
    if existing_op is not None:
        return SyncPushResultItem.model_validate(existing_op.response_payload)

    now = datetime.now(timezone.utc)

    # Allow idempotent append-only create for manual activity_logs
    if op.entity_type == "activity_logs":
        if op.operation_type != "create":
            payload = {
                "idempotency_key": str(op.idempotency_key),
                "status": "rejected",
                "error": {
                    "code": "append_only",
                    "message": "activity_logs is append-only and supports create only.",
                },
            }
            _record_operation(
                db,
                user_id=user.id,
                device_id=device_id,
                idempotency_key=op.idempotency_key,
                entity_type=op.entity_type,
                entity_id=op.entity_id,
                operation_type=op.operation_type,
                base_version=op.base_version,
                resulting_version=None,
                result_status="rejected",
                response_payload=payload,
            )
            return SyncPushResultItem.model_validate(payload)

    model = MUTABLE_ENTITY_MODELS.get(op.entity_type) or (
        ALL_PULL_MODELS.get("activity_logs") if op.entity_type == "activity_logs" else None
    )
    if model is None:
        payload = {
            "idempotency_key": str(op.idempotency_key),
            "status": "rejected",
            "error": {
                "code": "unsupported_entity",
                "message": f"Entity '{op.entity_type}' is not writable via sync push.",
            },
        }
        _record_operation(
            db,
            user_id=user.id,
            device_id=device_id,
            idempotency_key=op.idempotency_key,
            entity_type=op.entity_type,
            entity_id=op.entity_id,
            operation_type=op.operation_type,
            base_version=op.base_version,
            resulting_version=None,
            result_status="rejected",
            response_payload=payload,
        )
        return SyncPushResultItem.model_validate(payload)

    try:
        with db.begin_nested():
            _lock_user_exclusive(db, user.id)
            current = db.execute(
                select(model).where(model.user_id == user.id, model.id == op.entity_id)
            ).scalar_one_or_none()

            if op.operation_type == "create":
                if current is not None:
                    server_data = serialize_model(current)
                    conflict = SyncConflict(
                        user_id=user.id,
                        device_id=device_id,
                        idempotency_key=op.idempotency_key,
                        entity_type=op.entity_type,
                        entity_id=op.entity_id,
                        local_base_version=1,
                        server_version=getattr(current, "version", 1),
                        local_payload=op.payload,
                        server_payload=server_data,
                        status="open",
                    )
                    db.add(conflict)
                    db.flush()
                    resp = {
                        "idempotency_key": str(op.idempotency_key),
                        "status": "conflict",
                        "conflict_id": str(conflict.id),
                        "server_version": getattr(current, "version", 1),
                        "server_payload": server_data,
                    }
                    _record_operation(
                        db,
                        user_id=user.id,
                        device_id=device_id,
                        idempotency_key=op.idempotency_key,
                        entity_type=op.entity_type,
                        entity_id=op.entity_id,
                        operation_type=op.operation_type,
                        base_version=op.base_version,
                        resulting_version=None,
                        result_status="conflict",
                        response_payload=resp,
                    )
                    return SyncPushResultItem.model_validate(resp)

                fields = filter_mutable_fields(model, op.payload)
                kwargs: dict[str, Any] = {
                    "id": op.entity_id,
                    "user_id": user.id,
                    "sync_seq": 0,  # overwritten by enforce_user_sync_seq() trigger
                    **fields,
                }
                if op.entity_type in MUTABLE_ENTITY_MODELS:
                    kwargs.setdefault("version", 1)
                    kwargs.setdefault("created_at", now)
                    kwargs.setdefault("updated_at", now)
                new_obj = model(**kwargs)
                db.add(new_obj)
                db.flush()
                db.refresh(new_obj)
                rec = serialize_model(new_obj)
                res_ver = getattr(new_obj, "version", None)
                resp = {
                    "idempotency_key": str(op.idempotency_key),
                    "status": "applied",
                    "resulting_version": res_ver,
                    "sync_seq": new_obj.sync_seq,
                    "record": rec,
                }
                _record_operation(
                    db,
                    user_id=user.id,
                    device_id=device_id,
                    idempotency_key=op.idempotency_key,
                    entity_type=op.entity_type,
                    entity_id=op.entity_id,
                    operation_type=op.operation_type,
                    base_version=op.base_version,
                    resulting_version=res_ver,
                    result_status="applied",
                    response_payload=resp,
                )
                return SyncPushResultItem.model_validate(resp)

            # Non-create operations: update, delete, restore
            if current is None:
                resp = {
                    "idempotency_key": str(op.idempotency_key),
                    "status": "conflict" if op.operation_type == "restore" else "rejected",
                    "error": {
                        "code": "not_found",
                        "message": "Record no longer exists on the server (it may have been purged).",
                    },
                }
                _record_operation(
                    db,
                    user_id=user.id,
                    device_id=device_id,
                    idempotency_key=op.idempotency_key,
                    entity_type=op.entity_type,
                    entity_id=op.entity_id,
                    operation_type=op.operation_type,
                    base_version=op.base_version,
                    resulting_version=None,
                    result_status=resp["status"],
                    response_payload=resp,
                )
                return SyncPushResultItem.model_validate(resp)

            if op.base_version is None or current.version != op.base_version:
                server_data = serialize_model(current)
                conflict = SyncConflict(
                    user_id=user.id,
                    device_id=device_id,
                    idempotency_key=op.idempotency_key,
                    entity_type=op.entity_type,
                    entity_id=op.entity_id,
                    local_base_version=op.base_version or 0,
                    server_version=current.version,
                    local_payload=op.payload,
                    server_payload=server_data,
                    status="open",
                )
                db.add(conflict)
                db.flush()
                resp = {
                    "idempotency_key": str(op.idempotency_key),
                    "status": "conflict",
                    "conflict_id": str(conflict.id),
                    "server_version": current.version,
                    "server_payload": server_data,
                }
                _record_operation(
                    db,
                    user_id=user.id,
                    device_id=device_id,
                    idempotency_key=op.idempotency_key,
                    entity_type=op.entity_type,
                    entity_id=op.entity_id,
                    operation_type=op.operation_type,
                    base_version=op.base_version,
                    resulting_version=None,
                    result_status="conflict",
                    response_payload=resp,
                )
                return SyncPushResultItem.model_validate(resp)

            if op.operation_type == "update":
                fields = filter_mutable_fields(model, op.payload)
                for key, val in fields.items():
                    setattr(current, key, val)
                current.version += 1
                current.updated_at = now
            elif op.operation_type == "delete":
                current.deleted_at = now
                current.version += 1
                current.updated_at = now
                _upsert_deleted_item(db, user, op.entity_type, current, now)
            elif op.operation_type == "restore":
                current.deleted_at = None
                current.version += 1
                current.updated_at = now
                _remove_deleted_item(db, user.id, op.entity_type, current.id)

            db.flush()
            db.refresh(current)
            rec = serialize_model(current)
            resp = {
                "idempotency_key": str(op.idempotency_key),
                "status": "applied",
                "resulting_version": current.version,
                "sync_seq": current.sync_seq,
                "record": rec,
            }
            _record_operation(
                db,
                user_id=user.id,
                device_id=device_id,
                idempotency_key=op.idempotency_key,
                entity_type=op.entity_type,
                entity_id=op.entity_id,
                operation_type=op.operation_type,
                base_version=op.base_version,
                resulting_version=current.version,
                result_status="applied",
                response_payload=resp,
            )
            return SyncPushResultItem.model_validate(resp)
    except (IntegrityError, ValueError, TypeError) as exc:
        err_msg = str(getattr(exc, "orig", exc)).splitlines()[0][:240]
        resp = {
            "idempotency_key": str(op.idempotency_key),
            "status": "rejected",
            "error": {"code": "integrity_error", "message": err_msg},
        }
        _record_operation(
            db,
            user_id=user.id,
            device_id=device_id,
            idempotency_key=op.idempotency_key,
            entity_type=op.entity_type,
            entity_id=op.entity_id,
            operation_type=op.operation_type,
            base_version=op.base_version,
            resulting_version=None,
            result_status="rejected",
            response_payload=resp,
        )
        return SyncPushResultItem.model_validate(resp)


def push_operations(
    db: Session,
    user: User,
    device_id: UUID,
    operations: list[SyncOperationIn],
) -> list[SyncPushResultItem]:
    results = [_process_single_op(db, user, device_id, op) for op in operations]
    db.commit()
    return results


def pull_changes(
    db: Session,
    user: User,
    cursor: int,
    limit: int = 200,
) -> SyncPullResponse:
    """Safe READ COMMITTED pull holding `pg_advisory_xact_lock_shared` throughout the query."""
    db.execute(text("SET TRANSACTION ISOLATION LEVEL READ COMMITTED"))
    db.execute(
        text("SELECT pg_catalog.pg_advisory_xact_lock_shared(pg_catalog.hashtextextended(:uid, 0))"),
        {"uid": str(user.id)},
    )

    # Collect rows & tombstones strictly after `cursor`, never using sequence `last_value`.
    combined: list[tuple[int, str, Any]] = []
    for entity_type, model in ALL_PULL_MODELS.items():
        rows = db.execute(
            select(model)
            .where(model.user_id == user.id, model.sync_seq > cursor)
            .order_by(model.sync_seq.asc())
            .limit(limit + 1)
        ).scalars().all()
        for row in rows:
            combined.append((row.sync_seq, f"row:{entity_type}", row))

    tomb_rows = db.execute(
        select(SyncTombstone)
        .where(SyncTombstone.user_id == user.id, SyncTombstone.sync_seq > cursor)
        .order_by(SyncTombstone.sync_seq.asc())
        .limit(limit + 1)
    ).scalars().all()
    for t in tomb_rows:
        combined.append((t.sync_seq, "tombstone", t))

    combined.sort(key=lambda item: item[0])
    has_more = len(combined) > limit
    page = combined[:limit]
    next_cursor = page[-1][0] if page else cursor

    changes: list[SyncPullChange] = []
    tombstones: list[SyncTombstoneOut] = []
    for seq, kind, obj in page:
        if kind == "tombstone":
            tombstones.append(
                SyncTombstoneOut(
                    entity_type=obj.entity_type,
                    entity_id=obj.entity_id,
                    deleted_version=obj.deleted_version,
                    sync_seq=seq,
                    purged_at=obj.purged_at,
                )
            )
        else:
            entity_type = kind.removeprefix("row:")
            changes.append(
                SyncPullChange(
                    entity_type=entity_type,
                    sync_seq=seq,
                    record=serialize_model(obj),
                )
            )

    db.commit()
    return SyncPullResponse(
        changes=changes,
        tombstones=tombstones,
        next_cursor=next_cursor,
        has_more=has_more,
    )


def resolve_conflict(
    db: Session,
    user: User,
    conflict_id: UUID,
    req: SyncConflictResolveRequest,
) -> dict[str, Any]:
    """Idempotent K2 conflict resolution supporting duplicate K2, already_resolved, and C1 -> C2."""
    # 1. Duplicate K2 replay check -> return exact cached payload verbatim.
    prior_k2 = db.execute(
        select(SyncOperation).where(
            SyncOperation.user_id == user.id,
            SyncOperation.idempotency_key == req.idempotency_key,
        )
    ).scalar_one_or_none()
    if prior_k2 is not None:
        return prior_k2.response_payload

    _lock_user_exclusive(db, user.id)
    conflict = db.execute(
        select(SyncConflict).where(
            SyncConflict.user_id == user.id,
            SyncConflict.id == conflict_id,
        )
    ).scalar_one_or_none()
    if conflict is None:
        raise AppError(status_code=404, code="not_found", message="Conflict record not found.")

    device_id = req.device_id or conflict.device_id
    now = datetime.now(timezone.utc)

    # 2. Already resolved (e.g., resolved earlier by another device using a different key).
    if conflict.status == "resolved":
        resp = {
            "status": "already_resolved",
            "conflict_id": str(conflict.id),
            "resolution": conflict.resolution,
            "resolved_at": conflict.resolved_at.isoformat() if conflict.resolved_at else None,
        }
        _record_operation(
            db,
            user_id=user.id,
            device_id=device_id,
            idempotency_key=req.idempotency_key,
            entity_type=conflict.entity_type,
            entity_id=conflict.entity_id,
            operation_type="resolve_conflict",
            base_version=req.base_version,
            resulting_version=None,
            result_status="already_resolved",
            response_payload=resp,
        )
        db.commit()
        return resp

    model = MUTABLE_ENTITY_MODELS.get(conflict.entity_type)
    if model is None:
        raise AppError(status_code=400, code="bad_request", message="Unsupported conflict entity.")

    current = db.execute(
        select(model).where(model.user_id == user.id, model.id == conflict.entity_id)
    ).scalar_one_or_none()
    if current is None:
        raise AppError(
            status_code=409,
            code="conflict",
            message="The underlying record was permanently purged before conflict resolution.",
        )

    # 3. Use Server -> resolve immediately without overwriting current server data.
    if req.resolution == "keep_server":
        conflict.status = "resolved"
        conflict.resolution = "keep_server"
        conflict.resolution_idempotency_key = req.idempotency_key
        conflict.resolved_at = now
        rec = serialize_model(current)
        resp = {
            "status": "resolved",
            "conflict_id": str(conflict.id),
            "resolution": "keep_server",
            "resulting_version": current.version,
            "record": rec,
        }
        _record_operation(
            db,
            user_id=user.id,
            device_id=device_id,
            idempotency_key=req.idempotency_key,
            entity_type=conflict.entity_type,
            entity_id=conflict.entity_id,
            operation_type="resolve_conflict",
            base_version=req.base_version,
            resulting_version=current.version,
            result_status="applied",
            response_payload=resp,
        )
        db.commit()
        return resp

    # 4. Keep Local or Manual Merge -> verify base_version matches current server version.
    merged = req.merged_payload if req.merged_payload is not None else conflict.local_payload
    if current.version != req.base_version:
        # Stale again! Mark C1 as resolved/superseded and chain a new open conflict C2.
        server_data = serialize_model(current)
        conflict.status = "resolved"
        conflict.resolution = "superseded"
        conflict.resolution_idempotency_key = req.idempotency_key
        conflict.resolved_at = now

        c2 = SyncConflict(
            user_id=user.id,
            device_id=device_id,
            idempotency_key=req.idempotency_key,
            entity_type=conflict.entity_type,
            entity_id=conflict.entity_id,
            local_base_version=req.base_version,
            server_version=current.version,
            local_payload=merged,
            server_payload=server_data,
            status="open",
        )
        db.add(c2)
        db.flush()

        resp = {
            "status": "conflict",
            "superseded_conflict_id": str(conflict.id),
            "conflict_id": str(c2.id),
            "server_version": current.version,
            "server_payload": server_data,
        }
        _record_operation(
            db,
            user_id=user.id,
            device_id=device_id,
            idempotency_key=req.idempotency_key,
            entity_type=conflict.entity_type,
            entity_id=conflict.entity_id,
            operation_type="resolve_conflict",
            base_version=req.base_version,
            resulting_version=None,
            result_status="conflict",
            response_payload=resp,
        )
        db.commit()
        return resp

    fields = filter_mutable_fields(model, merged)
    for key, val in fields.items():
        setattr(current, key, val)
    current.version += 1
    current.updated_at = now

    conflict.status = "resolved"
    conflict.resolution = req.resolution
    conflict.resolution_idempotency_key = req.idempotency_key
    conflict.resolved_at = now
    db.flush()
    db.refresh(current)

    rec = serialize_model(current)
    resp = {
        "status": "resolved",
        "conflict_id": str(conflict.id),
        "resolution": req.resolution,
        "resulting_version": current.version,
        "record": rec,
    }
    _record_operation(
        db,
        user_id=user.id,
        device_id=device_id,
        idempotency_key=req.idempotency_key,
        entity_type=conflict.entity_type,
        entity_id=conflict.entity_id,
        operation_type="resolve_conflict",
        base_version=req.base_version,
        resulting_version=current.version,
        result_status="applied",
        response_payload=resp,
    )
    db.commit()
    return resp
