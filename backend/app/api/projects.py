from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.domain import AIConversation, LearningResource, Project, Task
from app.models.links import ProjectConversation, ProjectResource, TaskLink, TrackProject
from app.schemas.core import ProjectCreate, ProjectUpdate
from app.services.activity import log_activity
from app.services.recycle_bin import upsert_deleted_item
from app.sync.registry import serialize_model
from app.utils.errors import AppError
from app.utils.validators import check_base_version, utcnow, validate_http_url

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("")
def list_projects(
    status: str | None = None,
    technology: str | None = None,
    track_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(Project).where(Project.user_id == ctx.user.id, Project.deleted_at.is_(None))
    if status:
        stmt = stmt.where(Project.status == status)
    if technology:
        stmt = stmt.where(Project.technologies.any(technology))
    if track_id:
        stmt = stmt.join(
            TrackProject,
            (TrackProject.project_id == Project.id)
            & (TrackProject.user_id == ctx.user.id)
            & (TrackProject.track_id == track_id)
            & (TrackProject.deleted_at.is_(None)),
        )
    rows = db.execute(stmt.order_by(Project.updated_at.desc()).offset(offset).limit(limit)).scalars().all()
    return [serialize_model(r) for r in rows]


@router.post("", status_code=201)
def create_project(
    payload: ProjectCreate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    now = utcnow()
    proj = Project(
        id=payload.id or uuid4(),
        user_id=ctx.user.id,
        title=payload.title.strip(),
        description=payload.description,
        technologies=[t.strip() for t in payload.technologies if t.strip()],
        github_url=validate_http_url(payload.github_url, "github_url"),
        live_url=validate_http_url(payload.live_url, "live_url"),
        status=payload.status,
        pending_features=payload.pending_features,
        next_development_task=payload.next_development_task,
        notes=payload.notes,
        completed_at=now if payload.status == "completed" else None,
        version=1,
        sync_seq=0,
        created_at=now,
        updated_at=now,
    )
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return serialize_model(proj)


@router.get("/{project_id}")
def get_project(
    project_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    proj = db.execute(
        select(Project).where(
            Project.user_id == ctx.user.id,
            Project.id == project_id,
            Project.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if proj is None:
        raise AppError(status_code=404, code="not_found", message="Project not found.")

    resources = db.execute(
        select(LearningResource)
        .join(
            ProjectResource,
            (ProjectResource.resource_id == LearningResource.id)
            & (ProjectResource.user_id == ctx.user.id)
            & (ProjectResource.project_id == project_id)
            & (ProjectResource.deleted_at.is_(None)),
        )
        .where(LearningResource.user_id == ctx.user.id, LearningResource.deleted_at.is_(None))
    ).scalars().all()

    conversations = db.execute(
        select(AIConversation)
        .join(
            ProjectConversation,
            (ProjectConversation.conversation_id == AIConversation.id)
            & (ProjectConversation.user_id == ctx.user.id)
            & (ProjectConversation.project_id == project_id)
            & (ProjectConversation.deleted_at.is_(None)),
        )
        .where(AIConversation.user_id == ctx.user.id, AIConversation.deleted_at.is_(None))
    ).scalars().all()

    tasks = db.execute(
        select(Task)
        .join(
            TaskLink,
            (TaskLink.task_id == Task.id)
            & (TaskLink.user_id == ctx.user.id)
            & (TaskLink.project_id == project_id)
            & (TaskLink.deleted_at.is_(None)),
        )
        .where(Task.user_id == ctx.user.id, Task.deleted_at.is_(None))
    ).scalars().all()

    data = serialize_model(proj)
    data["resources"] = [serialize_model(r) for r in resources]
    data["conversations"] = [serialize_model(c) for c in conversations]
    data["tasks"] = [serialize_model(t) for t in tasks]
    return data


@router.patch("/{project_id}")
def update_project(
    project_id: UUID,
    payload: ProjectUpdate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    proj = db.execute(
        select(Project).where(
            Project.user_id == ctx.user.id,
            Project.id == project_id,
            Project.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if proj is None:
        raise AppError(status_code=404, code="not_found", message="Project not found.")
    check_base_version(proj.version, payload.base_version)

    now = utcnow()
    old_status = proj.status
    data = payload.model_dump(exclude_unset=True, exclude={"base_version"})
    if "github_url" in data:
        data["github_url"] = validate_http_url(data["github_url"], "github_url")
    if "live_url" in data:
        data["live_url"] = validate_http_url(data["live_url"], "live_url")
    if "title" in data and data["title"] is not None:
        data["title"] = data["title"].strip()
    if "technologies" in data and data["technologies"] is not None:
        data["technologies"] = [t.strip() for t in data["technologies"] if t.strip()]

    for k, v in data.items():
        setattr(proj, k, v)
    if proj.status == "completed" and old_status != "completed":
        proj.completed_at = now
    elif proj.status != "completed" and old_status == "completed":
        proj.completed_at = None

    proj.version += 1
    proj.updated_at = now
    log_activity(
        db,
        user_id=ctx.user.id,
        action_type="project_updated",
        entity_type="project",
        entity_id=proj.id,
        summary=f"Updated project: {proj.title}",
        occurred_at=now,
    )
    db.commit()
    db.refresh(proj)
    return serialize_model(proj)


@router.delete("/{project_id}")
def delete_project(
    project_id: UUID,
    base_version: int | None = Query(default=None, ge=1),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    proj = db.execute(
        select(Project).where(
            Project.user_id == ctx.user.id,
            Project.id == project_id,
            Project.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if proj is None:
        raise AppError(status_code=404, code="not_found", message="Project not found.")
    check_base_version(proj.version, base_version)

    now = utcnow()
    proj.deleted_at = now
    proj.version += 1
    proj.updated_at = now
    upsert_deleted_item(db, user=ctx.user, table_name="projects", obj=proj, now=now)
    db.commit()
    return {"status": "deleted", "id": str(project_id)}
