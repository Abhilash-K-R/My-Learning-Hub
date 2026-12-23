from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.domain import LearningResource, Reminder, Task
from app.models.identity import PushSubscription
from app.models.streams import NotificationLog
from app.schemas.core import (
    PushSubscriptionCreate,
    ReminderCreate,
    ReminderSnooze,
    ReminderUpdate,
)
from app.services.recycle_bin import upsert_deleted_item
from app.sync.registry import serialize_model
from app.utils.errors import AppError
from app.utils.validators import check_base_version, utcnow, validate_http_url

router = APIRouter(tags=["reminders"])


def _compute_next_trigger(rem: Reminder, now: datetime, tz_name: str) -> datetime | None:
    """Calculate next trigger per ARCHITECTURE.md §7 in user's timezone (stored UTC)."""
    tz = ZoneInfo(tz_name or "Asia/Kolkata")
    if rem.repeat_rule == "once":
        return None
    if rem.repeat_rule == "retry_30m":
        base = max(now, rem.remind_at)
        return base + timedelta(minutes=30)
    if rem.repeat_rule == "daily_until_done":
        local_dt = rem.remind_at.astimezone(tz)
        candidate = local_dt + timedelta(days=1)
        while candidate.astimezone(timezone.utc) <= now:
            candidate += timedelta(days=1)
        return candidate.astimezone(timezone.utc)
    if rem.repeat_rule == "weekly":
        local_dt = rem.remind_at.astimezone(tz)
        # Convert Python weekday (Mon=0..Sun=6) to spec (Sun=0..Sat=6)
        allowed = set(rem.repeat_weekdays or [(local_dt.weekday() + 1) % 7])
        candidate = local_dt + timedelta(days=1)
        for _ in range(14):
            spec_day = (candidate.weekday() + 1) % 7
            if spec_day in allowed and candidate.astimezone(timezone.utc) > now:
                return candidate.astimezone(timezone.utc)
            candidate += timedelta(days=1)
        return (local_dt + timedelta(days=7)).astimezone(timezone.utc)
    if rem.repeat_rule == "custom":
        interval = rem.repeat_interval_minutes or 60
        candidate = rem.remind_at + timedelta(minutes=interval)
        if candidate <= now:
            missed_steps = int((now - rem.remind_at).total_seconds() // (interval * 60)) + 1
            candidate = rem.remind_at + timedelta(minutes=missed_steps * interval)
        return candidate
    return None


@router.get("/reminders")
def list_reminders(
    status: str | None = None,
    due_before: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(Reminder).where(Reminder.user_id == ctx.user.id, Reminder.deleted_at.is_(None))
    if status:
        stmt = stmt.where(Reminder.status == status)
    if due_before:
        stmt = stmt.where(Reminder.remind_at <= due_before)
    rows = db.execute(
        stmt.order_by(Reminder.remind_at.asc()).offset(offset).limit(limit)
    ).scalars().all()
    return [serialize_model(r) for r in rows]


@router.get("/reminders/logs")
def list_notification_logs(
    reminder_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(NotificationLog).where(NotificationLog.user_id == ctx.user.id)
    if reminder_id:
        stmt = stmt.where(NotificationLog.reminder_id == reminder_id)
    rows = db.execute(
        stmt.order_by(NotificationLog.sent_at.desc()).offset(offset).limit(limit)
    ).scalars().all()
    return [serialize_model(r) for r in rows]


@router.post("/reminders", status_code=201)
def create_reminder(
    payload: ReminderCreate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.task_id is not None:
        ok = db.execute(
            select(Task.id).where(
                Task.user_id == ctx.user.id, Task.id == payload.task_id, Task.deleted_at.is_(None)
            )
        ).scalar_one_or_none()
        if ok is None:
            raise AppError(status_code=404, code="not_found", message="Linked task not found.")
    if payload.resource_id is not None:
        ok = db.execute(
            select(LearningResource.id).where(
                LearningResource.user_id == ctx.user.id,
                LearningResource.id == payload.resource_id,
                LearningResource.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if ok is None:
            raise AppError(status_code=404, code="not_found", message="Linked resource not found.")
    if payload.repeat_rule == "custom" and not payload.repeat_interval_minutes:
        raise AppError(
            status_code=422,
            code="validation_error",
            message="repeat_interval_minutes is required for custom repeat rules.",
        )

    now = utcnow()
    rem = Reminder(
        id=payload.id or uuid4(),
        user_id=ctx.user.id,
        title=payload.title.strip(),
        message=payload.message,
        task_id=payload.task_id,
        resource_id=payload.resource_id,
        remind_at=payload.remind_at,
        repeat_rule=payload.repeat_rule,
        repeat_weekdays=payload.repeat_weekdays,
        repeat_interval_minutes=payload.repeat_interval_minutes,
        status="scheduled",
        retry_count=0,
        version=1,
        sync_seq=0,
        created_at=now,
        updated_at=now,
    )
    db.add(rem)
    db.commit()
    db.refresh(rem)
    return serialize_model(rem)


@router.patch("/reminders/{reminder_id}")
def update_reminder(
    reminder_id: UUID,
    payload: ReminderUpdate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rem = db.execute(
        select(Reminder).where(
            Reminder.user_id == ctx.user.id,
            Reminder.id == reminder_id,
            Reminder.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if rem is None:
        raise AppError(status_code=404, code="not_found", message="Reminder not found.")
    check_base_version(rem.version, payload.base_version)

    data = payload.model_dump(exclude_unset=True, exclude={"base_version"})
    if "title" in data and data["title"] is not None:
        data["title"] = data["title"].strip()
    for k, v in data.items():
        setattr(rem, k, v)
    rem.version += 1
    rem.updated_at = utcnow()
    db.commit()
    db.refresh(rem)
    return serialize_model(rem)


@router.post("/reminders/{reminder_id}/snooze")
def snooze_reminder(
    reminder_id: UUID,
    payload: ReminderSnooze,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rem = db.execute(
        select(Reminder).where(
            Reminder.user_id == ctx.user.id,
            Reminder.id == reminder_id,
            Reminder.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if rem is None:
        raise AppError(status_code=404, code="not_found", message="Reminder not found.")
    now = utcnow()
    until = payload.snoozed_until or (now + timedelta(minutes=payload.snooze_minutes or 30))
    rem.status = "snoozed"
    rem.snoozed_until = until
    rem.remind_at = until
    rem.version += 1
    rem.updated_at = now
    db.add(
        NotificationLog(
            user_id=ctx.user.id,
            reminder_id=rem.id,
            channel="in_app",
            delivery_status="dismissed",
            sent_at=now,
            sync_seq=0,
        )
    )
    db.commit()
    db.refresh(rem)
    return serialize_model(rem)


@router.post("/reminders/{reminder_id}/complete")
def complete_reminder(
    reminder_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rem = db.execute(
        select(Reminder).where(
            Reminder.user_id == ctx.user.id,
            Reminder.id == reminder_id,
            Reminder.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if rem is None:
        raise AppError(status_code=404, code="not_found", message="Reminder not found.")

    now = utcnow()
    rem.last_triggered_at = now
    if rem.repeat_rule in ("once", "retry_30m"):
        rem.status = "completed"
        rem.completed_at = now
    else:
        nxt = _compute_next_trigger(rem, now, ctx.user.timezone)
        if nxt is not None:
            rem.remind_at = nxt
            rem.status = "scheduled"
            rem.snoozed_until = None
        else:
            rem.status = "completed"
            rem.completed_at = now

    rem.version += 1
    rem.updated_at = now
    db.add(
        NotificationLog(
            user_id=ctx.user.id,
            reminder_id=rem.id,
            channel="in_app",
            delivery_status="clicked",
            sent_at=now,
            sync_seq=0,
        )
    )
    db.commit()
    db.refresh(rem)
    return serialize_model(rem)


@router.delete("/reminders/{reminder_id}")
def delete_reminder(
    reminder_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    rem = db.execute(
        select(Reminder).where(
            Reminder.user_id == ctx.user.id,
            Reminder.id == reminder_id,
            Reminder.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if rem is None:
        raise AppError(status_code=404, code="not_found", message="Reminder not found.")
    now = utcnow()
    rem.deleted_at = now
    rem.version += 1
    rem.updated_at = now
    upsert_deleted_item(db, user=ctx.user, table_name="reminders", obj=rem, now=now)
    db.commit()
    return {"status": "deleted", "id": str(reminder_id)}


@router.post("/push-subscriptions", status_code=201)
def register_push_subscription(
    payload: PushSubscriptionCreate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    endpoint = validate_http_url(payload.endpoint, "endpoint") or ""
    existing = db.execute(
        select(PushSubscription).where(PushSubscription.endpoint == endpoint)
    ).scalar_one_or_none()
    if existing is not None:
        if existing.user_id != ctx.user.id:
            raise AppError(status_code=403, code="forbidden", message="Subscription belongs to another user.")
        existing.p256dh_key = payload.p256dh_key
        existing.auth_key = payload.auth_key
        existing.is_active = True
        existing.updated_at = utcnow()
        db.commit()
        db.refresh(existing)
        return serialize_model(existing)

    sub = PushSubscription(
        id=uuid4(),
        user_id=ctx.user.id,
        device_id=payload.device_id,
        endpoint=endpoint,
        p256dh_key=payload.p256dh_key,
        auth_key=payload.auth_key,
        user_agent=payload.user_agent,
        is_active=True,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return serialize_model(sub)


@router.delete("/push-subscriptions/{subscription_id}")
def delete_push_subscription(
    subscription_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    sub = db.execute(
        select(PushSubscription).where(
            PushSubscription.user_id == ctx.user.id, PushSubscription.id == subscription_id
        )
    ).scalar_one_or_none()
    if sub is None:
        raise AppError(status_code=404, code="not_found", message="Push subscription not found.")
    db.delete(sub)
    db.commit()
    return {"status": "deleted", "id": str(subscription_id)}
