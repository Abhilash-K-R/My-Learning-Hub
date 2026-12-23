from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

OperationType = Literal["create", "update", "delete", "restore"]
ResolutionType = Literal["keep_local", "keep_server", "manual_merge"]


class SyncOperationIn(BaseModel):
    idempotency_key: UUID
    entity_type: str = Field(min_length=1, max_length=64)
    entity_id: UUID
    operation_type: OperationType
    base_version: int | None = Field(default=None, ge=1)
    payload: dict[str, Any] = Field(default_factory=dict)


class SyncPushRequest(BaseModel):
    device_id: UUID
    operations: list[SyncOperationIn] = Field(min_length=1, max_length=50)


class SyncPushResultItem(BaseModel):
    idempotency_key: UUID
    status: Literal["applied", "conflict", "rejected"]
    resulting_version: int | None = None
    sync_seq: int | None = None
    record: dict[str, Any] | None = None
    conflict_id: UUID | None = None
    server_version: int | None = None
    server_payload: dict[str, Any] | None = None
    error: dict[str, Any] | None = None


class SyncPushResponse(BaseModel):
    results: list[SyncPushResultItem]


class SyncPullChange(BaseModel):
    entity_type: str
    sync_seq: int
    record: dict[str, Any]


class SyncTombstoneOut(BaseModel):
    entity_type: str
    entity_id: UUID
    deleted_version: int | None
    sync_seq: int
    purged_at: datetime


class SyncPullResponse(BaseModel):
    changes: list[SyncPullChange]
    tombstones: list[SyncTombstoneOut]
    next_cursor: int
    has_more: bool


class SyncConflictOut(BaseModel):
    id: UUID
    device_id: UUID
    idempotency_key: UUID
    resolution_idempotency_key: UUID | None
    entity_type: str
    entity_id: UUID
    local_base_version: int
    server_version: int
    local_payload: dict[str, Any]
    server_payload: dict[str, Any]
    status: str
    resolution: str | None
    detected_at: datetime
    resolved_at: datetime | None


class SyncConflictResolveRequest(BaseModel):
    idempotency_key: UUID
    base_version: int = Field(ge=1)
    resolution: ResolutionType
    merged_payload: dict[str, Any] | None = None
    device_id: UUID | None = None
