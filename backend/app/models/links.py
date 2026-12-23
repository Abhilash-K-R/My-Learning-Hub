from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, Integer, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, MutableSyncMixin


class TrackResource(MutableSyncMixin, Base):
    """Table 16: Many-to-many link between learning_tracks and learning_resources."""

    __tablename__ = "track_resources"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        ForeignKeyConstraint(
            ["user_id", "track_id"],
            ["learning_tracks.user_id", "learning_tracks.id"],
            name="fk_track_resources_user_track",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "resource_id"],
            ["learning_resources.user_id", "learning_resources.id"],
            name="fk_track_resources_user_resource",
            ondelete="CASCADE",
        ),
        Index(
            "uq_track_resources_active",
            "user_id",
            "track_id",
            "resource_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_track_resources_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    track_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )


class TrackConversation(MutableSyncMixin, Base):
    """Table 17: Many-to-many link between learning_tracks and ai_conversations."""

    __tablename__ = "track_conversations"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        ForeignKeyConstraint(
            ["user_id", "track_id"],
            ["learning_tracks.user_id", "learning_tracks.id"],
            name="fk_track_conversations_user_track",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "conversation_id"],
            ["ai_conversations.user_id", "ai_conversations.id"],
            name="fk_track_conversations_user_conversation",
            ondelete="CASCADE",
        ),
        Index(
            "uq_track_conversations_active",
            "user_id",
            "track_id",
            "conversation_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_track_conversations_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    track_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    conversation_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)


class TrackProject(MutableSyncMixin, Base):
    """Table 18: Many-to-many link between learning_tracks and projects."""

    __tablename__ = "track_projects"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        ForeignKeyConstraint(
            ["user_id", "track_id"],
            ["learning_tracks.user_id", "learning_tracks.id"],
            name="fk_track_projects_user_track",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "project_id"],
            ["projects.user_id", "projects.id"],
            name="fk_track_projects_user_project",
            ondelete="CASCADE",
        ),
        Index(
            "uq_track_projects_active",
            "user_id",
            "track_id",
            "project_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_track_projects_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    track_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)


class ProjectResource(MutableSyncMixin, Base):
    """Table 19: Many-to-many link between projects and learning_resources."""

    __tablename__ = "project_resources"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        ForeignKeyConstraint(
            ["user_id", "project_id"],
            ["projects.user_id", "projects.id"],
            name="fk_project_resources_user_project",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "resource_id"],
            ["learning_resources.user_id", "learning_resources.id"],
            name="fk_project_resources_user_resource",
            ondelete="CASCADE",
        ),
        Index(
            "uq_project_resources_active",
            "user_id",
            "project_id",
            "resource_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_project_resources_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    project_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)


class ProjectConversation(MutableSyncMixin, Base):
    """Table 20: Many-to-many link between projects and ai_conversations."""

    __tablename__ = "project_conversations"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        ForeignKeyConstraint(
            ["user_id", "project_id"],
            ["projects.user_id", "projects.id"],
            name="fk_project_conversations_user_project",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "conversation_id"],
            ["ai_conversations.user_id", "ai_conversations.id"],
            name="fk_project_conversations_user_conversation",
            ondelete="CASCADE",
        ),
        Index(
            "uq_project_conversations_active",
            "user_id",
            "project_id",
            "conversation_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_project_conversations_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    project_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    conversation_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)


class ResourceAccount(MutableSyncMixin, Base):
    """Table 21: Many-to-many link between learning_resources and accounts."""

    __tablename__ = "resource_accounts"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        ForeignKeyConstraint(
            ["user_id", "resource_id"],
            ["learning_resources.user_id", "learning_resources.id"],
            name="fk_resource_accounts_user_resource",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["accounts.user_id", "accounts.id"],
            name="fk_resource_accounts_user_account",
            ondelete="CASCADE",
        ),
        Index(
            "uq_resource_accounts_active",
            "user_id",
            "resource_id",
            "account_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_resource_accounts_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    resource_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    account_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)


class TaskLink(MutableSyncMixin, Base):
    """Table 22: Strict typed multi-entity link for daily tasks (exactly one target FK set)."""

    __tablename__ = "task_links"
    __table_args__ = (
        MutableSyncMixin.version_check(),
        ForeignKeyConstraint(
            ["user_id", "task_id"],
            ["tasks.user_id", "tasks.id"],
            name="fk_task_links_user_task",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "resource_id"],
            ["learning_resources.user_id", "learning_resources.id"],
            name="fk_task_links_user_resource",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "project_id"],
            ["projects.user_id", "projects.id"],
            name="fk_task_links_user_project",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "track_id"],
            ["learning_tracks.user_id", "learning_tracks.id"],
            name="fk_task_links_user_track",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "conversation_id"],
            ["ai_conversations.user_id", "ai_conversations.id"],
            name="fk_task_links_user_conversation",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "topic_id"],
            ["roadmap_topics.user_id", "roadmap_topics.id"],
            name="fk_task_links_user_topic",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "num_nonnulls(resource_id, project_id, track_id, conversation_id, topic_id) = 1",
            name="exactly_one_target",
        ),
        Index(
            "uq_task_links_resource_active",
            "user_id",
            "task_id",
            "resource_id",
            unique=True,
            postgresql_where=text("resource_id IS NOT NULL AND deleted_at IS NULL"),
        ),
        Index(
            "uq_task_links_project_active",
            "user_id",
            "task_id",
            "project_id",
            unique=True,
            postgresql_where=text("project_id IS NOT NULL AND deleted_at IS NULL"),
        ),
        Index(
            "uq_task_links_track_active",
            "user_id",
            "task_id",
            "track_id",
            unique=True,
            postgresql_where=text("track_id IS NOT NULL AND deleted_at IS NULL"),
        ),
        Index(
            "uq_task_links_conversation_active",
            "user_id",
            "task_id",
            "conversation_id",
            unique=True,
            postgresql_where=text("conversation_id IS NOT NULL AND deleted_at IS NULL"),
        ),
        Index(
            "uq_task_links_topic_active",
            "user_id",
            "task_id",
            "topic_id",
            unique=True,
            postgresql_where=text("topic_id IS NOT NULL AND deleted_at IS NULL"),
        ),
        Index("idx_task_links_user_sync_seq", "user_id", "sync_seq"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    task_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    resource_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    project_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    track_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    conversation_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    topic_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
