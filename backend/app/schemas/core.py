from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# --- Group A: Accounts, Learning Resources, AI Conversations ---

AccountCategory = Literal["ai", "code", "hosting", "college", "course", "internship", "other"]
AccountPurpose = Literal["personal", "college", "projects", "work", "learning", "other"]


class AccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    service_name: str = Field(min_length=1, max_length=120)
    registered_email: str = Field(min_length=3, max_length=254)
    category: AccountCategory = "other"
    purpose_label: AccountPurpose = "personal"
    login_url: str | None = Field(default=None, max_length=2048)
    notes: str | None = None


class AccountUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service_name: str | None = Field(default=None, min_length=1, max_length=120)
    registered_email: str | None = Field(default=None, min_length=3, max_length=254)
    category: AccountCategory | None = None
    purpose_label: AccountPurpose | None = None
    login_url: str | None = Field(default=None, max_length=2048)
    notes: str | None = None
    base_version: int | None = Field(default=None, ge=1)


ResourceType = Literal[
    "youtube", "course", "documentation", "website", "article", "pdf", "tutorial", "other"
]
ResourceStatus = Literal["not_started", "in_progress", "paused", "completed"]


class ResourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    title: str = Field(min_length=1, max_length=300)
    url: str | None = Field(default=None, max_length=2048)
    resource_type: ResourceType = "other"
    category: str | None = Field(default=None, max_length=120)
    creator_platform: str | None = Field(default=None, max_length=200)
    status: ResourceStatus = "not_started"
    progress_percent: int = Field(default=0, ge=0, le=100)
    resume_point: str | None = Field(default=None, max_length=120)
    resume_seconds: int | None = Field(default=None, ge=0)
    start_date: date | None = None
    last_studied_at: datetime | None = None
    notes: str | None = None
    next_action: str | None = None


class ResourceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=300)
    url: str | None = Field(default=None, max_length=2048)
    resource_type: ResourceType | None = None
    category: str | None = Field(default=None, max_length=120)
    creator_platform: str | None = Field(default=None, max_length=200)
    status: ResourceStatus | None = None
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    resume_point: str | None = Field(default=None, max_length=120)
    resume_seconds: int | None = Field(default=None, ge=0)
    start_date: date | None = None
    last_studied_at: datetime | None = None
    notes: str | None = None
    next_action: str | None = None
    base_version: int | None = Field(default=None, ge=1)


class ResourceProgressUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    progress_percent: int = Field(ge=0, le=100)
    resume_point: str | None = Field(default=None, max_length=120)
    resume_seconds: int | None = Field(default=None, ge=0)
    study_minutes: int | None = Field(default=None, ge=0)
    next_action: str | None = None
    base_version: int | None = Field(default=None, ge=1)


AIPlatform = Literal["chatgpt", "gemini", "claude", "other"]
AIStatus = Literal["active", "paused", "completed", "archived"]


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    account_id: UUID | None = None
    title: str = Field(min_length=1, max_length=300)
    platform: AIPlatform = "chatgpt"
    platform_other_name: str | None = Field(default=None, max_length=120)
    url: str | None = Field(default=None, max_length=2048)
    category: str | None = Field(default=None, max_length=120)
    status: AIStatus = "active"
    last_activity_at: datetime | None = None
    last_discussed_topic: str | None = None
    next_action: str | None = None
    notes: str | None = None


class ConversationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: UUID | None = None
    title: str | None = Field(default=None, min_length=1, max_length=300)
    platform: AIPlatform | None = None
    platform_other_name: str | None = Field(default=None, max_length=120)
    url: str | None = Field(default=None, max_length=2048)
    category: str | None = Field(default=None, max_length=120)
    status: AIStatus | None = None
    last_activity_at: datetime | None = None
    last_discussed_topic: str | None = None
    next_action: str | None = None
    notes: str | None = None
    base_version: int | None = Field(default=None, ge=1)


# --- Group B: Tracks, Topics, Tasks, Projects, Links ---

TrackStatus = Literal["active", "paused", "completed", "archived"]


class TrackCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    color_hex: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    status: TrackStatus = "active"
    progress_percent: int = Field(default=0, ge=0, le=100)
    sort_order: int = 0


class TrackUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    color_hex: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    status: TrackStatus | None = None
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    sort_order: int | None = None
    base_version: int | None = Field(default=None, ge=1)


class TopicCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    track_id: UUID
    parent_topic_id: UUID | None = None
    title: str = Field(min_length=1, max_length=250)
    description: str | None = None
    status: ResourceStatus = "not_started"
    progress_percent: int = Field(default=0, ge=0, le=100)
    notes: str | None = None
    next_action: str | None = None
    sort_order: int = 0


class TopicUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parent_topic_id: UUID | None = None
    title: str | None = Field(default=None, min_length=1, max_length=250)
    description: str | None = None
    status: ResourceStatus | None = None
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    notes: str | None = None
    next_action: str | None = None
    sort_order: int | None = None
    base_version: int | None = Field(default=None, ge=1)


TaskPriority = Literal["low", "medium", "high", "urgent"]
TaskStatus = Literal["todo", "in_progress", "done", "cancelled"]


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    title: str = Field(min_length=1, max_length=300)
    description: str | None = None
    priority: TaskPriority = "medium"
    status: TaskStatus = "todo"
    due_at: datetime | None = None
    notes: str | None = None


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = None
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    due_at: datetime | None = None
    notes: str | None = None
    base_version: int | None = Field(default=None, ge=1)


ProjectStatus = Literal["planning", "in_progress", "on_hold", "completed"]


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    title: str = Field(min_length=1, max_length=250)
    description: str | None = None
    technologies: list[str] = Field(default_factory=list)
    github_url: str | None = Field(default=None, max_length=2048)
    live_url: str | None = Field(default=None, max_length=2048)
    status: ProjectStatus = "planning"
    pending_features: str | None = None
    next_development_task: str | None = None
    notes: str | None = None


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=250)
    description: str | None = None
    technologies: list[str] | None = None
    github_url: str | None = Field(default=None, max_length=2048)
    live_url: str | None = Field(default=None, max_length=2048)
    status: ProjectStatus | None = None
    pending_features: str | None = None
    next_development_task: str | None = None
    notes: str | None = None
    base_version: int | None = Field(default=None, ge=1)


# --- Group C: Focus Sessions & Activity ---

class FocusSessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    resource_id: UUID | None = None
    task_id: UUID | None = None
    objective: str = Field(min_length=1, max_length=300)
    session_notes: str | None = None


class FocusSessionComplete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_notes: str | None = None
    log_activity: bool = True


class ActivityCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    action_type: str = Field(min_length=1, max_length=100)
    summary: str = Field(min_length=1, max_length=500)
    entity_type: str | None = Field(default=None, max_length=64)
    entity_id: UUID | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    study_minutes: int | None = Field(default=None, ge=0)
    occurred_at: datetime | None = None


# --- Group D: Reminders & Weekly Reviews ---

RepeatRule = Literal["once", "retry_30m", "daily_until_done", "weekly", "custom"]
ReminderStatus = Literal["scheduled", "snoozed", "missed", "completed", "cancelled"]


class ReminderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    title: str = Field(min_length=1, max_length=250)
    message: str | None = None
    task_id: UUID | None = None
    resource_id: UUID | None = None
    remind_at: datetime
    repeat_rule: RepeatRule = "once"
    repeat_weekdays: list[int] | None = None
    repeat_interval_minutes: int | None = Field(default=None, gt=0)


class ReminderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=250)
    message: str | None = None
    task_id: UUID | None = None
    resource_id: UUID | None = None
    remind_at: datetime | None = None
    repeat_rule: RepeatRule | None = None
    repeat_weekdays: list[int] | None = None
    repeat_interval_minutes: int | None = Field(default=None, gt=0)
    status: ReminderStatus | None = None
    base_version: int | None = Field(default=None, ge=1)


class ReminderSnooze(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snooze_minutes: int | None = Field(default=None, gt=0, le=10080)
    snoozed_until: datetime | None = None


class PushSubscriptionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: UUID
    endpoint: str = Field(min_length=1, max_length=2048)
    p256dh_key: str = Field(min_length=1)
    auth_key: str = Field(min_length=1)
    user_agent: str | None = Field(default=None, max_length=250)


class WeeklyReviewUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wins_notes: str | None = None
    blockers_notes: str | None = None
    next_week_focus: str | None = None
    status: Literal["draft", "reviewed"] | None = None
    base_version: int | None = Field(default=None, ge=1)


# --- Group E: Backup & Restore ---

class BackupRestoreRequest(BaseModel):
    mode: Literal["merge", "replace"] = "merge"
    confirm_replace: bool = False
    backup: dict[str, Any]
