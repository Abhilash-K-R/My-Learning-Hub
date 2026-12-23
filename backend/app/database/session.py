from collections.abc import Generator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Lazily create the runtime PostgreSQL engine (uses `mlh_app` DATABASE_URL)."""
    global _engine
    if _engine is None:
        settings = get_settings()
        if not settings.database_url:
            raise RuntimeError("DATABASE_URL is not configured.")
        _engine = create_engine(
            settings.database_url,
            pool_pre_ping=True,
            future=True,
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped DB session."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


def get_read_committed_pull_db() -> Generator[Session, None, None]:
    """Session helper for `/api/sync/pull` enforcing READ COMMITTED isolation."""
    db = get_session_factory()()
    try:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL READ COMMITTED"))
        yield db
    finally:
        db.close()
