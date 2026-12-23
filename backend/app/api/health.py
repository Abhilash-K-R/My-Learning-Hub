from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.utils.errors import AppError

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Cold-start friendly liveness check (no heavy DB query)."""
    return {
        "status": "ok",
        "service": "my-learning-hub",
    }


@router.get("/health/db")
def health_check_db(db: Session = Depends(get_db)) -> dict[str, str]:
    """Verify PostgreSQL connectivity and runtime schema USAGE permission."""
    try:
        db.execute(text("SELECT 1 FROM public.users LIMIT 1")).fetchall()
    except Exception as exc:
        raise AppError(
            status_code=503,
            code="upstream_unavailable",
            message="Database is waking up or temporarily unavailable.",
        ) from exc
    return {"status": "ok", "db": "connected"}
