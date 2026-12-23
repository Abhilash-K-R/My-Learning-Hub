from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class NotificationLog(Base):
    """Table 14: Immutable append-only notification history stream (pull-only to clients)."""

    __tablename__ = "notification_logs"
    __table_args__ = (
        # NOTE: Initial Alembic migration emits PG15+ column-list ON DELETE SET NULL (reminder_id).
        ForeignKeyConstraint(
            ["user_id", "reminder_id"],
            ["reminders.user_id", "reminders.id"],
            name="fk_notification_logs_user_reminder",
        ),
        CheckConstraint(
            "channel IN ('in_app','browser','web_push','email')",
            name="channel_enum",
        ),
        CheckConstraint(
            "delivery_status IN ('sent','displayed','missed','clicked','dismissed','failed')",
            name="delivery_status_enum",
        ),
        Index("idx_notification_logs_user_sent_desc", "user_id", text("sent_at DESC")),
        Index("idx_notification_logs_reminder_sent_desc", "reminder_id", text("sent_at DESC")),
        Index("idx_notification_logs_user_sync_seq", "user_id", "sync_seq"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    reminder_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    channel: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_status: Mapped[str] = mapped_column(Text, nullable=False)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # No default: assigned by BEFORE INSERT trigger enforce_user_sync_seq().
    sync_seq: Mapped[int] = mapped_column(BigInteger, nullable=False)


class ActivityLog(Base):
    """Table 15: Immutable append-only meaningful activity stream (pull-only to clients)."""

    __tablename__ = "activity_logs"
    __table_args__ = (
        CheckConstraint(
            "study_minutes IS NULL OR study_minutes >= 0",
            name="study_minutes_non_negative",
        ),
        Index("idx_activity_logs_user_occurred_desc", "user_id", text("occurred_at DESC")),
        Index("idx_activity_logs_user_entity", "user_id", "entity_type", "entity_id"),
        Index("idx_activity_logs_user_sync_seq", "user_id", "sync_seq"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    action_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    entity_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    study_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # No default: assigned by BEFORE INSERT trigger enforce_user_sync_seq().
    sync_seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
