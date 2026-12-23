from app.database.base import Base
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
from app.models.identity import PushSubscription, User, UserSession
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
from app.models.sync import DeletedItem, SyncConflict, SyncOperation, SyncTombstone

__all__ = [
    "Base",
    # Identity & Device (3)
    "User",
    "UserSession",
    "PushSubscription",
    # Mutable Domain Entities (10)
    "Account",
    "LearningTrack",
    "RoadmapTopic",
    "LearningResource",
    "AIConversation",
    "Project",
    "Task",
    "Reminder",
    "WeeklyReview",
    "FocusSession",
    # Append-Only Streams (2)
    "NotificationLog",
    "ActivityLog",
    # Hybrid Join Tables (7)
    "TrackResource",
    "TrackConversation",
    "TrackProject",
    "ProjectResource",
    "ProjectConversation",
    "ResourceAccount",
    "TaskLink",
    # Recovery & Sync (4)
    "DeletedItem",
    "SyncOperation",
    "SyncConflict",
    "SyncTombstone",
]
