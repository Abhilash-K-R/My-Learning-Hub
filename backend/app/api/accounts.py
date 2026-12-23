from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_current_context
from app.database.session import get_db
from app.models.domain import AIConversation, Account
from app.models.links import ResourceAccount
from app.schemas.core import AccountCreate, AccountUpdate
from app.services.recycle_bin import upsert_deleted_item
from app.sync.registry import serialize_model
from app.utils.errors import AppError
from app.utils.validators import check_base_version, utcnow, validate_http_url

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("")
def list_accounts(
    category: str | None = None,
    purpose_label: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(Account).where(Account.user_id == ctx.user.id, Account.deleted_at.is_(None))
    if category:
        stmt = stmt.where(Account.category == category)
    if purpose_label:
        stmt = stmt.where(Account.purpose_label == purpose_label)
    rows = db.execute(
        stmt.order_by(Account.service_name.asc(), Account.registered_email.asc())
        .offset(offset)
        .limit(limit)
    ).scalars().all()
    return [serialize_model(r) for r in rows]


@router.post("", status_code=201)
def create_account(
    payload: AccountCreate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    now = utcnow()
    acc = Account(
        id=payload.id or uuid4(),
        user_id=ctx.user.id,
        service_name=payload.service_name.strip(),
        registered_email=payload.registered_email.strip().lower(),
        category=payload.category,
        purpose_label=payload.purpose_label,
        login_url=validate_http_url(payload.login_url, "login_url"),
        notes=payload.notes,
        version=1,
        sync_seq=0,
        created_at=now,
        updated_at=now,
    )
    db.add(acc)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status_code=409,
            code="duplicate_account",
            message="An active account with this service name and email already exists.",
        ) from exc
    db.refresh(acc)
    return serialize_model(acc)


@router.get("/{account_id}")
def get_account(
    account_id: UUID,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    acc = db.execute(
        select(Account).where(
            Account.user_id == ctx.user.id,
            Account.id == account_id,
            Account.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if acc is None:
        raise AppError(status_code=404, code="not_found", message="Account not found.")
    data = serialize_model(acc)
    data["linked_conversations_count"] = len(
        db.execute(
            select(AIConversation.id).where(
                AIConversation.user_id == ctx.user.id,
                AIConversation.account_id == account_id,
                AIConversation.deleted_at.is_(None),
            )
        ).all()
    )
    data["linked_resources_count"] = len(
        db.execute(
            select(ResourceAccount.id).where(
                ResourceAccount.user_id == ctx.user.id,
                ResourceAccount.account_id == account_id,
                ResourceAccount.deleted_at.is_(None),
            )
        ).all()
    )
    return data


@router.patch("/{account_id}")
def update_account(
    account_id: UUID,
    payload: AccountUpdate,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    acc = db.execute(
        select(Account).where(
            Account.user_id == ctx.user.id,
            Account.id == account_id,
            Account.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if acc is None:
        raise AppError(status_code=404, code="not_found", message="Account not found.")
    check_base_version(acc.version, payload.base_version)

    data = payload.model_dump(exclude_unset=True, exclude={"base_version"})
    if "service_name" in data and data["service_name"] is not None:
        data["service_name"] = data["service_name"].strip()
    if "registered_email" in data and data["registered_email"] is not None:
        data["registered_email"] = data["registered_email"].strip().lower()
    if "login_url" in data:
        data["login_url"] = validate_http_url(data["login_url"], "login_url")

    for k, v in data.items():
        setattr(acc, k, v)
    acc.version += 1
    acc.updated_at = utcnow()
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status_code=409,
            code="duplicate_account",
            message="An active account with this service name and email already exists.",
        ) from exc
    db.refresh(acc)
    return serialize_model(acc)


@router.delete("/{account_id}")
def delete_account(
    account_id: UUID,
    base_version: int | None = Query(default=None, ge=1),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    acc = db.execute(
        select(Account).where(
            Account.user_id == ctx.user.id,
            Account.id == account_id,
            Account.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if acc is None:
        raise AppError(status_code=404, code="not_found", message="Account not found.")
    check_base_version(acc.version, base_version)

    now = utcnow()
    acc.deleted_at = now
    acc.version += 1
    acc.updated_at = now
    # Linked AI conversations & resources remain completely untouched and active!
    upsert_deleted_item(db, user=ctx.user, table_name="accounts", obj=acc, now=now)
    db.commit()
    return {"status": "deleted", "id": str(account_id)}
