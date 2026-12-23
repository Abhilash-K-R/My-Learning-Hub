from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.sync import SyncConflict
from app.schemas.sync import (
    SyncConflictOut,
    SyncConflictResolveRequest,
    SyncPullResponse,
    SyncPushRequest,
    SyncPushResponse,
)
from app.sync.engine import pull_changes, push_operations, resolve_conflict

router = APIRouter(prefix="/sync", tags=["sync"])


@router.post("/push", response_model=SyncPushResponse)
def sync_push(
    payload: SyncPushRequest,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> SyncPushResponse:
    """Process up to 50 ordered offline mutations with K1 idempotency & version checks."""
    results = push_operations(
        db=db,
        user=ctx.user,
        device_id=payload.device_id,
        operations=payload.operations,
    )
    return SyncPushResponse(results=results)


@router.get("/pull", response_model=SyncPullResponse)
def sync_pull(
    cursor: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> SyncPullResponse:
    """Safe READ COMMITTED delta pull holding shared per-user advisory lock."""
    # Ensure a clean transaction before SET TRANSACTION ISOLATION LEVEL inside pull_changes.
    if db.in_transaction():
        db.commit()
    return pull_changes(db=db, user=ctx.user, cursor=cursor, limit=limit)


@router.get("/conflicts", response_model=list[SyncConflictOut])
def list_conflicts(
    status: Literal["open", "resolved", "all"] = Query(default="open"),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[SyncConflictOut]:
    """Return authoritative server conflict records for Dexie cache reconciliation."""
    stmt = select(SyncConflict).where(SyncConflict.user_id == ctx.user.id)
    if status != "all":
        stmt = stmt.where(SyncConflict.status == status)
    stmt = stmt.order_by(SyncConflict.detected_at.desc())
    rows = db.execute(stmt).scalars().all()
    return [
        SyncConflictOut(
            id=r.id,
            device_id=r.device_id,
            idempotency_key=r.idempotency_key,
            resolution_idempotency_key=r.resolution_idempotency_key,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            local_base_version=r.local_base_version,
            server_version=r.server_version,
            local_payload=r.local_payload,
            server_payload=r.server_payload,
            status=r.status,
            resolution=r.resolution,
            detected_at=r.detected_at,
            resolved_at=r.resolved_at,
        )
        for r in rows
    ]


@router.post("/conflicts/{conflict_id}/resolve")
def sync_resolve_conflict(
    conflict_id: UUID,
    payload: SyncConflictResolveRequest,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Idempotent K2 conflict resolution supporting keep_local, keep_server & manual_merge."""
    return resolve_conflict(db=db, user=ctx.user, conflict_id=conflict_id, req=payload)
