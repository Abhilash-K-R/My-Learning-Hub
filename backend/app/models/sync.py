from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class DeletedItem(Base):
    """Table 23: Server-managed pull-only Recycle Bin index (no `version` column).

    `deleted_at` records when the TARGET record entered the Recycle Bin.
    """

    __tablename__ = "deleted_items"
    __table_args__ = (
        UniqueConstraint("user_id", "entity_type", "entity_id", name="uq_deleted_items_target"),
        CheckConstraint(
            "entity_type IN ('account','learning_track','roadmap_topic','learning_resource',"
            "'ai_conversation','project','task','reminder','weekly_review','focus_session')",
            name="entity_type_enum",
        ),
        Index("idx_deleted_items_user_purge_after", "user_id", "purge_after"),
        Index("idx_deleted_items_user_deleted_desc", "user_id", text("deleted_at DESC")),
        Index("idx_deleted_items_user_sync_seq", "user_id", "sync_seq"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    display_title: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    deleted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    purge_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # No default: assigned by BEFORE INSERT OR UPDATE trigger enforce_user_sync_seq().
    sync_seq: Mapped[int] = mapped_column(BigInteger, nullable=False)


class SyncOperation(Base):
    """Table 24: Server-only immutable idempotency ledger (stores K1 and K2 receipts)."""

    __tablename__ = "sync_operations"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_sync_operations_user_key"),
        CheckConstraint(
            "operation_type IN ('create','update','delete','restore','resolve_conflict')",
            name="operation_type_enum",
        ),
        CheckConstraint(
            "result_status IN ('applied','conflict','rejected','already_resolved')",
            name="result_status_enum",
        ),
        Index("idx_sync_operations_user_processed_desc", "user_id", text("processed_at DESC")),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    device_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    idempotency_key: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    operation_type: Mapped[str] = mapped_column(Text, nullable=False)
    base_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resulting_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    result_status: Mapped[str] = mapped_column(Text, nullable=False)
    response_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SyncConflict(Base):
    """Table 25: Authoritative server conflict audit (cached locally in Dexie by `id`)."""

    __tablename__ = "sync_conflicts"
    __table_args__ = (
        CheckConstraint("status IN ('open','resolved')", name="status_enum"),
        CheckConstraint(
            "resolution IS NULL OR resolution IN ('keep_local','keep_server','manual_merge','superseded')",
            name="resolution_enum",
        ),
        Index(
            "idx_sync_conflicts_user_status_detected",
            "user_id",
            "status",
            text("detected_at DESC"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    device_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    idempotency_key: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    resolution_idempotency_key: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True, unique=True
    )
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    local_base_version: Mapped[int] = mapped_column(Integer, nullable=False)
    server_version: Mapped[int] = mapped_column(Integer, nullable=False)
    local_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    server_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="open", server_default=text("'open'")
    )
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SyncTombstone(Base):
    """Table 26: Permanent-purge ledger populated exclusively by SECURITY DEFINER trigger."""

    __tablename__ = "sync_tombstones"
    __table_args__ = (Index("idx_sync_tombstones_user_sync_seq", "user_id", "sync_seq"),)

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    deleted_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # No default: assigned by BEFORE INSERT trigger enforce_user_sync_seq().
    sync_seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    purged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
