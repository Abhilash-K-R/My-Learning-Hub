from datetime import datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.domain import AIConversation, LearningResource, Project, Reminder, Task
from app.models.streams import ActivityLog
from app.models.sync import SyncConflict
from app.sync.registry import serialize_model

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
def get_dashboard(
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = ctx.user.id
    tz = ZoneInfo(ctx.user.timezone or "Asia/Kolkata")
    local_today = datetime.now(tz).date()
    week_start = local_today - timedelta(days=local_today.weekday())
    week_end = week_start + timedelta(days=6)
    week_start_utc = datetime.combine(week_start, time.min, tzinfo=tz).astimezone(timezone.utc)
    week_end_utc = datetime.combine(week_end, time.max, tzinfo=tz).astimezone(timezone.utc)

    total_resources = db.execute(
        select(func.count(LearningResource.id)).where(
            LearningResource.user_id == uid, LearningResource.deleted_at.is_(None)
        )
    ).scalar_one()

    res_counts = dict(
        db.execute(
            select(LearningResource.status, func.count(LearningResource.id))
            .where(LearningResource.user_id == uid, LearningResource.deleted_at.is_(None))
            .group_by(LearningResource.status)
        ).all()
    )

    pending_tasks = db.execute(
        select(func.count(Task.id)).where(
            Task.user_id == uid,
            Task.deleted_at.is_(None),
            Task.status.in_(("todo", "in_progress")),
        )
    ).scalar_one()

    active_projects = db.execute(
        select(func.count(Project.id)).where(
            Project.user_id == uid,
            Project.deleted_at.is_(None),
            Project.status == "in_progress",
        )
    ).scalar_one()

    upcoming_reminders_count = db.execute(
        select(func.count(Reminder.id)).where(
            Reminder.user_id == uid,
            Reminder.deleted_at.is_(None),
            Reminder.status.in_(("scheduled", "snoozed", "missed")),
        )
    ).scalar_one()

    open_conflicts = db.execute(
        select(func.count(SyncConflict.id)).where(
            SyncConflict.user_id == uid, SyncConflict.status == "open"
        )
    ).scalar_one()

    continue_learning = db.execute(
        select(LearningResource)
        .where(
            LearningResource.user_id == uid,
            LearningResource.deleted_at.is_(None),
            LearningResource.status.in_(("in_progress", "paused")),
        )
        .order_by(LearningResource.last_studied_at.desc().nullslast(), LearningResource.updated_at.desc())
        .limit(5)
    ).scalars().all()

    recent_conversations = db.execute(
        select(AIConversation)
        .where(AIConversation.user_id == uid, AIConversation.deleted_at.is_(None))
        .order_by(AIConversation.last_activity_at.desc().nullslast(), AIConversation.updated_at.desc())
        .limit(5)
    ).scalars().all()

    upcoming_reminders = db.execute(
        select(Reminder)
        .where(
            Reminder.user_id == uid,
            Reminder.deleted_at.is_(None),
            Reminder.status.in_(("scheduled", "snoozed", "missed")),
        )
        .order_by(Reminder.remind_at.asc())
        .limit(5)
    ).scalars().all()

    recent_activity = db.execute(
        select(ActivityLog)
        .where(ActivityLog.user_id == uid)
        .order_by(ActivityLog.occurred_at.desc())
        .limit(10)
    ).scalars().all()

    week_resources_completed = db.execute(
        select(func.count(LearningResource.id)).where(
            LearningResource.user_id == uid,
            LearningResource.deleted_at.is_(None),
            LearningResource.completed_at >= week_start_utc,
            LearningResource.completed_at <= week_end_utc,
        )
    ).scalar_one()

    week_resources_progressed = db.execute(
        select(func.count(func.distinct(ActivityLog.entity_id))).where(
            ActivityLog.user_id == uid,
            ActivityLog.entity_type == "resource",
            ActivityLog.action_type == "progress_updated",
            ActivityLog.occurred_at >= week_start_utc,
            ActivityLog.occurred_at <= week_end_utc,
        )
    ).scalar_one()

    week_tasks_completed = db.execute(
        select(func.count(Task.id)).where(
            Task.user_id == uid,
            Task.deleted_at.is_(None),
            Task.completed_at >= week_start_utc,
            Task.completed_at <= week_end_utc,
        )
    ).scalar_one()

    week_study_minutes = db.execute(
        select(func.coalesce(func.sum(ActivityLog.study_minutes), 0)).where(
            ActivityLog.user_id == uid,
            ActivityLog.occurred_at >= week_start_utc,
            ActivityLog.occurred_at <= week_end_utc,
        )
    ).scalar_one()

    return {
        "counts": {
            "total_resources": total_resources,
            "resources_in_progress": res_counts.get("in_progress", 0),
            "resources_completed": res_counts.get("completed", 0),
            "resources_paused": res_counts.get("paused", 0),
            "pending_tasks": pending_tasks,
            "active_projects": active_projects,
            "upcoming_reminders": upcoming_reminders_count,
            "open_conflicts": open_conflicts,
        },
        "continue_learning": [serialize_model(r) for r in continue_learning],
        "recent_conversations": [serialize_model(c) for c in recent_conversations],
        "upcoming_reminders": [serialize_model(r) for r in upcoming_reminders],
        "recent_activity": [serialize_model(a) for a in recent_activity],
        "weekly_summary": {
            "week_start_date": week_start.isoformat(),
            "week_end_date": week_end.isoformat(),
            "resources_completed": week_resources_completed,
            "resources_progressed": week_resources_progressed,
            "tasks_completed": week_tasks_completed,
            "study_minutes": int(week_study_minutes or 0),
        },
    }
