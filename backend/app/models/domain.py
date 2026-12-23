from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, MutableSyncMixin


class Account(MutableSyncMixin, Base):
    """Table 4: General account directory (strictly NO passwords, OTPs, cookies, or codes)."""

    __tablename__ = "accounts"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        UniqueConstraint("user_id", "id", name="uq_accounts_user_id_id"),
        CheckConstraint(
            "category IN ('ai','code','hosting','college','course','internship','other')",
            name="category_enum",
        ),
        CheckConstraint(
            "purpose_label IN ('personal','college','projects','work','learning','other')",
            name="purpose_label_enum",
        ),
        Index(
            "uq_accounts_user_service_email_active",
            "user_id",
            text("lower(btrim(service_name))"),
            text("lower(btrim(registered_email))"),
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_accounts_user_deleted_at", "user_id", "deleted_at"),
        Index("idx_accounts_user_category", "user_id", "category"),
        Index("idx_accounts_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    service_name: Mapped[str] = mapped_column(Text, nullable=False)
    registered_email: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    purpose_label: Mapped[str] = mapped_column(
        Text, nullable=False, default="personal", server_default=text("'personal'")
    )
    login_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class LearningTrack(MutableSyncMixin, Base):
    """Table 5: Unlimited learning tracks."""

    __tablename__ = "learning_tracks"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        UniqueConstraint("user_id", "id", name="uq_learning_tracks_user_id_id"),
        CheckConstraint(
            "status IN ('active','paused','completed','archived')",
            name="status_enum",
        ),
        CheckConstraint(
            "progress_percent BETWEEN 0 AND 100",
            name="progress_range",
        ),
        CheckConstraint(
            "color_hex IS NULL OR color_hex ~ '^#[0-9A-Fa-f]{6}$'",
            name="color_hex_format",
        ),
        Index("idx_learning_tracks_user_order", "user_id", "deleted_at", "sort_order"),
        Index("idx_learning_tracks_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    color_hex: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="active", server_default=text("'active'")
    )
    progress_percent: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default=text("0")
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )


class RoadmapTopic(MutableSyncMixin, Base):
    """Table 6: Nested roadmap topics (same-user AND same-track parent FK enforced)."""

    __tablename__ = "roadmap_topics"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        UniqueConstraint("user_id", "id", name="uq_roadmap_topics_user_id_id"),
        UniqueConstraint(
            "user_id", "track_id", "id", name="uq_roadmap_topics_user_track_id"
        ),
        ForeignKeyConstraint(
            ["user_id", "track_id"],
            ["learning_tracks.user_id", "learning_tracks.id"],
            name="fk_roadmap_topics_user_track",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["user_id", "track_id", "parent_topic_id"],
            ["roadmap_topics.user_id", "roadmap_topics.track_id", "roadmap_topics.id"],
            name="fk_roadmap_topics_same_track_parent",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('not_started','in_progress','paused','completed')",
            name="status_enum",
        ),
        CheckConstraint("progress_percent BETWEEN 0 AND 100", name="progress_range"),
        CheckConstraint(
            "parent_topic_id IS NULL OR parent_topic_id <> id",
            name="no_self_parent",
        ),
        Index(
            "idx_roadmap_topics_tree_active",
            "user_id",
            "track_id",
            "parent_topic_id",
            "sort_order",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_roadmap_topics_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    track_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    parent_topic_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="not_started", server_default=text("'not_started'")
    )
    progress_percent: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default=text("0")
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )


class LearningResource(MutableSyncMixin, Base):
    """Table 7: Courses, YouTube tutorials, documentation, PDFs, articles."""

    __tablename__ = "learning_resources"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        UniqueConstraint("user_id", "id", name="uq_learning_resources_user_id_id"),
        CheckConstraint(
            "resource_type IN ('youtube','course','documentation','website','article','pdf','tutorial','other')",
            name="resource_type_enum",
        ),
        CheckConstraint(
            "status IN ('not_started','in_progress','paused','completed')",
            name="status_enum",
        ),
        CheckConstraint("progress_percent BETWEEN 0 AND 100", name="progress_range"),
        CheckConstraint(
            "resume_seconds IS NULL OR resume_seconds >= 0",
            name="resume_seconds_non_negative",
        ),
        Index(
            "idx_resources_user_status_active",
            "user_id",
            "status",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "idx_resources_user_last_studied_active",
            "user_id",
            text("last_studied_at DESC"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "idx_resources_user_category_active",
            "user_id",
            "category",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_resources_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    resource_type: Mapped[str] = mapped_column(
        Text, nullable=False, default="other", server_default=text("'other'")
    )
    category: Mapped[str | None] = mapped_column(Text, nullable=True)
    creator_platform: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="not_started", server_default=text("'not_started'")
    )
    progress_percent: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default=text("0")
    )
    resume_point: Mapped[str | None] = mapped_column(Text, nullable=True)
    resume_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_studied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_action: Mapped[str | None] = mapped_column(Text, nullable=True)


class AIConversation(MutableSyncMixin, Base):
    """Table 8: Saved AI conversation metadata & links (ChatGPT/Gemini/Claude/Other)."""

    __tablename__ = "ai_conversations"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        UniqueConstraint("user_id", "id", name="uq_ai_conversations_user_id_id"),
        # NOTE: Initial Alembic migration emits PG15+ column-list ON DELETE SET NULL (account_id).
        ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["accounts.user_id", "accounts.id"],
            name="fk_ai_conversations_user_account",
        ),
        CheckConstraint(
            "platform IN ('chatgpt','gemini','claude','other')",
            name="platform_enum",
        ),
        CheckConstraint(
            "status IN ('active','paused','completed','archived')",
            name="status_enum",
        ),
        Index(
            "idx_ai_conversations_user_platform_active",
            "user_id",
            "platform",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "idx_ai_conversations_user_account_active",
            "user_id",
            "account_id",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "idx_ai_conversations_user_last_activity_active",
            "user_id",
            text("last_activity_at DESC"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_ai_conversations_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    account_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    platform: Mapped[str] = mapped_column(Text, nullable=False)
    platform_other_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="active", server_default=text("'active'")
    )
    last_activity_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_discussed_topic: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Project(MutableSyncMixin, Base):
    """Table 9: Personal and academic projects."""

    __tablename__ = "projects"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        UniqueConstraint("user_id", "id", name="uq_projects_user_id_id"),
        CheckConstraint(
            "status IN ('planning','in_progress','on_hold','completed')",
            name="status_enum",
        ),
        Index(
            "idx_projects_user_status_active",
            "user_id",
            "status",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_projects_tech_gin", "technologies", postgresql_using="gin"),
        Index("idx_projects_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    technologies: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default=text("'{}'::text[]")
    )
    github_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    live_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="planning", server_default=text("'planning'")
    )
    pending_features: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_development_task: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Task(MutableSyncMixin, Base):
    """Table 10: Daily tasks (multi-entity links stored in `task_links`)."""

    __tablename__ = "tasks"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        UniqueConstraint("user_id", "id", name="uq_tasks_user_id_id"),
        CheckConstraint(
            "priority IN ('low','medium','high','urgent')",
            name="priority_enum",
        ),
        CheckConstraint(
            "status IN ('todo','in_progress','done','cancelled')",
            name="status_enum",
        ),
        Index(
            "idx_tasks_user_status_due_active",
            "user_id",
            "status",
            "due_at",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "idx_tasks_user_priority_active",
            "user_id",
            "priority",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_tasks_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str] = mapped_column(
        Text, nullable=False, default="medium", server_default=text("'medium'")
    )
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="todo", server_default=text("'todo'")
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Reminder(MutableSyncMixin, Base):
    """Table 11: Reminders with once/retry_30m/daily/weekly/custom recurrence."""

    __tablename__ = "reminders"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        UniqueConstraint("user_id", "id", name="uq_reminders_user_id_id"),
        # NOTE: Initial Alembic migration emits PG15+ column-list ON DELETE SET NULL (<col>).
        ForeignKeyConstraint(
            ["user_id", "task_id"],
            ["tasks.user_id", "tasks.id"],
            name="fk_reminders_user_task",
        ),
        ForeignKeyConstraint(
            ["user_id", "resource_id"],
            ["learning_resources.user_id", "learning_resources.id"],
            name="fk_reminders_user_resource",
        ),
        CheckConstraint(
            "repeat_rule IN ('once','retry_30m','daily_until_done','weekly','custom')",
            name="repeat_rule_enum",
        ),
        CheckConstraint(
            "repeat_interval_minutes IS NULL OR repeat_interval_minutes > 0",
            name="repeat_interval_positive",
        ),
        CheckConstraint(
            "status IN ('scheduled','snoozed','missed','completed','cancelled')",
            name="status_enum",
        ),
        Index(
            "idx_reminders_user_status_remind_active",
            "user_id",
            "status",
            "remind_at",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_reminders_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    resource_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    repeat_rule: Mapped[str] = mapped_column(
        Text, nullable=False, default="once", server_default=text("'once'")
    )
    repeat_weekdays: Mapped[list[int] | None] = mapped_column(ARRAY(SmallInteger), nullable=True)
    repeat_interval_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="scheduled", server_default=text("'scheduled'")
    )
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_triggered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    retry_count: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default=text("0")
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WeeklyReview(MutableSyncMixin, Base):
    """Table 12: Sunday weekly review snapshots and reflections."""

    __tablename__ = "weekly_reviews"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        UniqueConstraint("user_id", "id", name="uq_weekly_reviews_user_id_id"),
        CheckConstraint("week_end_date >= week_start_date", name="week_date_order"),
        CheckConstraint("status IN ('draft','reviewed')", name="status_enum"),
        Index(
            "uq_weekly_reviews_user_week_active",
            "user_id",
            "week_start_date",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_weekly_reviews_user_week_desc", "user_id", text("week_start_date DESC")),
        Index("idx_weekly_reviews_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    week_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    week_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    metrics_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    suggested_next_actions: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    wins_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    blockers_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_week_focus: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="draft", server_default=text("'draft'")
    )


class FocusSession(MutableSyncMixin, Base):
    """Table 13: Focus Mode sessions with reload/offline-safe active segment tracking."""

    __tablename__ = "focus_sessions"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        UniqueConstraint("user_id", "id", name="uq_focus_sessions_user_id_id"),
        # NOTE: Initial Alembic migration emits PG15+ column-list ON DELETE SET NULL (<col>).
        ForeignKeyConstraint(
            ["user_id", "resource_id"],
            ["learning_resources.user_id", "learning_resources.id"],
            name="fk_focus_sessions_user_resource",
        ),
        ForeignKeyConstraint(
            ["user_id", "task_id"],
            ["tasks.user_id", "tasks.id"],
            name="fk_focus_sessions_user_task",
        ),
        CheckConstraint(
            "status IN ('running','paused','completed','abandoned')",
            name="status_enum",
        ),
        CheckConstraint("elapsed_seconds >= 0", name="elapsed_non_negative"),
        Index(
            "idx_focus_sessions_user_started_active",
            "user_id",
            text("started_at DESC"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_focus_sessions_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    resource_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    task_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="running", server_default=text("'running'")
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    active_segment_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    elapsed_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    session_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
