from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.domain import Task
from app.models.links import TaskLink
from app.schemas.core import TaskCreate, TaskUpdate
from app.services.activity import log_activity
from app.services.recycle_bin import upsert_deleted_item
from app.sync.registry import serialize_model
from app.utils.errors import AppError
from app.utils.validators import check_base_version, utcnow

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("")
def list_tasks(
    status: str | None = None,
    priority: str | None = None,
    due_before: datetime | None = None,
    project_id: UUID | None = None,
    track_id: UUID | None = None,
    resource_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(Task).where(Task.user_id == ctx.user.id, Task.deleted_at.is_(None))
    if status:
        stmt = stmt.where(Task.status == status)
    if priority:
        stmt = stmt.where(Task.priority == priority)
    if due_before:
        stmt = stmt.where(Task.due_at <= due_before)
    if project_id:
        stmt = stmt.join(
            TaskLink,
            (TaskLink.task_id == Task.id)
            & (TaskLink.user_id == ctx.user.id)
            & (TaskLink.project_id == project_id)
            & (TaskLink.deleted_at.is_(None)),
        )
    elif track_id:
        stmt = stmt.join(
            TaskLink,
            (TaskLink.task_id == Task.id)
            & (TaskLink.user_id == ctx.user.id)
            & (TaskLink.track_id == track_id)
            & (TaskLink.deleted_at.is_(None)),
        )
    elif resource_id:
        stmt = stmt.join(
            TaskLink,
            (TaskLink.task_id == Task.id)
            & (TaskLink.user_id == ctx.user.id)
            & (TaskLink.resource_id == resource_id)
            & (TaskLink.deleted_at.is_(None)),
        )

    rows = db.execute(
        stmt.order_by(Task.due_at.asc().nullslast(), Task.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).scalars().all()
    return [serialize_model(r) for r in rows]


@router.post("", status_code=201)
def create_task(
    payload: TaskCreate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    now = utcnow()
    task = Task(
        id=payload.id or uuid4(),
        user_id=ctx.user.id,
        title=payload.title.strip(),
        description=payload.description,
        priority=payload.priority,
        status=payload.status,
        due_at=payload.due_at,
        completed_at=now if payload.status == "done" else None,
        notes=payload.notes,
        version=1,
        sync_seq=0,
        created_at=now,
        updated_at=now,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return serialize_model(task)


@router.get("/{task_id}")
def get_task(
    task_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    task = db.execute(
        select(Task).where(
            Task.user_id == ctx.user.id,
            Task.id == task_id,
            Task.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if task is None:
        raise AppError(status_code=404, code="not_found", message="Task not found.")
    links = db.execute(
        select(TaskLink).where(
            TaskLink.user_id == ctx.user.id,
            TaskLink.task_id == task_id,
            TaskLink.deleted_at.is_(None),
        )
    ).scalars().all()
    data = serialize_model(task)
    data["links"] = [serialize_model(l) for l in links]
    return data


@router.patch("/{task_id}")
def update_task(
    task_id: UUID,
    payload: TaskUpdate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    task = db.execute(
        select(Task).where(
            Task.user_id == ctx.user.id,
            Task.id == task_id,
            Task.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if task is None:
        raise AppError(status_code=404, code="not_found", message="Task not found.")
    check_base_version(task.version, payload.base_version)

    now = utcnow()
    old_status = task.status
    data = payload.model_dump(exclude_unset=True, exclude={"base_version"})
    if "title" in data and data["title"] is not None:
        data["title"] = data["title"].strip()
    for k, v in data.items():
        setattr(task, k, v)
    if task.status == "done" and old_status != "done":
        task.completed_at = now
    elif task.status != "done" and old_status == "done":
        task.completed_at = None
    task.version += 1
    task.updated_at = now
    db.commit()
    db.refresh(task)
    return serialize_model(task)


@router.post("/{task_id}/complete")
def complete_task(
    task_id: UUID,
    base_version: int | None = Query(default=None, ge=1),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    task = db.execute(
        select(Task).where(
            Task.user_id == ctx.user.id,
            Task.id == task_id,
            Task.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if task is None:
        raise AppError(status_code=404, code="not_found", message="Task not found.")
    check_base_version(task.version, base_version)

    now = utcnow()
    task.status = "done"
    task.completed_at = now
    task.version += 1
    task.updated_at = now
    log_activity(
        db,
        user_id=ctx.user.id,
        action_type="task_completed",
        entity_type="task",
        entity_id=task.id,
        summary=f"Completed task: {task.title}",
        occurred_at=now,
    )
    db.commit()
    db.refresh(task)
    return serialize_model(task)


@router.delete("/{task_id}")
def delete_task(
    task_id: UUID,
    base_version: int | None = Query(default=None, ge=1),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    task = db.execute(
        select(Task).where(
            Task.user_id == ctx.user.id,
            Task.id == task_id,
            Task.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if task is None:
        raise AppError(status_code=404, code="not_found", message="Task not found.")
    check_base_version(task.version, base_version)

    now = utcnow()
    task.deleted_at = now
    task.version += 1
    task.updated_at = now
    upsert_deleted_item(db, user=ctx.user, table_name="tasks", obj=task, now=now)
    db.commit()
    return {"status": "deleted", "id": str(task_id)}
