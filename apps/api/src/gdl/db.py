"""SQLAlchemy 2.0 engine and session management (PostgreSQL-first, SQLite-compatible)."""

from __future__ import annotations

from collections.abc import Generator
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from gdl.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all Game Data Lab ORM models."""


def ensure_utc(dt: datetime) -> datetime:
    """Normalize a datetime to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_utc_z(dt: datetime) -> str:
    """Format a datetime as ISO-8601 UTC ending with 'Z' (YYYY-MM-DDTHH:MM:SSZ)."""
    return ensure_utc(dt).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine tuned for PostgreSQL (or SQLite fallback)."""
    is_sqlite = database_url.startswith("sqlite")
    kwargs: dict[str, Any] = {
        "future": True,
        "pool_pre_ping": True,
    }
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(database_url, **kwargs)

    if is_sqlite:

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    return engine


_engine_cache: dict[str, Engine] = {}
_sessionmaker_cache: dict[str, sessionmaker[Session]] = {}


def get_engine(database_url: str | None = None) -> Engine:
    url = database_url or get_settings().database_url
    engine = _engine_cache.get(url)
    if engine is None:
        engine = build_engine(url)
        _engine_cache[url] = engine
        _sessionmaker_cache[url] = sessionmaker(
            bind=engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return engine


def get_sessionmaker(database_url: str | None = None) -> sessionmaker[Session]:
    url = database_url or get_settings().database_url
    get_engine(url)
    return _sessionmaker_cache[url]


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    factory = get_sessionmaker()
    session = factory()
    try:
        yield session
    finally:
        session.close()


def dispose_engines() -> None:
    """Dispose all cached engines (useful in tests and shutdown)."""
    for engine in _engine_cache.values():
        engine.dispose()
    _engine_cache.clear()
    _sessionmaker_cache.clear()
