from datetime import datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.domain import LearningResource, Project, Task, WeeklyReview
from app.models.streams import ActivityLog
from app.schemas.core import WeeklyReviewUpdate
from app.services.recycle_bin import upsert_deleted_item
from app.sync.registry import serialize_model
from app.utils.errors import AppError
from app.utils.validators import check_base_version, utcnow

router = APIRouter(prefix="/weekly-reviews", tags=["weekly_reviews"])


def _compute_metrics_and_suggestions(
    db: Session, user_id: UUID, week_start_utc: datetime, week_end_utc: datetime
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    resources_completed = db.execute(
        select(func.count(LearningResource.id)).where(
            LearningResource.user_id == user_id,
            LearningResource.deleted_at.is_(None),
            LearningResource.completed_at >= week_start_utc,
            LearningResource.completed_at <= week_end_utc,
        )
    ).scalar_one()

    resources_progressed = db.execute(
        select(func.count(func.distinct(ActivityLog.entity_id))).where(
            ActivityLog.user_id == user_id,
            ActivityLog.entity_type == "resource",
            ActivityLog.action_type == "progress_updated",
            ActivityLog.occurred_at >= week_start_utc,
            ActivityLog.occurred_at <= week_end_utc,
        )
    ).scalar_one()

    tasks_completed = db.execute(
        select(func.count(Task.id)).where(
            Task.user_id == user_id,
            Task.deleted_at.is_(None),
            Task.completed_at >= week_start_utc,
            Task.completed_at <= week_end_utc,
        )
    ).scalar_one()

    tasks_pending = db.execute(
        select(func.count(Task.id)).where(
            Task.user_id == user_id,
            Task.deleted_at.is_(None),
            Task.status.in_(("todo", "in_progress")),
        )
    ).scalar_one()

    project_updates = db.execute(
        select(func.count(ActivityLog.id)).where(
            ActivityLog.user_id == user_id,
            ActivityLog.entity_type == "project",
            ActivityLog.occurred_at >= week_start_utc,
            ActivityLog.occurred_at <= week_end_utc,
        )
    ).scalar_one()

    study_minutes = db.execute(
        select(func.coalesce(func.sum(ActivityLog.study_minutes), 0)).where(
            ActivityLog.user_id == user_id,
            ActivityLog.occurred_at >= week_start_utc,
            ActivityLog.occurred_at <= week_end_utc,
        )
    ).scalar_one()

    inactive_cutoff = utcnow() - timedelta(days=7)
    inactive_resources = db.execute(
        select(LearningResource).where(
            LearningResource.user_id == user_id,
            LearningResource.deleted_at.is_(None),
            LearningResource.status.in_(("in_progress", "paused")),
            (LearningResource.last_studied_at.is_(None))
            | (LearningResource.last_studied_at < inactive_cutoff),
        ).limit(5)
    ).scalars().all()

    active_days = db.execute(
        select(func.count(func.distinct(func.date(ActivityLog.occurred_at)))).where(
            ActivityLog.user_id == user_id,
            ActivityLog.occurred_at >= week_start_utc,
            ActivityLog.occurred_at <= week_end_utc,
        )
    ).scalar_one()

    suggestions: list[dict[str, Any]] = []
    for r in inactive_resources[:3]:
        suggestions.append(
            {
                "type": "resume_resource",
                "entity_id": str(r.id),
                "title": f"Resume {r.title}" + (f" from {r.resume_point}" if r.resume_point else ""),
            }
        )
    top_tasks = db.execute(
        select(Task)
        .where(
            Task.user_id == user_id,
            Task.deleted_at.is_(None),
            Task.status.in_(("todo", "in_progress")),
        )
        .order_by(Task.due_at.asc().nullslast())
        .limit(3)
    ).scalars().all()
    for t in top_tasks:
        suggestions.append(
            {"type": "complete_task", "entity_id": str(t.id), "title": f"Finish task: {t.title}"}
        )

    active_projects = db.execute(
        select(func.count(Project.id)).where(
            Project.user_id == user_id,
            Project.deleted_at.is_(None),
            Project.status == "in_progress",
        )
    ).scalar_one()

    metrics = {
        "resources_completed": resources_completed,
        "resources_progressed": resources_progressed,
        "tasks_completed": tasks_completed,
        "tasks_pending": tasks_pending,
        "project_updates": project_updates,
        "active_projects": active_projects,
        "inactive_resources_count": len(inactive_resources),
        "study_minutes": int(study_minutes or 0),
        "active_days": active_days,
    }
    return metrics, suggestions


@router.get("")
def list_weekly_reviews(
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.execute(
        select(WeeklyReview)
        .where(WeeklyReview.user_id == ctx.user.id, WeeklyReview.deleted_at.is_(None))
        .order_by(WeeklyReview.week_start_date.desc())
    ).scalars().all()
    return [serialize_model(r) for r in rows]


@router.get("/current")
def get_or_create_current_review(
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    tz = ZoneInfo(ctx.user.timezone or "Asia/Kolkata")
    local_today = datetime.now(tz).date()
    week_start = local_today - timedelta(days=local_today.weekday())
    week_end = week_start + timedelta(days=6)
    week_start_utc = datetime.combine(week_start, time.min, tzinfo=tz).astimezone(timezone.utc)
    week_end_utc = datetime.combine(week_end, time.max, tzinfo=tz).astimezone(timezone.utc)

    metrics, suggestions = _compute_metrics_and_suggestions(
        db, ctx.user.id, week_start_utc, week_end_utc
    )

    existing = db.execute(
        select(WeeklyReview).where(
            WeeklyReview.user_id == ctx.user.id,
            WeeklyReview.week_start_date == week_start,
            WeeklyReview.deleted_at.is_(None),
        )
    ).scalar_one_or_none()

    now = utcnow()
    if existing is None:
        existing = WeeklyReview(
            id=uuid4(),
            user_id=ctx.user.id,
            week_start_date=week_start,
            week_end_date=week_end,
            metrics_snapshot=metrics,
            suggested_next_actions=suggestions,
            status="draft",
            version=1,
            sync_seq=0,
            created_at=now,
            updated_at=now,
        )
        db.add(existing)
    else:
        existing.metrics_snapshot = metrics
        existing.suggested_next_actions = suggestions
        existing.version += 1
        existing.updated_at = now
    db.commit()
    db.refresh(existing)
    return serialize_model(existing)


@router.patch("/{review_id}")
def update_weekly_review(
    review_id: UUID,
    payload: WeeklyReviewUpdate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rev = db.execute(
        select(WeeklyReview).where(
            WeeklyReview.user_id == ctx.user.id,
            WeeklyReview.id == review_id,
            WeeklyReview.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if rev is None:
        raise AppError(status_code=404, code="not_found", message="Weekly review not found.")
    check_base_version(rev.version, payload.base_version)

    data = payload.model_dump(exclude_unset=True, exclude={"base_version"})
    for k, v in data.items():
        setattr(rev, k, v)
    rev.version += 1
    rev.updated_at = utcnow()
    db.commit()
    db.refresh(rev)
    return serialize_model(rev)


@router.delete("/{review_id}")
def delete_weekly_review(
    review_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    rev = db.execute(
        select(WeeklyReview).where(
            WeeklyReview.user_id == ctx.user.id,
            WeeklyReview.id == review_id,
            WeeklyReview.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if rev is None:
        raise AppError(status_code=404, code="not_found", message="Weekly review not found.")
    now = utcnow()
    rev.deleted_at = now
    rev.version += 1
    rev.updated_at = now
    upsert_deleted_item(db, user=ctx.user, table_name="weekly_reviews", obj=rev, now=now)
    db.commit()
    return {"status": "deleted", "id": str(review_id)}
