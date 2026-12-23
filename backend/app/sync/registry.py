"""Central registry of syncable SQLAlchemy models & JSON serialization helpers."""
from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import DeclarativeBase

from app.models.domain import (
    AIConversation,
    Account,
    FocusSession,
    LearningResource,
    LearningTrack,
    Project,
    Reminder,
    RoadmapTopic,
    Task,
    WeeklyReview,
)
from app.models.links import (
    ProjectConversation,
    ProjectResource,
    ResourceAccount,
    TaskLink,
    TrackConversation,
    TrackProject,
    TrackResource,
)
from app.models.streams import ActivityLog, NotificationLog
from app.models.sync import DeletedItem

# Model A: Mutable synced entities & join tables (bidirectional push + pull)
MUTABLE_ENTITY_MODELS: dict[str, type[DeclarativeBase]] = {
    "accounts": Account,
    "learning_tracks": LearningTrack,
    "roadmap_topics": RoadmapTopic,
    "learning_resources": LearningResource,
    "ai_conversations": AIConversation,
    "projects": Project,
    "tasks": Task,
    "reminders": Reminder,
    "weekly_reviews": WeeklyReview,
    "focus_sessions": FocusSession,
    "track_resources": TrackResource,
    "track_conversations": TrackConversation,
    "track_projects": TrackProject,
    "project_resources": ProjectResource,
    "project_conversations": ProjectConversation,
    "resource_accounts": ResourceAccount,
    "task_links": TaskLink,
}

# Model B: Server-managed pull-only streams & Recycle Bin index
PULL_ONLY_MODELS: dict[str, type[DeclarativeBase]] = {
    "activity_logs": ActivityLog,
    "notification_logs": NotificationLog,
    "deleted_items": DeletedItem,
}

# All tables included in GET /api/sync/pull `changes[]`
ALL_PULL_MODELS: dict[str, type[DeclarativeBase]] = {
    **MUTABLE_ENTITY_MODELS,
    **PULL_ONLY_MODELS,
}

# Entity types that appear in `deleted_items` Recycle Bin index (singular names per DATABASE.md)
RECYCLE_BIN_ENTITY_TYPES: dict[str, str] = {
    "accounts": "account",
    "learning_tracks": "learning_track",
    "roadmap_topics": "roadmap_topic",
    "learning_resources": "learning_resource",
    "ai_conversations": "ai_conversation",
    "projects": "project",
    "tasks": "task",
    "reminders": "reminder",
    "weekly_reviews": "weekly_review",
    "focus_sessions": "focus_session",
}

# Server-managed columns clients may never overwrite directly via sync payload
SERVER_MANAGED_COLS = {"id", "user_id", "version", "sync_seq", "created_at", "updated_at"}


def _json_safe(value: Any) -> Any:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    return value


def serialize_model(obj: Any) -> dict[str, Any]:
    """Serialize any SQLAlchemy row into a plain JSON-safe dictionary."""
    return {col.name: _json_safe(getattr(obj, col.name)) for col in obj.__table__.columns}


def extract_display_title(entity_type: str, obj: Any) -> str:
    if entity_type == "accounts":
        return f"{getattr(obj, 'service_name', 'Account')} ({getattr(obj, 'registered_email', '')})"
    for field in ("title", "objective"):
        val = getattr(obj, field, None)
        if val:
            return str(val)
    if entity_type == "weekly_reviews":
        return f"Week of {getattr(obj, 'week_start_date', '')}"
    return f"{entity_type} {getattr(obj, 'id', '')}"


def filter_mutable_fields(model: type[DeclarativeBase], payload: dict[str, Any]) -> dict[str, Any]:
    """Keep only valid writable table columns from client payload (ignores server-managed fields)."""
    allowed = {col.name for col in model.__table__.columns} - SERVER_MANAGED_COLS
    return {k: v for k, v in payload.items() if k in allowed}
