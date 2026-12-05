"""Bearer API key authentication for admin and read endpoints."""

from __future__ import annotations

import secrets

from fastapi import Header, HTTPException, status

from gdl.config import get_settings


def _extract_bearer(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
        )
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format",
        )
    return parts[1].strip()


def require_admin_key(authorization: str | None = Header(default=None)) -> None:
    """Require GDL_ADMIN_KEY. Rejects unset keys and read keys."""
    settings = get_settings()
    if not settings.admin_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin API key is not configured",
        )
    token = _extract_bearer(authorization)
    if settings.read_key and secrets.compare_digest(token.encode(), settings.read_key.encode()):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Read key is not permitted on admin endpoints",
        )
    if secrets.compare_digest(token.encode(), settings.admin_key.encode()):
        return
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid admin API key",
    )


def require_read_key(authorization: str | None = Header(default=None)) -> None:
    """Require GDL_READ_KEY. Rejects unset keys."""
    settings = get_settings()
    if not settings.read_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Read API key is not configured",
        )
    token = _extract_bearer(authorization)
    if secrets.compare_digest(token.encode(), settings.read_key.encode()):
        return
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid read API key",
    )
