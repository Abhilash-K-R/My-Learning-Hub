import csv
import io
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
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
from app.models.sync import DeletedItem
from app.schemas.core import BackupRestoreRequest
from app.sync.registry import serialize_model
from app.utils.errors import AppError
from app.utils.validators import utcnow

router = APIRouter(prefix="/backup", tags=["backup"])

BACKUP_SCHEMA_VERSION = "1.0"

# Strict topological restore order per DATABASE.md §6.2
RESTORE_ORDER: list[tuple[str, Any]] = [
    ("accounts", Account),
    ("learning_tracks", LearningTrack),
    ("roadmap_topics", RoadmapTopic),
    ("learning_resources", LearningResource),
    ("ai_conversations", AIConversation),
    ("projects", Project),
    ("tasks", Task),
    ("reminders", Reminder),
    ("weekly_reviews", WeeklyReview),
    ("focus_sessions", FocusSession),
    ("track_resources", TrackResource),
    ("track_conversations", TrackConversation),
    ("track_projects", TrackProject),
    ("project_resources", ProjectResource),
    ("project_conversations", ProjectConversation),
    ("resource_accounts", ResourceAccount),
    ("task_links", TaskLink),
    ("activity_logs", ActivityLog),
    ("notification_logs", NotificationLog),
    ("deleted_items", DeletedItem),
]

CSV_ALLOWED_TABLES = {
    "learning_resources": LearningResource,
    "ai_conversations": AIConversation,
    "accounts": Account,
    "projects": Project,
    "tasks": Task,
    "roadmap_topics": RoadmapTopic,
    "activity_logs": ActivityLog,
    "reminders": Reminder,
    "focus_sessions": FocusSession,
}


def _validate_backup_payload(backup: dict[str, Any]) -> tuple[bool, dict[str, int], list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    counts: dict[str, int] = {}

    if not isinstance(backup, dict):
        return False, counts, ["Backup must be a JSON object."], warnings

    version = backup.get("schema_version")
    if version != BACKUP_SCHEMA_VERSION:
        errors.append(
            f"Unsupported schema_version '{version}'. Expected '{BACKUP_SCHEMA_VERSION}'."
        )

    data = backup.get("data")
    if not isinstance(data, dict):
        errors.append("Missing or invalid 'data' object in backup.")
        return False, counts, errors, warnings

    id_sets: dict[str, set[str]] = {}
    for table_name, _ in RESTORE_ORDER:
        rows = data.get(table_name, [])
        if not isinstance(rows, list):
            errors.append(f"Table '{table_name}' must be a list.")
            continue
        counts[table_name] = len(rows)
        seen: set[str] = set()
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                errors.append(f"{table_name}[{idx}] must be an object.")
                continue
            rid = row.get("id")
            try:
                UUID(str(rid))
            except Exception:
                errors.append(f"{table_name}[{idx}] has invalid UUID 'id'.")
                continue
            if str(rid) in seen:
                warnings.append(f"Duplicate ID {rid} in {table_name}.")
            seen.add(str(rid))
            if "progress_percent" in row and row["progress_percent"] is not None:
                p = row["progress_percent"]
                if not isinstance(p, int) or p < 0 or p > 100:
                    errors.append(f"{table_name}[{idx}].progress_percent must be 0..100.")
        id_sets[table_name] = seen

    # Validate internal FK consistency on roadmap_topics -> learning_tracks
    track_ids = id_sets.get("learning_tracks", set())
    for idx, row in enumerate(data.get("roadmap_topics", []) if isinstance(data.get("roadmap_topics"), list) else []):
        if isinstance(row, dict) and row.get("track_id") and str(row["track_id"]) not in track_ids:
            errors.append(f"roadmap_topics[{idx}] references missing track_id '{row['track_id']}'.")

    return len(errors) == 0, counts, errors, warnings


def _sort_topics_top_down(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order roadmap_topics so parents are inserted before children."""
    ordered: list[dict[str, Any]] = []
    placed: set[str] = set()
    remaining = list(rows)
    for _ in range(len(rows) + 1):
        if not remaining:
            break
        batch = [
            r for r in remaining
            if not r.get("parent_topic_id") or str(r["parent_topic_id"]) in placed
        ]
        if not batch:
            ordered.extend(remaining)
            break
        ordered.extend(batch)
        placed.update(str(r["id"]) for r in batch)
        batch_ids = {str(r["id"]) for r in batch}
        remaining = [r for r in remaining if str(r["id"]) not in batch_ids]
    return ordered


@router.get("/export.json")
def export_json_backup(
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Export full JSON backup (strictly excludes identity keys, sessions, push & sync tables)."""
    uid = ctx.user.id
    data: dict[str, list[dict[str, Any]]] = {}
    for table_name, model in RESTORE_ORDER:
        rows = db.execute(select(model).where(model.user_id == uid)).scalars().all()
        data[table_name] = [serialize_model(r) for r in rows]

    return {
        "schema_version": BACKUP_SCHEMA_VERSION,
        "exported_at": utcnow().isoformat(),
        "app_version": "0.4.0",
        "user_preferences": {
            "timezone": ctx.user.timezone,
            "weekly_review_day": ctx.user.weekly_review_day,
            "recycle_bin_retention_days": ctx.user.recycle_bin_retention_days,
            "notification_prefs": ctx.user.notification_prefs,
        },
        "data": data,
    }


def _csv_safe_cell(value: Any) -> Any:
    """Neutralize CSV/Excel formula injection (OWASP recommendation)."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{value}"
    return value


@router.get("/export.csv")
def export_csv_table(
    table: str = Query(...),
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    model = CSV_ALLOWED_TABLES.get(table)
    if model is None:
        raise AppError(
            status_code=400,
            code="bad_request",
            message=f"CSV export is not supported for '{table}'.",
        )
    rows = db.execute(select(model).where(model.user_id == ctx.user.id)).scalars().all()
    buf = io.StringIO()
    cols = [c.name for c in model.__table__.columns if c.name != "user_id"]
    writer = csv.DictWriter(buf, fieldnames=cols)
    writer.writeheader()
    for r in rows:
        serialized = serialize_model(r)
        writer.writerow({k: _csv_safe_cell(serialized.get(k, "")) for k in cols})
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{table}.csv"'},
    )


@router.post("/validate")
def validate_backup(
    backup: dict[str, Any],
    _ctx: AuthenticatedContext = Depends(get_current_context),
) -> dict[str, Any]:
    valid, counts, errors, warnings = _validate_backup_payload(backup)
    if not valid:
        raise AppError(
            status_code=400,
            code="invalid_backup",
            message="Backup validation failed. No data was modified.",
            details=[{"field": "backup", "issue": e} for e in errors],
        )
    return {"valid": True, "counts": counts, "warnings": warnings}


@router.post("/restore")
def restore_backup(
    payload: BackupRestoreRequest,
    ctx: AuthenticatedContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.mode == "replace" and not payload.confirm_replace:
        raise AppError(
            status_code=400,
            code="confirmation_required",
            message="Replace restore requires explicit confirm_replace=true.",
        )

    valid, counts, errors, warnings = _validate_backup_payload(payload.backup)
    if not valid:
        raise AppError(
            status_code=400,
            code="invalid_backup",
            message="Backup validation failed. No data was modified.",
            details=[{"field": "backup", "issue": e} for e in errors],
        )

    data = payload.backup["data"]
    uid = ctx.user.id
    restored_counts: dict[str, int] = {}

    try:
        # Update non-secret user preferences only — NEVER overwrite id or google_sub!
        prefs = payload.backup.get("user_preferences")
        if isinstance(prefs, dict):
            for key in ("timezone", "weekly_review_day", "recycle_bin_retention_days", "notification_prefs"):
                if key in prefs and prefs[key] is not None:
                    setattr(ctx.user, key, prefs[key])
            ctx.user.updated_at = utcnow()

        if payload.mode == "replace":
            # Delete mutable + join + deleted_items in reverse topological order.
            # NOTE: activity_logs & notification_logs are append-only (mlh_app cannot DELETE them).
            for table_name, model in reversed(RESTORE_ORDER):
                if table_name in ("activity_logs", "notification_logs"):
                    continue
                if table_name == "roadmap_topics":
                    remaining = list(
                        db.execute(select(RoadmapTopic).where(RoadmapTopic.user_id == uid)).scalars().all()
                    )
                    while remaining:
                        parent_ids = {t.parent_topic_id for t in remaining if t.parent_topic_id}
                        leaves = [t for t in remaining if t.id not in parent_ids] or remaining
                        for leaf in leaves:
                            db.delete(leaf)
                            db.flush()
                        leaf_ids = {t.id for t in leaves}
                        remaining = [t for t in remaining if t.id not in leaf_ids]
                    continue
                existing_rows = db.execute(select(model).where(model.user_id == uid)).scalars().all()
                for row in existing_rows:
                    db.delete(row)
                db.flush()

        for table_name, model in RESTORE_ORDER:
            rows = data.get(table_name, [])
            if table_name == "roadmap_topics":
                rows = _sort_topics_top_down(rows)

            allowed_cols = {c.name for c in model.__table__.columns} - {"user_id", "sync_seq"}
            inserted_or_updated = 0
            for raw in rows:
                rid = UUID(str(raw["id"]))
                clean = {k: v for k, v in raw.items() if k in allowed_cols}
                clean["id"] = rid
                existing = db.execute(
                    select(model).where(model.user_id == uid, model.id == rid)
                ).scalar_one_or_none()
                if existing is None:
                    db.add(model(user_id=uid, sync_seq=0, **clean))
                    inserted_or_updated += 1
                elif table_name not in ("activity_logs", "notification_logs"):
                    for k, v in clean.items():
                        if k == "id":
                            continue
                        setattr(existing, k, v)
                    if hasattr(existing, "version"):
                        existing.version = max(existing.version + 1, int(raw.get("version") or 1))
                    inserted_or_updated += 1
            db.flush()
            restored_counts[table_name] = inserted_or_updated

        db.commit()
    except (IntegrityError, ValueError, TypeError) as exc:
        db.rollback()
        raise AppError(
            status_code=400,
            code="restore_failed",
            message=f"Restore rolled back safely: {str(getattr(exc, 'orig', exc)).splitlines()[0][:200]}",
        ) from exc

    return {
        "status": "restored",
        "mode": payload.mode,
        "counts": restored_counts,
        "warnings": warnings,
    }
