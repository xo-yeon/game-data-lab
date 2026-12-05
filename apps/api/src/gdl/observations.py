"""Builder for GameOps AI observation bundle (/observations, portfolio-observations-1)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from gdl.db import ensure_utc, format_utc_z
from gdl.generator import SECONDS_PER_DAY
from gdl.models import Event, LiveOpsEvent, Patch, Player, World

SCHEMA_VERSION = "portfolio-observations-1"
OBSERVATION_EVENT_TYPES = ("session_started", "currency_changed")
MAX_OBSERVATION_DAYS = 31
MAX_OBSERVATION_EVENTS = 100_000


def _sanitize_event_payload(event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Return strictly the allowed payload fields per observation_input.schema.json."""
    if event_type == "session_started":
        return {"session_id": str(payload["session_id"])}
    if event_type == "currency_changed":
        return {
            "transaction_id": str(payload["transaction_id"]),
            "currency": str(payload["currency"]),
            "delta": payload["delta"],
            "balance_after": payload["balance_after"],
            "source": str(payload["source"]),
        }
    raise ValueError(f"Unsupported observation event_type: {event_type}")


def build_observations(
    session: Session,
    world_id: str,
    from_day: int | None,
    to_day: int | None,
) -> dict[str, Any]:
    """Assemble a schema-compliant observation bundle for [from_day, to_day]."""
    world = session.get(World, world_id)
    if world is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"World '{world_id}' not found",
        )

    if world.next_day_index == 0:
        if from_day is not None or to_day is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No days have been generated for this world yet",
            )
        players = list(
            session.scalars(
                select(Player)
                .where(Player.world_id == world_id)
                .order_by(Player.user_id.asc())
            )
        )
        return {
            "schema_version": SCHEMA_VERSION,
            "source": "synthetic",
            "epoch_start_utc": format_utc_z(world.epoch_start_utc),
            "until_tick": 0,
            "users": [
                {"user_id": p.user_id, "segment": p.segment} for p in players
            ],
            "events": [],
        }

    eff_from = 0 if from_day is None else from_day
    eff_to = (world.next_day_index - 1) if to_day is None else to_day

    if eff_from < 0 or eff_to < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="from_day and to_day must be non-negative integers",
        )
    if eff_from > eff_to:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="from_day must be less than or equal to to_day",
        )
    if eff_to >= world.next_day_index:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"to_day={eff_to} exceeds last generated day "
                f"({world.next_day_index - 1})"
            ),
        )

    day_span = eff_to - eff_from + 1
    if day_span > MAX_OBSERVATION_DAYS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Requested range of {day_span} days exceeds maximum of "
                f"{MAX_OBSERVATION_DAYS} days"
            ),
        )

    event_filter = (
        Event.world_id == world_id,
        Event.day_index >= eff_from,
        Event.day_index <= eff_to,
        Event.event_type.in_(OBSERVATION_EVENT_TYPES),
        Event.user_id.is_not(None),
    )

    event_count = (
        session.scalar(
            select(func.count()).select_from(Event).where(*event_filter)
        )
        or 0
    )
    if event_count > MAX_OBSERVATION_EVENTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Requested range contains {event_count} events, exceeding "
                f"maximum of {MAX_OBSERVATION_EVENTS}"
            ),
        )

    players = list(
        session.scalars(
            select(Player)
            .where(Player.world_id == world_id, Player.joined_day <= eff_to)
            .order_by(Player.user_id.asc())
        )
    )
    events = list(
        session.scalars(
            select(Event)
            .where(*event_filter)
            .order_by(Event.virtual_tick.asc(), Event.seq.asc())
        )
    )

    shifted_epoch = ensure_utc(world.epoch_start_utc) + timedelta(days=eff_from)
    tick_offset = eff_from * SECONDS_PER_DAY
    until_tick = day_span * SECONDS_PER_DAY

    # Build optional live-ops annotations (patches, events, maintenance) within window
    annotations: list[dict[str, Any]] = []
    patches = list(
        session.scalars(
            select(Patch)
            .where(
                Patch.world_id == world_id,
                Patch.release_day >= eff_from,
                Patch.release_day <= eff_to,
            )
            .order_by(Patch.virtual_tick.asc(), Patch.patch_id.asc())
        )
    )
    for pat in patches:
        shifted_tick = max(0, pat.virtual_tick - tick_offset)
        annotations.append(
            {
                "annotation_id": pat.patch_id,
                "type": "patch",
                "virtual_tick": shifted_tick,
                "label": pat.title[:160],
                "game_version": pat.game_version[:40],
            }
        )

    liveops = list(
        session.scalars(
            select(LiveOpsEvent)
            .where(
                LiveOpsEvent.world_id == world_id,
                LiveOpsEvent.start_day >= eff_from,
                LiveOpsEvent.start_day <= eff_to,
            )
            .order_by(LiveOpsEvent.start_tick.asc(), LiveOpsEvent.liveops_id.asc())
        )
    )
    for lop in liveops:
        if lop.event_kind in ("event", "maintenance"):
            shifted_tick = max(0, lop.start_tick - tick_offset)
            annotations.append(
                {
                    "annotation_id": lop.liveops_id,
                    "type": lop.event_kind,
                    "virtual_tick": shifted_tick,
                    "label": lop.title[:160],
                }
            )

    bundle: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "source": "synthetic",
        "epoch_start_utc": format_utc_z(shifted_epoch),
        "until_tick": until_tick,
        "users": [{"user_id": p.user_id, "segment": p.segment} for p in players],
        "events": [
            {
                "event_id": ev.event_id,
                "event_type": ev.event_type,
                "virtual_tick": ev.virtual_tick - tick_offset,
                "user_id": ev.user_id,
                "game_version": ev.game_version,
                "payload": _sanitize_event_payload(ev.event_type, ev.payload),
            }
            for ev in events
        ],
    }
    if annotations:
        bundle["annotations"] = annotations
    return bundle
