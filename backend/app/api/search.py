from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import String, cast, or_, select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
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
from app.models.streams import ActivityLog
from app.sync.registry import serialize_model

router = APIRouter(prefix="/search", tags=["search"])

ALL_SEARCH_MODULES = (
    "learning_resources",
    "ai_conversations",
    "accounts",
    "projects",
    "learning_tracks",
    "roadmap_topics",
    "tasks",
    "reminders",
    "activity_logs",
    "weekly_reviews",
    "focus_sessions",
)


@router.get("")
def universal_search(
    q: str = Query(min_length=1, max_length=200),
    types: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Universal search across all 11 content modules with strict user ownership filtering."""
    uid = ctx.user.id
    needle = f"%{q.strip()}%"
    requested = (
        {t.strip() for t in types.split(",") if t.strip()} & set(ALL_SEARCH_MODULES)
        if types
        else set(ALL_SEARCH_MODULES)
    )
    per_module_limit = max(5, min(limit, 50))
    groups: dict[str, list[dict[str, Any]]] = {}

    def _run(key: str, model: Any, predicates: list[Any], active_only: bool = True) -> None:
        if key not in requested:
            return
        stmt = select(model).where(model.user_id == uid, or_(*predicates))
        if active_only:
            stmt = stmt.where(model.deleted_at.is_(None))
        rows = db.execute(stmt.limit(per_module_limit)).scalars().all()
        if rows:
            groups[key] = [serialize_model(r) for r in rows]

    _run(
        "learning_resources",
        LearningResource,
        [
            LearningResource.title.ilike(needle),
            LearningResource.category.ilike(needle),
            LearningResource.creator_platform.ilike(needle),
            LearningResource.resume_point.ilike(needle),
            LearningResource.notes.ilike(needle),
            LearningResource.next_action.ilike(needle),
        ],
    )
    _run(
        "ai_conversations",
        AIConversation,
        [
            AIConversation.title.ilike(needle),
            AIConversation.platform.ilike(needle),
            AIConversation.platform_other_name.ilike(needle),
            AIConversation.category.ilike(needle),
            AIConversation.last_discussed_topic.ilike(needle),
            AIConversation.notes.ilike(needle),
            AIConversation.next_action.ilike(needle),
        ],
    )
    _run(
        "accounts",
        Account,
        [
            Account.service_name.ilike(needle),
            Account.registered_email.ilike(needle),
            Account.category.ilike(needle),
            Account.purpose_label.ilike(needle),
            Account.notes.ilike(needle),
        ],
    )
    _run(
        "projects",
        Project,
        [
            Project.title.ilike(needle),
            Project.description.ilike(needle),
            cast(Project.technologies, String).ilike(needle),
            Project.pending_features.ilike(needle),
            Project.next_development_task.ilike(needle),
            Project.notes.ilike(needle),
        ],
    )
    _run(
        "learning_tracks",
        LearningTrack,
        [
            LearningTrack.title.ilike(needle),
            LearningTrack.description.ilike(needle),
        ],
    )
    _run(
        "roadmap_topics",
        RoadmapTopic,
        [
            RoadmapTopic.title.ilike(needle),
            RoadmapTopic.description.ilike(needle),
            RoadmapTopic.notes.ilike(needle),
            RoadmapTopic.next_action.ilike(needle),
        ],
    )
    _run(
        "tasks",
        Task,
        [
            Task.title.ilike(needle),
            Task.description.ilike(needle),
            Task.notes.ilike(needle),
        ],
    )
    _run(
        "reminders",
        Reminder,
        [
            Reminder.title.ilike(needle),
            Reminder.message.ilike(needle),
        ],
    )
    _run(
        "activity_logs",
        ActivityLog,
        [
            ActivityLog.summary.ilike(needle),
            ActivityLog.action_type.ilike(needle),
        ],
        active_only=False,
    )
    _run(
        "weekly_reviews",
        WeeklyReview,
        [
            WeeklyReview.wins_notes.ilike(needle),
            WeeklyReview.blockers_notes.ilike(needle),
            WeeklyReview.next_week_focus.ilike(needle),
        ],
    )
    _run(
        "focus_sessions",
        FocusSession,
        [
            FocusSession.objective.ilike(needle),
            FocusSession.session_notes.ilike(needle),
        ],
    )

    total = sum(len(items) for items in groups.values())
    return {"query": q, "total": total, "groups": groups}
