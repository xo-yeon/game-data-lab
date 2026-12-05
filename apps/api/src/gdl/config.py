"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Load root .env if present (never overrides explicit environment variables)
_REPO_ROOT = Path(__file__).resolve().parents[4]
_ENV_FILE = _REPO_ROOT / ".env"
if _ENV_FILE.exists():
    load_dotenv(_ENV_FILE, override=False)


@dataclass(frozen=True)
class Settings:
    database_url: str
    admin_key: str
    read_key: str
    cors_origins: tuple[str, ...]


def get_settings() -> Settings:
    """Read settings dynamically so tests can monkeypatch environment variables."""
    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set DATABASE_URL in .env or environment."
        )
    admin_key = os.getenv("GDL_ADMIN_KEY", "").strip()
    read_key = os.getenv("GDL_READ_KEY", "").strip()
    raw_origins = os.getenv("GDL_CORS_ORIGINS", "http://localhost:3000")
    origins = tuple(o.strip() for o in raw_origins.split(",") if o.strip())
    return Settings(
        database_url=db_url,
        admin_key=admin_key,
        read_key=read_key,
        cors_origins=origins,
    )
