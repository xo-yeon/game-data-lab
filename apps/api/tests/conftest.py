"""Pytest fixtures backed by local PostgreSQL test database with Alembic migrations."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from gdl.db import dispose_engines, get_engine, get_sessionmaker
from gdl.main import create_app

API_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TEST_DB_URL = os.getenv("TEST_DATABASE_URL", "").strip()

ADMIN_KEY = "test-admin-key-001"
READ_KEY = "test-read-key-001"


@pytest.fixture(scope="session", autouse=True)
def migrate_test_db() -> Generator[None, None, None]:
    """Run Alembic migrations against the local PostgreSQL test database once per session."""
    if not DEFAULT_TEST_DB_URL:
        pytest.exit("Configure TEST_DATABASE_URL before running the tests.", returncode=2)
    development_url = os.getenv("DATABASE_URL")
    if development_url:
        development_db = make_url(development_url)
        test_db = make_url(DEFAULT_TEST_DB_URL)
        if development_db.database == test_db.database:
            pytest.exit("Configure TEST_DATABASE_URL with a separate database name.", returncode=2)

    alembic_cfg = Config(str(API_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(API_ROOT / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", DEFAULT_TEST_DB_URL)

    command.upgrade(alembic_cfg, "head")
    yield
    dispose_engines()


@pytest.fixture(autouse=True)
def clean_tables(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    """Reset all M1 tables and reset env vars before each test."""
    monkeypatch.setenv("DATABASE_URL", DEFAULT_TEST_DB_URL)
    monkeypatch.setenv("GDL_ADMIN_KEY", ADMIN_KEY)
    monkeypatch.setenv("GDL_READ_KEY", READ_KEY)

    engine = get_engine(DEFAULT_TEST_DB_URL)
    with engine.begin() as conn:
        conn.execute(
            text("TRUNCATE TABLE worlds RESTART IDENTITY CASCADE")
        )
    yield


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    factory = get_sessionmaker(DEFAULT_TEST_DB_URL)
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture()
def admin_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {ADMIN_KEY}"}


@pytest.fixture()
def read_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {READ_KEY}"}
