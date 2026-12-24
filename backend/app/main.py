from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.accounts import router as accounts_router
from app.api.activity import router as activity_router
from app.api.auth import router as auth_router
from app.api.backup import router as backup_router
from app.api.conversations import router as conversations_router
from app.api.dashboard import router as dashboard_router
from app.api.focus_sessions import router as focus_sessions_router
from app.api.health import router as health_router
from app.api.links import router as links_router
from app.api.projects import router as projects_router
from app.api.recycle_bin import router as recycle_bin_router
from app.api.reminders import router as reminders_router
from app.api.resources import router as resources_router
from app.api.roadmap_topics import router as roadmap_topics_router
from app.api.search import router as search_router
from app.api.sync import router as sync_router
from app.api.tasks import router as tasks_router
from app.api.tracks import router as tracks_router
from app.api.weekly_reviews import router as weekly_reviews_router
from app.config import get_settings
from app.utils.errors import (
    AppError,
    app_error_handler,
    unhandled_exception_handler,
    validation_error_handler,
)


def create_app() -> FastAPI:
    settings = get_settings()
    is_prod = settings.app_env.lower() == "production"

    app = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
    )

    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Device-Id"],
    )

    @app.middleware("http")
    async def add_security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            if is_prod or request.url.path.startswith("/api/auth"):
                response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        if is_prod:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    app.include_router(health_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(sync_router, prefix="/api")
    app.include_router(dashboard_router, prefix="/api")
    app.include_router(accounts_router, prefix="/api")
    app.include_router(resources_router, prefix="/api")
    app.include_router(conversations_router, prefix="/api")
    app.include_router(tracks_router, prefix="/api")
    app.include_router(roadmap_topics_router, prefix="/api")
    app.include_router(tasks_router, prefix="/api")
    app.include_router(projects_router, prefix="/api")
    app.include_router(links_router, prefix="/api")
    app.include_router(focus_sessions_router, prefix="/api")
    app.include_router(activity_router, prefix="/api")
    app.include_router(search_router, prefix="/api")
    app.include_router(reminders_router, prefix="/api")
    app.include_router(weekly_reviews_router, prefix="/api")
    app.include_router(recycle_bin_router, prefix="/api")
    app.include_router(backup_router, prefix="/api")
    return app


app = create_app()
