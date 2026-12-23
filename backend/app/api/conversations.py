from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.domain import AIConversation, Account
from app.models.links import ProjectConversation, TrackConversation
from app.schemas.core import ConversationCreate, ConversationUpdate
from app.services.activity import log_activity
from app.services.recycle_bin import upsert_deleted_item
from app.sync.registry import serialize_model
from app.utils.errors import AppError
from app.utils.validators import check_base_version, utcnow, validate_http_url

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _verify_account_ownership(db: Session, user_id: UUID, account_id: UUID | None) -> None:
    if account_id is None:
        return
    exists = db.execute(
        select(Account.id).where(
            Account.user_id == user_id,
            Account.id == account_id,
            Account.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if exists is None:
        raise AppError(status_code=404, code="not_found", message="Linked account not found.")


@router.get("")
def list_conversations(
    platform: str | None = None,
    account_id: UUID | None = None,
    status: str | None = None,
    track_id: UUID | None = None,
    project_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(AIConversation).where(
        AIConversation.user_id == ctx.user.id,
        AIConversation.deleted_at.is_(None),
    )
    if platform:
        stmt = stmt.where(AIConversation.platform == platform)
    if account_id:
        stmt = stmt.where(AIConversation.account_id == account_id)
    if status:
        stmt = stmt.where(AIConversation.status == status)
    if track_id:
        stmt = stmt.join(
            TrackConversation,
            (TrackConversation.conversation_id == AIConversation.id)
            & (TrackConversation.user_id == ctx.user.id)
            & (TrackConversation.track_id == track_id)
            & (TrackConversation.deleted_at.is_(None)),
        )
    if project_id:
        stmt = stmt.join(
            ProjectConversation,
            (ProjectConversation.conversation_id == AIConversation.id)
            & (ProjectConversation.user_id == ctx.user.id)
            & (ProjectConversation.project_id == project_id)
            & (ProjectConversation.deleted_at.is_(None)),
        )
    rows = db.execute(
        stmt.order_by(AIConversation.last_activity_at.desc().nullslast(), AIConversation.updated_at.desc())
        .offset(offset)
        .limit(limit)
    ).scalars().all()
    return [serialize_model(r) for r in rows]


@router.post("", status_code=201)
def create_conversation(
    payload: ConversationCreate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _verify_account_ownership(db, ctx.user.id, payload.account_id)
    now = utcnow()
    conv = AIConversation(
        id=payload.id or uuid4(),
        user_id=ctx.user.id,
        account_id=payload.account_id,
        title=payload.title.strip(),
        platform=payload.platform,
        platform_other_name=payload.platform_other_name,
        url=validate_http_url(payload.url, "url"),
        category=payload.category,
        status=payload.status,
        last_activity_at=payload.last_activity_at or now,
        last_discussed_topic=payload.last_discussed_topic,
        next_action=payload.next_action,
        notes=payload.notes,
        version=1,
        sync_seq=0,
        created_at=now,
        updated_at=now,
    )
    db.add(conv)
    db.flush()
    log_activity(
        db,
        user_id=ctx.user.id,
        action_type="conversation_added",
        entity_type="conversation",
        entity_id=conv.id,
        summary=f"Saved AI conversation: {conv.title}",
        occurred_at=now,
    )
    db.commit()
    db.refresh(conv)
    return serialize_model(conv)


@router.get("/{conversation_id}")
def get_conversation(
    conversation_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conv = db.execute(
        select(AIConversation).where(
            AIConversation.user_id == ctx.user.id,
            AIConversation.id == conversation_id,
            AIConversation.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if conv is None:
        raise AppError(status_code=404, code="not_found", message="AI conversation not found.")
    return serialize_model(conv)


@router.patch("/{conversation_id}")
def update_conversation(
    conversation_id: UUID,
    payload: ConversationUpdate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conv = db.execute(
        select(AIConversation).where(
            AIConversation.user_id == ctx.user.id,
            AIConversation.id == conversation_id,
            AIConversation.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if conv is None:
        raise AppError(status_code=404, code="not_found", message="AI conversation not found.")
    check_base_version(conv.version, payload.base_version)

    data = payload.model_dump(exclude_unset=True, exclude={"base_version"})
    if "account_id" in data:
        _verify_account_ownership(db, ctx.user.id, data["account_id"])
    if "url" in data:
        data["url"] = validate_http_url(data["url"], "url")
    if "title" in data and data["title"] is not None:
        data["title"] = data["title"].strip()

    for k, v in data.items():
        setattr(conv, k, v)
    conv.version += 1
    conv.updated_at = utcnow()
    db.commit()
    db.refresh(conv)
    return serialize_model(conv)


@router.delete("/{conversation_id}")
def delete_conversation(
    conversation_id: UUID,
    base_version: int | None = Query(default=None, ge=1),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conv = db.execute(
        select(AIConversation).where(
            AIConversation.user_id == ctx.user.id,
            AIConversation.id == conversation_id,
            AIConversation.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if conv is None:
        raise AppError(status_code=404, code="not_found", message="AI conversation not found.")
    check_base_version(conv.version, base_version)

    now = utcnow()
    conv.deleted_at = now
    conv.version += 1
    conv.updated_at = now
    upsert_deleted_item(db, user=ctx.user, table_name="ai_conversations", obj=conv, now=now)
    db.commit()
    return {"status": "deleted", "id": str(conversation_id)}
