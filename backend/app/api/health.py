from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Cold-start friendly liveness check (no heavy DB query)."""
    return {
        "status": "ok",
        "service": "my-learning-hub",
    }
