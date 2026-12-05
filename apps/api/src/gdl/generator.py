"""Deterministic M1 + M2 synthetic game data generator with transactional day creation."""

from __future__ import annotations

import hashlib
import random
import threading
import uuid
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from gdl.catalogs import (
    CHARACTERS_CATALOG,
    GACHA_TABLES_CATALOG,
    GUILD_NAMES,
    ITEMS_CATALOG,
    PRODUCTS_CATALOG,
    QUESTS_CATALOG,
    REPORT_TEMPLATES,
    REVIEW_NEGATIVE,
    REVIEW_POSITIVE,
    SHOP_ITEM_IDS,
    STAGES_CATALOG,
    TICKET_TEMPLATES,
)
from gdl.db import ensure_utc
from gdl.lore_engine import (
    generate_m3_lore_day,
    seed_m3_entities_and_base_canon,
    validate_lore_incident,
    validate_lore_incident_entities,
)
from gdl.qa_engine import generate_m4_qa_day, requested_build_is_rolled_back
from gdl.models import (
    Character,
    DailyMetric,
    Day,
    Event,
    GachaTable,
    Guild,
    Incident,
    Inventory,
    Item,
    LiveOpsEvent,
    Notice,
    Patch,
    Player,
    Product,
    Purchase,
    Quest,
    Report,
    Review,
    StageAttempt,
    Ticket,
    Wallet,
    World,
)
from gdl.schemas import (
    InvalidIncidentError, QA_INCIDENT_TYPES, WorldConfig, WorldConfigPatch, WorldCreate,
    validate_incident_params,
)

GENERATOR_VERSION = "m4-1.2"
# Preserve existing random streams while correcting which records are emitted.
_RNG_VERSION = "m4-1.0"
SECONDS_PER_DAY = 86_400

_SEGMENTS = ("casual", "midcore", "hardcore", "newbie")
_SEGMENT_WEIGHTS = (0.45, 0.35, 0.12, 0.08)
_SEGMENT_LOGIN_MULT = {
    "casual": 0.75,
    "midcore": 1.0,
    "hardcore": 1.25,
    "newbie": 0.9,
}
_SEGMENT_IAP_MULT = {
    "casual": 0.4,
    "midcore": 1.0,
    "hardcore": 2.2,
    "newbie": 0.5,
}
_COUNTRIES = ("KR", "US", "JP", "DE", "GB", "BR")
_PLATFORMS = ("ios", "android", "pc")

_sqlite_locks_guard = threading.Lock()
_sqlite_world_locks: dict[str, threading.Lock] = {}


class WorldNotFoundError(Exception):
    pass


class WorldAlreadyExistsError(Exception):
    pass


class InvalidConfigUpdateError(Exception):
    pass


class IncidentNotFoundError(Exception):
    pass


class DayConflictError(Exception):
    def __init__(self, expected: int, actual: int) -> None:
        super().__init__(
            f"expected_day_index={expected} is ahead of next_day_index={actual}"
        )
        self.expected = expected
        self.actual = actual


def _get_sqlite_world_lock(world_id: str) -> threading.Lock:
    with _sqlite_locks_guard:
        lock = _sqlite_world_locks.get(world_id)
        if lock is None:
            lock = threading.Lock()
            _sqlite_world_locks[world_id] = lock
        return lock


def _seeded_rng(seed: int, salt: str) -> random.Random:
    """Derive a deterministic RNG strictly from seed, generator version, and salt (never world_id)."""
    digest = hashlib.sha256(f"{seed}:{_RNG_VERSION}:{salt}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _build_players(
    world_id: str,
    seed: int,
    start_index: int,
    end_index: int,
    joined_day: int,
) -> tuple[list[Player], list[Wallet]]:
    salt = (
        "players_init"
        if joined_day == 0 and start_index == 1
        else f"players_day_{joined_day}_{start_index}"
    )
    rng = _seeded_rng(seed, salt)
    players: list[Player] = []
    wallets: list[Wallet] = []
    for idx in range(start_index, end_index + 1):
        user_id = f"U{idx:04d}"
        segment = rng.choices(_SEGMENTS, weights=_SEGMENT_WEIGHTS, k=1)[0]
        country = rng.choice(_COUNTRIES)
        platform = rng.choice(_PLATFORMS)
        players.append(
            Player(
                world_id=world_id,
                user_id=user_id,
                segment=segment,
                country=country,
                platform=platform,
                joined_day=joined_day,
                level=1,
                xp=0,
                tutorial_completed=False,
                guild_id=None,
            )
        )
        wallets.append(Wallet(world_id=world_id, user_id=user_id, currency="gold", balance=0))
        wallets.append(Wallet(world_id=world_id, user_id=user_id, currency="gem", balance=0))
    return players, wallets


def _seed_m2_catalogs(session: Session, world_id: str) -> None:
    if session.get(Item, (world_id, ITEMS_CATALOG[0]["item_id"])) is not None:
        return

    session.add_all(Item(world_id=world_id, **row) for row in ITEMS_CATALOG)
    session.add_all(Character(world_id=world_id, **row) for row in CHARACTERS_CATALOG)
    session.add_all(GachaTable(world_id=world_id, **row) for row in GACHA_TABLES_CATALOG)
    session.flush()
    session.add_all(Quest(world_id=world_id, **row) for row in QUESTS_CATALOG)
    session.add_all(Product(world_id=world_id, **row) for row in PRODUCTS_CATALOG)
    session.flush()


def _seed_liveops_schedule(session: Session, world_id: str, day_index: int) -> None:
    if session.get(LiveOpsEvent, (world_id, "LOP-001")) is not None:
        return

    liveops_rows = [
        LiveOpsEvent(
            world_id=world_id,
            liveops_id="LOP-001",
            event_kind="event",
            title="Solstice Awakening Bonus",
            start_day=day_index,
            end_day=day_index + 6,
            start_tick=day_index * SECONDS_PER_DAY,
            reward_multiplier=1.2,
        ),
        LiveOpsEvent(
            world_id=world_id,
            liveops_id="LOP-002",
            event_kind="maintenance",
            title="Scheduled Realm Maintenance",
            start_day=day_index + 3,
            end_day=day_index + 3,
            start_tick=(day_index + 3) * SECONDS_PER_DAY + 7200,
            reward_multiplier=1.0,
        ),
    ]
    session.add_all(liveops_rows)
    session.flush()



def _seed_guilds(
    session: Session, world_id: str, seed: int, players: list[Player], day_index: int
) -> None:
    if session.get(Guild, (world_id, "GLD-001")) is not None:
        return

    # Seed guilds deterministically and assign members
    guild_rng = _seeded_rng(seed, "m2_guilds_init")
    guild_count = min(len(GUILD_NAMES), max(2, len(players) // 12))
    guild_objs: list[Guild] = []
    member_counts: dict[str, int] = {}
    for g_idx in range(guild_count):
        guild_id = f"GLD-{g_idx + 1:03d}"
        leader = players[g_idx]
        leader.guild_id = guild_id
        member_counts[guild_id] = 1
        guild_objs.append(
            Guild(
                world_id=world_id,
                guild_id=guild_id,
                name=GUILD_NAMES[g_idx],
                leader_user_id=leader.user_id,
                created_day=day_index,
                member_count=1,
            )
        )
    guild_ids = [g.guild_id for g in guild_objs]
    for player in players[guild_count:]:
        if guild_rng.random() < 0.65:
            gid = guild_rng.choice(guild_ids)
            player.guild_id = gid
            member_counts[gid] += 1
    for g in guild_objs:
        g.member_count = member_counts[g.guild_id]
    session.add_all(guild_objs)
    session.flush()


def create_world(session: Session, payload: WorldCreate) -> World:
    """Create a world, initial players, wallets, and M2 master catalogs in one transaction."""
    world_id = payload.world_id or f"w_{uuid.uuid4().hex[:8]}"
    existing = session.get(World, world_id)
    if existing is not None:
        raise WorldAlreadyExistsError(f"World '{world_id}' already exists")

    config_dict = payload.config.model_dump()
    world = World(
        world_id=world_id,
        name=payload.name,
        seed=payload.seed,
        config=config_dict,
        epoch_start_utc=ensure_utc(payload.epoch_start_utc),
        next_day_index=0,
        created_at=datetime.now(timezone.utc),
    )
    players, wallets = _build_players(
        world_id=world_id,
        seed=payload.seed,
        start_index=1,
        end_index=payload.config.user_count,
        joined_day=0,
    )
    session.add(world)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        if session.get(World, world_id) is not None:
            raise WorldAlreadyExistsError(f"World '{world_id}' already exists") from None
        raise
    session.add_all(players)
    session.flush()
    session.add_all(wallets)
    _seed_m2_catalogs(session, world_id)
    if payload.config.domains.m3_lore:
        seed_m3_entities_and_base_canon(session, world_id, payload.config.game_version, 0)
    session.commit()
    session.refresh(world)
    return world


def _world_lock(session: Session, world_id: str) -> AbstractContextManager[object]:
    if session.get_bind().dialect.name == "sqlite":
        return _get_sqlite_world_lock(world_id)
    return nullcontext()


def _lock_world_row(session: Session, world_id: str) -> World:
    stmt = select(World).where(World.world_id == world_id).with_for_update()
    world = session.scalar(stmt.execution_options(populate_existing=True))
    if world is None:
        raise WorldNotFoundError(f"World '{world_id}' not found")
    return world


def update_world_config(
    session: Session, world_id: str, patch: WorldConfigPatch
) -> World:
    """Merge the supplied settings under the same lock used for day generation."""
    with _world_lock(session, world_id):
        world = _lock_world_row(session, world_id)
        current = WorldConfig.model_validate(world.config)
        updates = patch.model_dump(exclude_none=True, exclude_unset=True)

        if patch.user_count is not None:
            existing_count = session.scalar(
                select(func.count()).select_from(Player).where(Player.world_id == world_id)
            ) or 0
            if patch.user_count < existing_count:
                raise InvalidConfigUpdateError(
                    f"user_count ({patch.user_count}) cannot be smaller than existing player count ({existing_count})"
                )

        merged = current.model_dump()
        domain_updates = updates.pop("domains", {})
        merged["domains"].update(domain_updates)
        merged.update(updates)
        world.config = WorldConfig.model_validate(merged).model_dump()
        session.commit()
        return world


def create_incident(
    session: Session,
    world_id: str,
    incident_type: str,
    start_day: int,
    end_day: int,
    params: dict[str, Any],
) -> Incident:
    """Register an admin-only incident for future days."""
    with _world_lock(session, world_id):
        world = _lock_world_row(session, world_id)
        if start_day < world.next_day_index:
            raise InvalidIncidentError(f"start_day must be at least {world.next_day_index}")
        validate_incident_params(incident_type, params)
        validate_lore_incident(session, world_id, incident_type, params, start_day, world.next_day_index)

        ids = session.scalars(
            select(Incident.incident_id).where(Incident.world_id == world_id)
        )
        number = max((int(identifier.removeprefix("INC-")) for identifier in ids), default=0)
        incident = Incident(
            world_id=world_id,
            incident_id=f"INC-{number + 1:04d}",
            type=incident_type,
            start_day=start_day,
            end_day=end_day,
            params=params,
            created_at=datetime.now(timezone.utc),
        )
        session.add(incident)
        session.commit()
        return incident


def cancel_incident(session: Session, world_id: str, incident_id: str) -> None:
    """Stop future injection while retaining the portion applied to generated days."""
    with _world_lock(session, world_id):
        world = _lock_world_row(session, world_id)
        incident = session.get(Incident, (world_id, incident_id))
        if incident is None:
            raise IncidentNotFoundError(f"Incident '{incident_id}' not found")
        if incident.start_day >= world.next_day_index:
            incident.cancelled = True
        elif incident.end_day >= world.next_day_index:
            incident.end_day = world.next_day_index - 1
        session.commit()


@dataclass(frozen=True)
class _ScheduledAction:
    virtual_tick: int
    user_id: str
    kind_order: int
    tie_idx: int
    action_type: str
    payload: dict[str, Any]


def _pick_gacha_entry(
    rng: random.Random,
    rate_table: list[dict[str, Any]],
    mismatch_incidents: list[Incident],
) -> dict[str, Any]:
    """Sample from rate_table; if gacha_rate_mismatch is active, secretly skew legendary odds."""
    weights = [float(entry["probability"]) for entry in rate_table]
    if mismatch_incidents:
        mult = 1.0
        for inc in mismatch_incidents:
            mult *= float(inc.params.get("legendary_multiplier", 0.1))
        skewed: list[float] = []
        removed_mass = 0.0
        non_leg_indices: list[int] = []
        for idx, entry in enumerate(rate_table):
            w = weights[idx]
            if entry.get("rarity") == "legendary":
                new_w = max(0.0, w * mult)
                removed_mass += w - new_w
                skewed.append(new_w)
            else:
                skewed.append(w)
                if entry.get("rarity") in ("rare", "common"):
                    non_leg_indices.append(idx)
        if removed_mass > 0 and non_leg_indices:
            share = removed_mass / len(non_leg_indices)
            for idx in non_leg_indices:
                skewed[idx] += share
        weights = skewed
    return rng.choices(rate_table, weights=weights, k=1)[0]


def _ensure_patch_for_version(
    session: Session,
    world_id: str,
    game_version: str,
    day_index: int,
) -> Patch | None:
    """If game_version has no Patch row yet, record a new Patch and matching Notice."""
    latest = session.scalar(
        select(Patch)
        .where(Patch.world_id == world_id)
        .order_by(Patch.release_day.desc(), Patch.patch_id.desc())
        .limit(1)
    )
    if latest is not None and latest.game_version == game_version:
        return latest

    patch_count = (
        session.scalar(
            select(func.count()).select_from(Patch).where(Patch.world_id == world_id)
        )
        or 0
    )
    notice_count = (
        session.scalar(
            select(func.count()).select_from(Notice).where(Notice.world_id == world_id)
        )
        or 0
    )
    patch_id = f"PAT-{patch_count + 1:03d}"
    notice_id = f"NTC-{notice_count + 1:03d}"
    patch = Patch(
        world_id=world_id,
        patch_id=patch_id,
        game_version=game_version,
        release_day=day_index,
        virtual_tick=day_index * SECONDS_PER_DAY,
        title=f"Update {game_version}",
        notes=f"Scheduled balance and stability update deployed on Day {day_index}.",
    )
    session.add(patch)
    session.flush()
    session.add(
        Notice(
            world_id=world_id,
            notice_id=notice_id,
            day_index=day_index,
            category="patch",
            title=f"Patch Notes {game_version}",
            body=f"Version {game_version} is now live with balance adjustments and fixes.",
            related_patch_id=patch_id,
        )
    )
    session.flush()
    return patch


def _generate_day_locked(
    session: Session, world_id: str, expected_day_index: int
) -> tuple[Day, DailyMetric, bool]:
    world = _lock_world_row(session, world_id)

    if expected_day_index < world.next_day_index:
        existing_day = session.get(Day, (world_id, expected_day_index))
        existing_metric = session.get(DailyMetric, (world_id, expected_day_index))
        if existing_day is None or existing_metric is None:
            raise RuntimeError(
                f"Inconsistent state: day {expected_day_index} missing for world {world_id}"
            )
        return existing_day, existing_metric, True

    if expected_day_index > world.next_day_index:
        raise DayConflictError(expected=expected_day_index, actual=world.next_day_index)

    day_index = expected_day_index
    config = WorldConfig.model_validate(world.config)

    _seed_m2_catalogs(session, world_id)
    if config.domains.m2_liveops:
        _seed_liveops_schedule(session, world_id, day_index)
        _ensure_patch_for_version(session, world_id, config.game_version, day_index)

    # Load players sorted deterministically by user_id
    players = list(
        session.scalars(
            select(Player)
            .where(Player.world_id == world_id)
            .order_by(Player.user_id.asc())
        )
    )
    if config.user_count > len(players):
        new_players, new_wallets = _build_players(
            world_id=world_id,
            seed=world.seed,
            start_index=len(players) + 1,
            end_index=config.user_count,
            joined_day=day_index,
        )
        session.add_all(new_players)
        session.flush()
        session.add_all(new_wallets)
        session.flush()
        players.extend(new_players)

    if config.domains.m2_community and config.domains.m1_core:
        _seed_guilds(session, world_id, world.seed, players, day_index)

    players_by_id: dict[str, Player] = {p.user_id: p for p in players}
    wallet_rows = list(
        session.scalars(select(Wallet).where(Wallet.world_id == world_id))
    )
    wallets_by_key: dict[tuple[str, str], Wallet] = {
        (w.user_id, w.currency): w for w in wallet_rows
    }
    inv_rows = list(
        session.scalars(select(Inventory).where(Inventory.world_id == world_id))
    )
    inventories_by_key: dict[tuple[str, str, str], Inventory] = {
        (i.user_id, i.asset_type, i.asset_id): i for i in inv_rows
    }

    quests_catalog = list(
        session.scalars(
            select(Quest)
            .where(Quest.world_id == world_id)
            .order_by(Quest.quest_id.asc())
        )
    )
    gacha_tables = list(
        session.scalars(
            select(GachaTable)
            .where(
                GachaTable.world_id == world_id,
                GachaTable.active_from_day <= day_index,
                (GachaTable.active_to_day.is_(None) | (GachaTable.active_to_day >= day_index)),
            )
            .order_by(GachaTable.gacha_id.asc())
        )
    )
    products_catalog = list(
        session.scalars(
            select(Product)
            .where(Product.world_id == world_id, Product.is_active.is_(True))
            .order_by(Product.product_id.asc())
        )
    )
    liveops_active = list(
        session.scalars(
            select(LiveOpsEvent)
            .where(
                LiveOpsEvent.world_id == world_id,
                LiveOpsEvent.start_day <= day_index,
                LiveOpsEvent.end_day >= day_index,
            )
            .order_by(LiveOpsEvent.liveops_id.asc())
        )
    )
    reward_mult = 1.0
    if config.domains.m2_liveops:
        for lop in liveops_active:
            if lop.event_kind == "event":
                reward_mult *= lop.reward_multiplier

    active_incidents = list(
        session.scalars(
            select(Incident)
            .where(
                Incident.world_id == world_id,
                Incident.start_day <= day_index,
                Incident.end_day >= day_index,
                Incident.cancelled.is_(False),
            )
            .order_by(Incident.incident_id.asc())
        )
    )
    if not config.domains.m4_qa:
        active_incidents = [inc for inc in active_incidents if inc.type not in QA_INCIDENT_TYPES]
    elif any(inc.type == "regression_after_patch" for inc in active_incidents):
        if requested_build_is_rolled_back(session, world_id, config.game_version):
            active_incidents = [inc for inc in active_incidents if inc.type != "regression_after_patch"]
    for incident in active_incidents:
        try:
            validate_incident_params(incident.type, incident.params)
            validate_lore_incident_entities(incident.type, incident.params)
        except InvalidIncidentError as exc:
            raise InvalidIncidentError(
                f"Cancel incident {incident.incident_id} before generating this day: {exc}"
            ) from exc

    drop_incidents = [inc for inc in active_incidents if inc.type == "activity_drop"]
    dup_incidents = [inc for inc in active_incidents if inc.type == "reward_duplicate"]
    farm_incidents = [inc for inc in active_incidents if inc.type == "farming"]
    refund_incidents = [inc for inc in active_incidents if inc.type == "refund_spike"]
    gacha_mismatch_incidents = [
        inc for inc in active_incidents if inc.type == "gacha_rate_mismatch"
    ]
    qa_outage_incidents = [
        inc
        for inc in active_incidents
        if inc.type in ("api_5xx", "timeout", "regression_after_patch")
    ]
    qa_regression_incidents = [
        inc for inc in active_incidents if inc.type == "regression_after_patch"
    ]

    rng = _seeded_rng(world.seed, f"day_{day_index}")
    m2_rng = _seeded_rng(world.seed, f"m2_day_{day_index}")
    day_start_tick = day_index * SECONDS_PER_DAY
    day_end_limit = day_start_tick + SECONDS_PER_DAY - 1

    # Farming cohort
    farming_users: dict[str, int] = {}
    for inc in farm_incidents:
        ratio = float(inc.params.get("user_ratio", 0.1))
        extra_rewards = int(inc.params.get("extra_rewards", 8))
        cohort_size = max(1, round(len(players) * ratio)) if ratio > 0 else 0
        cohort_rng = _seeded_rng(world.seed, f"farming_{inc.start_day}_{inc.incident_id}")
        selected = cohort_rng.sample([p.user_id for p in players], k=cohort_size)
        for uid in selected:
            farming_users[uid] = max(farming_users.get(uid, 0), max(1, extra_rewards))

    scheduled: list[_ScheduledAction] = []
    session_counter = 0
    tie_counter = 0
    active_user_ids_today: list[str] = []

    tutorial_quests = [q for q in quests_catalog if q.quest_type == "tutorial"]
    repeatable_quests = [q for q in quests_catalog if q.quest_type != "tutorial"]

    for player in players:
        if not config.domains.m1_core:
            continue

        mult = _SEGMENT_LOGIN_MULT.get(player.segment, 1.0)
        login_prob = min(1.0, max(0.0, config.daily_login_rate * mult))

        for inc in drop_incidents:
            target_seg = inc.params.get("segment")
            target_plat = inc.params.get("platform")
            if target_seg and player.segment != target_seg:
                continue
            if target_plat and player.platform != target_plat:
                continue
            factor = float(inc.params.get("factor", 0.35))
            login_prob = min(1.0, max(0.0, login_prob * factor))

        # Cross-domain cascade: service outage / post-patch regression reduces player logins
        if qa_regression_incidents:
            login_prob *= 0.68
        elif qa_outage_incidents:
            login_prob *= 0.84

        is_farmer = player.user_id in farming_users
        logged_in = True if is_farmer else (rng.random() < login_prob)
        if not logged_in:
            continue

        active_user_ids_today.append(player.user_id)
        num_sessions = 1
        if player.segment == "hardcore" and rng.random() < 0.30:
            num_sessions = 2

        for sess_idx in range(num_sessions):
            session_counter += 1
            session_id = f"SES-{day_index:04d}-{session_counter:05d}"

            start_offset = rng.randint(60, SECONDS_PER_DAY - 4200)
            duration = rng.randint(300, 3600)
            start_tick = day_start_tick + start_offset
            end_tick = min(day_end_limit, start_tick + duration)
            actual_duration = max(120, end_tick - start_tick)
            end_tick = start_tick + actual_duration

            tie_counter += 1
            scheduled.append(
                _ScheduledAction(
                    virtual_tick=start_tick,
                    user_id=player.user_id,
                    kind_order=0,
                    tie_idx=tie_counter,
                    action_type="session_started",
                    payload={"session_id": session_id},
                )
            )

            # M1 base quest reward + reward_duplicate
            if config.quest_reward_gold > 0:
                reward_offset = rng.randint(30, max(30, actual_duration // 4))
                reward_tick = min(end_tick - 20, start_tick + reward_offset)
                tie_counter += 1
                scheduled.append(
                    _ScheduledAction(
                        virtual_tick=reward_tick,
                        user_id=player.user_id,
                        kind_order=1,
                        tie_idx=tie_counter,
                        action_type="currency_delta",
                        payload={
                            "currency": "gold",
                            "delta": config.quest_reward_gold,
                            "source": "quest_reward",
                        },
                    )
                )

                for inc in dup_incidents:
                    dup_rate = float(inc.params.get("rate", 0.45))
                    dup_count = max(1, int(inc.params.get("extra_grants", 1)))
                    if rng.random() < dup_rate:
                        for d_idx in range(dup_count):
                            dup_tick = min(end_tick - 15, reward_tick + 2 + d_idx * 2)
                            tie_counter += 1
                            scheduled.append(
                                _ScheduledAction(
                                    virtual_tick=dup_tick,
                                    user_id=player.user_id,
                                    kind_order=1,
                                    tie_idx=tie_counter,
                                    action_type="currency_delta",
                                    payload={
                                        "currency": "gold",
                                        "delta": config.quest_reward_gold,
                                        "source": "quest_reward",
                                    },
                                )
                            )

            # M1 farming incident (works even if quest_reward_gold == 0)
            if is_farmer:
                extra_n = farming_users[player.user_id]
                farm_amount = config.quest_reward_gold if config.quest_reward_gold > 0 else 50
                step = max(5, (actual_duration - 60) // max(1, extra_n + 1))
                for f_idx in range(extra_n):
                    farm_tick = min(end_tick - 10, start_tick + 40 + (f_idx + 1) * step)
                    tie_counter += 1
                    scheduled.append(
                        _ScheduledAction(
                            virtual_tick=farm_tick,
                            user_id=player.user_id,
                            kind_order=1,
                            tie_idx=tie_counter,
                            action_type="currency_delta",
                            payload={
                                "currency": "gold",
                                "delta": farm_amount,
                                "source": "stage_farm",
                            },
                        )
                    )

            # M2 Progression: stage attempts + quests + tutorial + level ups
            if config.domains.m2_progression and quests_catalog:
                stage_tick = min(end_tick - 30, start_tick + max(25, actual_duration // 5))
                stage_id, chapter = m2_rng.choice(STAGES_CATALOG)
                cleared = m2_rng.random() < 0.82
                stage_dur = m2_rng.randint(35, 220)

                # Tutorial quest for new players on first session, else daily/main quest
                chosen_quest: Quest | None = None
                if not player.tutorial_completed and sess_idx == 0 and tutorial_quests:
                    chosen_quest = tutorial_quests[-1]
                elif repeatable_quests and m2_rng.random() < 0.65:
                    chosen_quest = m2_rng.choice(repeatable_quests)
                if chosen_quest is not None and chosen_quest.stage_id is not None:
                    stage_id = chosen_quest.stage_id
                    chapter = dict(STAGES_CATALOG)[stage_id]
                tie_counter += 1
                scheduled.append(
                    _ScheduledAction(
                        virtual_tick=stage_tick,
                        user_id=player.user_id,
                        kind_order=2,
                        tie_idx=tie_counter,
                        action_type="stage_attempt",
                        payload={
                            "stage_id": stage_id,
                            "chapter": chapter,
                            "cleared": cleared,
                            "duration_seconds": stage_dur,
                        },
                    )
                )

                if chosen_quest is not None and cleared:
                    q_tick = min(end_tick - 20, stage_tick + 15)
                    tie_counter += 1
                    scheduled.append(
                        _ScheduledAction(
                            virtual_tick=q_tick,
                            user_id=player.user_id,
                            kind_order=2,
                            tie_idx=tie_counter,
                            action_type="quest_completed",
                            payload={
                                "quest_id": chosen_quest.quest_id,
                                "quest_type": chosen_quest.quest_type,
                                "reward_gold": int(round(chosen_quest.reward_gold * reward_mult)),
                                "reward_gem": int(round(chosen_quest.reward_gem * reward_mult)),
                                "reward_xp": chosen_quest.reward_xp,
                                "reward_item_id": chosen_quest.reward_item_id,
                            },
                        )
                    )

            # M2 Monetization: virtual IAP purchase (+ potential refund / refund_spike)
            if config.domains.m2_monetization and products_catalog and sess_idx == 0:
                iap_prob = min(
                    1.0,
                    config.iap_purchase_probability
                    * _SEGMENT_IAP_MULT.get(player.segment, 1.0),
                )
                if m2_rng.random() < iap_prob:
                    prod = m2_rng.choice(products_catalog)
                    pur_tick = min(end_tick - 40, start_tick + max(45, actual_duration // 3))
                    eff_refund_rate = config.base_refund_rate
                    for inc in refund_incidents:
                        eff_refund_rate = max(
                            eff_refund_rate,
                            float(inc.params.get("refund_rate", 0.48)),
                        )
                    will_refund = m2_rng.random() < eff_refund_rate
                    tie_counter += 1
                    scheduled.append(
                        _ScheduledAction(
                            virtual_tick=pur_tick,
                            user_id=player.user_id,
                            kind_order=2,
                            tie_idx=tie_counter,
                            action_type="iap_purchase",
                            payload={
                                "product_id": prod.product_id,
                                "price_usd_cents": prod.price_usd_cents,
                                "gem_amount": prod.gem_amount,
                                "bonus_item_id": prod.bonus_item_id,
                                "will_refund": will_refund,
                                "refund_tick": min(end_tick - 5, pur_tick + 30),
                            },
                        )
                    )

            # M2 Gacha pulls (uses gems from wallet; executed chronologically)
            if config.domains.m2_items_gacha and gacha_tables:
                if m2_rng.random() < config.gacha_pull_probability:
                    banner = gacha_tables[0] if m2_rng.random() < 0.7 else gacha_tables[-1]
                    pulls_wanted = 3 if player.segment == "hardcore" else 1
                    g_base_tick = min(end_tick - 25, start_tick + max(60, actual_duration // 2))
                    for p_i in range(pulls_wanted):
                        tie_counter += 1
                        scheduled.append(
                            _ScheduledAction(
                                virtual_tick=min(end_tick - 10, g_base_tick + p_i * 3),
                                user_id=player.user_id,
                                kind_order=3,
                                tie_idx=tie_counter,
                                action_type="gacha_pull",
                                payload={
                                    "gacha_id": banner.gacha_id,
                                    "pull_index": p_i + 1,
                                    "cost_currency": banner.cost_currency,
                                    "cost_amount": banner.cost_amount,
                                },
                            )
                        )

            # M1 Shop purchase intent (also grants item when M2 items enabled)
            if rng.random() < config.purchase_probability:
                shop_offset = rng.randint(
                    max(40, actual_duration // 2),
                    max(40, actual_duration - 15),
                )
                shop_tick = min(end_tick - 1, start_tick + shop_offset)
                tie_counter += 1
                scheduled.append(
                    _ScheduledAction(
                        virtual_tick=shop_tick,
                        user_id=player.user_id,
                        kind_order=4,
                        tie_idx=tie_counter,
                        action_type="shop_purchase",
                        payload={
                            "currency": "gold",
                            "delta": -config.shop_price_gold,
                            "source": "shop_purchase",
                            "item_id": m2_rng.choice(SHOP_ITEM_IDS)
                            if config.domains.m2_items_gacha
                            else None,
                        },
                    )
                )

            tie_counter += 1
            scheduled.append(
                _ScheduledAction(
                    virtual_tick=end_tick,
                    user_id=player.user_id,
                    kind_order=5,
                    tie_idx=tie_counter,
                    action_type="session_ended",
                    payload={
                        "session_id": session_id,
                        "duration_seconds": actual_duration,
                    },
                )
            )

    # Sort strictly chronologically so wallet & inventory ledgers stay invariant
    scheduled.sort(
        key=lambda a: (a.virtual_tick, a.user_id, a.kind_order, a.tie_idx)
    )

    gacha_by_id: dict[str, GachaTable] = {g.gacha_id: g for g in gacha_tables}

    events_to_insert: list[Event] = []
    stage_attempts_to_insert: list[StageAttempt] = []
    purchases_to_insert: list[Purchase] = []
    new_inventories: list[Inventory] = []

    dau_users: set[str] = set()
    sessions_count = 0
    currency_supply = 0
    currency_sink = 0
    event_counter = 0
    tx_counter = 0
    attempt_counter = 0
    purchase_counter = 0

    def emit_event(
        virtual_tick: int,
        user_id: str | None,
        event_type: str,
        payload_dict: dict[str, Any],
        game_version: str | None = None,
    ) -> None:
        nonlocal event_counter
        event_counter += 1
        events_to_insert.append(
            Event(
                event_id=f"{world_id}-{day_index}-{event_counter}",
                world_id=world_id,
                day_index=day_index,
                virtual_tick=virtual_tick,
                user_id=user_id,
                event_type=event_type,
                game_version=config.game_version if game_version is None else game_version,
                payload=payload_dict,
            )
        )

    def apply_currency(
        virtual_tick: int,
        user_id: str,
        currency: str,
        delta: int,
        source: str,
    ) -> bool:
        nonlocal tx_counter, currency_supply, currency_sink
        if delta == 0:
            return True
        wallet = wallets_by_key[(user_id, currency)]
        new_balance = wallet.balance + delta
        if new_balance < 0:
            return False
        wallet.balance = new_balance
        tx_counter += 1
        if delta > 0:
            currency_supply += delta
        else:
            currency_sink += -delta
        emit_event(
            virtual_tick,
            user_id,
            "currency_changed",
            {
                "transaction_id": f"TX-{day_index:04d}-{tx_counter:06d}",
                "currency": currency,
                "delta": delta,
                "balance_after": new_balance,
                "source": source,
            },
        )
        return True

    def apply_inventory(
        virtual_tick: int,
        user_id: str,
        asset_type: str,
        asset_id: str,
        delta: int,
        source: str,
    ) -> None:
        key = (user_id, asset_type, asset_id)
        inv = inventories_by_key.get(key)
        if inv is None:
            inv = Inventory(
                world_id=world_id,
                user_id=user_id,
                asset_type=asset_type,
                asset_id=asset_id,
                quantity=0,
                updated_day=day_index,
            )
            inventories_by_key[key] = inv
            new_inventories.append(inv)
        new_qty = max(0, inv.quantity + delta)
        inv.quantity = new_qty
        inv.updated_day = day_index
        emit_event(
            virtual_tick,
            user_id,
            "item_changed",
            {
                "asset_type": asset_type,
                "asset_id": asset_id,
                "delta": delta,
                "quantity_after": new_qty,
                "source": source,
            },
        )

    # Deferred refund queue handled inline after purchases
    pending_refunds: list[tuple[int, Purchase]] = []

    def flush_due_refunds(up_to_tick: int) -> None:
        nonlocal pending_refunds
        still_pending: list[tuple[int, Purchase]] = []
        for r_tick, pur in sorted(pending_refunds, key=lambda x: x[0]):
            if r_tick <= up_to_tick:
                gem_wallet = wallets_by_key[(pur.user_id, "gem")]
                reclaim = min(pur.gem_granted, gem_wallet.balance)
                pur.status = "refunded"
                pur.refunded_day = day_index
                emit_event(
                    r_tick,
                    pur.user_id,
                    "purchase_refunded",
                    {
                        "purchase_id": pur.purchase_id,
                        "product_id": pur.product_id,
                        "price_usd_cents": pur.price_usd_cents,
                        "gem_reclaimed": reclaim,
                    },
                )
                if reclaim > 0:
                    apply_currency(
                        r_tick, pur.user_id, "gem", -reclaim, "purchase_refund"
                    )
            else:
                still_pending.append((r_tick, pur))
        pending_refunds = still_pending

    for action in scheduled:
        flush_due_refunds(action.virtual_tick)

        if action.action_type == "session_started":
            dau_users.add(action.user_id)
            sessions_count += 1
            emit_event(
                action.virtual_tick,
                action.user_id,
                "session_started",
                {"session_id": action.payload["session_id"]},
            )
        elif action.action_type == "session_ended":
            emit_event(
                action.virtual_tick,
                action.user_id,
                "session_ended",
                {
                    "session_id": action.payload["session_id"],
                    "duration_seconds": action.payload["duration_seconds"],
                },
            )
        elif action.action_type == "currency_delta":
            apply_currency(
                action.virtual_tick,
                action.user_id,
                str(action.payload["currency"]),
                int(action.payload["delta"]),
                str(action.payload["source"]),
            )
        elif action.action_type == "shop_purchase":
            ok = apply_currency(
                action.virtual_tick,
                action.user_id,
                str(action.payload["currency"]),
                int(action.payload["delta"]),
                str(action.payload["source"]),
            )
            if ok and action.payload.get("item_id"):
                apply_inventory(
                    action.virtual_tick,
                    action.user_id,
                    "item",
                    str(action.payload["item_id"]),
                    1,
                    "shop_purchase",
                )
        elif action.action_type == "stage_attempt":
            attempt_counter += 1
            attempt_id = f"STA-{day_index:04d}-{attempt_counter:05d}"
            stage_attempts_to_insert.append(
                StageAttempt(
                    world_id=world_id,
                    attempt_id=attempt_id,
                    day_index=day_index,
                    virtual_tick=action.virtual_tick,
                    user_id=action.user_id,
                    stage_id=str(action.payload["stage_id"]),
                    chapter=int(action.payload["chapter"]),
                    cleared=bool(action.payload["cleared"]),
                    duration_seconds=int(action.payload["duration_seconds"]),
                    game_version=config.game_version,
                )
            )
            emit_event(
                action.virtual_tick,
                action.user_id,
                "stage_attempted",
                {"attempt_id": attempt_id, **action.payload},
            )
            if action.payload["cleared"]:
                emit_event(
                    action.virtual_tick,
                    action.user_id,
                    "stage_cleared",
                    {
                        "attempt_id": attempt_id,
                        "stage_id": action.payload["stage_id"],
                        "chapter": action.payload["chapter"],
                        "duration_seconds": action.payload["duration_seconds"],
                    },
                )
        elif action.action_type == "quest_completed":
            player = players_by_id[action.user_id]
            if action.payload["quest_type"] == "tutorial":
                player.tutorial_completed = True
            r_gold = int(action.payload["reward_gold"])
            r_gem = int(action.payload["reward_gem"])
            r_xp = int(action.payload["reward_xp"])
            emit_event(
                action.virtual_tick,
                action.user_id,
                "quest_completed",
                {
                    "quest_id": action.payload["quest_id"],
                    "quest_type": action.payload["quest_type"],
                    "reward_gold": r_gold,
                    "reward_gem": r_gem,
                    "reward_xp": r_xp,
                },
            )
            if r_gold > 0:
                apply_currency(
                    action.virtual_tick, action.user_id, "gold", r_gold, "m2_quest_reward"
                )
            if r_gem > 0:
                apply_currency(
                    action.virtual_tick, action.user_id, "gem", r_gem, "m2_quest_reward"
                )
            if action.payload.get("reward_item_id") and config.domains.m2_items_gacha:
                apply_inventory(
                    action.virtual_tick,
                    action.user_id,
                    "item",
                    str(action.payload["reward_item_id"]),
                    1,
                    "quest_reward",
                )
            if r_xp > 0:
                old_level = player.level
                player.xp += r_xp
                while player.xp >= player.level * 200:
                    player.level += 1
                if player.level > old_level:
                    emit_event(
                        action.virtual_tick,
                        action.user_id,
                        "level_up",
                        {
                            "old_level": old_level,
                            "new_level": player.level,
                            "xp_total": player.xp,
                        },
                    )
        elif action.action_type == "iap_purchase":
            purchase_counter += 1
            purchase_id = f"PUR-{day_index:04d}-{purchase_counter:05d}"
            pur = Purchase(
                world_id=world_id,
                purchase_id=purchase_id,
                day_index=day_index,
                virtual_tick=action.virtual_tick,
                user_id=action.user_id,
                product_id=str(action.payload["product_id"]),
                price_usd_cents=int(action.payload["price_usd_cents"]),
                gem_granted=int(action.payload["gem_amount"]),
                status="completed",
                refunded_day=None,
                game_version=config.game_version,
            )
            purchases_to_insert.append(pur)
            emit_event(
                action.virtual_tick,
                action.user_id,
                "purchase_completed",
                {
                    "purchase_id": purchase_id,
                    "product_id": pur.product_id,
                    "price_usd_cents": pur.price_usd_cents,
                    "gem_granted": pur.gem_granted,
                },
            )
            apply_currency(
                action.virtual_tick,
                action.user_id,
                "gem",
                pur.gem_granted,
                "iap_purchase",
            )
            if action.payload.get("bonus_item_id") and config.domains.m2_items_gacha:
                apply_inventory(
                    action.virtual_tick,
                    action.user_id,
                    "item",
                    str(action.payload["bonus_item_id"]),
                    1,
                    "iap_bonus",
                )
            if action.payload.get("will_refund"):
                pending_refunds.append((int(action.payload["refund_tick"]), pur))
        elif action.action_type == "gacha_pull":
            gacha_id = str(action.payload["gacha_id"])
            cost_currency = str(action.payload["cost_currency"])
            cost_amount = int(action.payload["cost_amount"])
            banner = gacha_by_id[gacha_id]
            if apply_currency(
                action.virtual_tick,
                action.user_id,
                cost_currency,
                -cost_amount,
                "gacha_pull",
            ):
                picked = _pick_gacha_entry(
                    m2_rng, banner.rate_table, gacha_mismatch_incidents
                )
                emit_event(
                    action.virtual_tick,
                    action.user_id,
                    "gacha_pulled",
                    {
                        "gacha_id": gacha_id,
                        "pull_index": int(action.payload["pull_index"]),
                        "cost_currency": cost_currency,
                        "cost_amount": cost_amount,
                        "asset_type": str(picked["asset_type"]),
                        "asset_id": str(picked["asset_id"]),
                        "rarity": str(picked["rarity"]),
                    },
                )
                apply_inventory(
                    action.virtual_tick,
                    action.user_id,
                    str(picked["asset_type"]),
                    str(picked["asset_id"]),
                    1,
                    "gacha_pull",
                )

    # Flush any remaining same-day refunds
    flush_due_refunds(day_end_limit + 1)

    # M3 Lore: documents, passages, relations, control groups, and M3 incidents
    if config.domains.m3_lore:
        lore_events = generate_m3_lore_day(
            session=session,
            world_id=world_id,
            day_index=day_index,
            day_start_tick=day_start_tick,
            game_version=config.game_version,
            active_incidents=active_incidents,
        )
        for le in lore_events:
            emit_event(
                virtual_tick=le.virtual_tick,
                user_id=None,
                event_type="content_published",
                payload_dict=le.payload,
            )

    # M4 QA & Observability: builds, test runs, API requests, spans, logs, service incidents, recovery actions
    qa_test_runs: list[Any] = []
    qa_api_requests: list[Any] = []
    qa_spans: list[Any] = []
    qa_logs: list[Any] = []
    qa_service_incidents: list[Any] = []
    qa_recovery_actions: list[Any] = []
    if config.domains.m4_qa:
        (
            qa_test_runs,
            qa_api_requests,
            qa_spans,
            qa_logs,
            qa_service_incidents,
            qa_recovery_actions,
            qa_api_events,
        ) = generate_m4_qa_day(
            session=session,
            world_id=world_id,
            seed=world.seed,
            day_index=day_index,
            day_start_tick=day_start_tick,
            game_version=config.game_version,
            active_user_ids=active_user_ids_today,
            player_ids=list(players_by_id),
            active_incidents=active_incidents,
        )
        for ae in qa_api_events:
            emit_event(
                virtual_tick=ae.virtual_tick,
                user_id=ae.user_id,
                event_type=ae.event_type,
                payload_dict=ae.payload,
                game_version=ae.game_version,
            )

    # M2 Community: reports, tickets, reviews (reactive to active incidents!)
    reports_to_insert: list[Report] = []
    tickets_to_insert: list[Ticket] = []
    reviews_to_insert: list[Review] = []
    if config.domains.m2_community and active_user_ids_today:
        comm_rng = _seeded_rng(world.seed, f"m2_comm_{day_index}")
        # Reports
        base_reports = max(1, len(active_user_ids_today) // 25)
        if farm_incidents or dup_incidents:
            base_reports += max(3, len(active_user_ids_today) // 10)
        for r_idx in range(base_reports):
            if len(players) < 2:
                break
            reporter = comm_rng.choice(active_user_ids_today)
            if farm_incidents and farming_users:
                target = comm_rng.choice(sorted(farming_users.keys()))
                reason = "macro_suspect"
            elif dup_incidents:
                target = comm_rng.choice(active_user_ids_today)
                reason = "exploit_suspect"
            else:
                target = comm_rng.choice([p.user_id for p in players])
                reason = comm_rng.choice(tuple(REPORT_TEMPLATES.keys()))
            if target == reporter:
                target = players[0].user_id if players[0].user_id != reporter else players[-1].user_id
            reports_to_insert.append(
                Report(
                    world_id=world_id,
                    report_id=f"RPT-{day_index:04d}-{r_idx + 1:04d}",
                    day_index=day_index,
                    virtual_tick=day_start_tick + comm_rng.randint(300, SECONDS_PER_DAY - 300),
                    reporter_user_id=reporter,
                    target_user_id=target,
                    reason_code=reason,
                    summary=REPORT_TEMPLATES[reason],
                )
            )

        # Tickets (spike on refund_spike, gacha_rate_mismatch, activity_drop)
        ticket_specs: list[str] = ["bug", "account"]
        if len(active_user_ids_today) >= 30:
            ticket_specs.append("billing")
        if drop_incidents:
            ticket_specs.extend(["login"] * max(5, len(players) // 15))
        if refund_incidents:
            ticket_specs.extend(["billing"] * max(6, len(players) // 12))
        if gacha_mismatch_incidents:
            ticket_specs.extend(["gacha"] * max(6, len(players) // 12))
        if qa_outage_incidents:
            ticket_specs.extend(["bug"] * max(6, len(players) // 12))
            ticket_specs.extend(["login"] * max(4, len(players) // 18))

        for t_idx, category in enumerate(ticket_specs):
            uid = comm_rng.choice(active_user_ids_today)
            subj, body = comm_rng.choice(TICKET_TEMPLATES[category])
            tickets_to_insert.append(
                Ticket(
                    world_id=world_id,
                    ticket_id=f"TKT-{day_index:04d}-{t_idx + 1:04d}",
                    day_index=day_index,
                    virtual_tick=day_start_tick + comm_rng.randint(300, SECONDS_PER_DAY - 300),
                    user_id=uid,
                    category=category,
                    status="open" if comm_rng.random() < 0.7 else "resolved",
                    subject=subj,
                    body=body,
                    game_version=config.game_version,
                )
            )

        # Reviews (rating drops when incidents occur)
        has_user_facing_incident = bool(
            drop_incidents
            or refund_incidents
            or gacha_mismatch_incidents
            or qa_outage_incidents
        )
        review_count = max(2, len(active_user_ids_today) // 20) + (
            4 if has_user_facing_incident else 0
        )
        for rev_idx in range(review_count):
            uid = comm_rng.choice(active_user_ids_today)
            player = players_by_id[uid]
            if has_user_facing_incident and comm_rng.random() < 0.75:
                rating = comm_rng.choice((1, 2))
                title, body = comm_rng.choice(REVIEW_NEGATIVE)
            else:
                rating = comm_rng.choice((4, 5, 5, 3))
                title, body = (
                    comm_rng.choice(REVIEW_POSITIVE)
                    if rating >= 4
                    else comm_rng.choice(REVIEW_NEGATIVE)
                )
            reviews_to_insert.append(
                Review(
                    world_id=world_id,
                    review_id=f"REV-{day_index:04d}-{rev_idx + 1:04d}",
                    day_index=day_index,
                    virtual_tick=day_start_tick + comm_rng.randint(300, SECONDS_PER_DAY - 300),
                    user_id=uid,
                    platform=player.platform,
                    rating=rating,
                    title=title,
                    body=body,
                    game_version=config.game_version,
                )
            )

    if config.domains.m2_liveops:
        patches_today = session.scalars(
            select(Patch)
            .where(Patch.world_id == world_id, Patch.release_day == day_index)
            .order_by(Patch.patch_id)
        )
        for patch in patches_today:
            emit_event(patch.virtual_tick, None, "patch_released", {"patch_id": patch.patch_id})

        notices_today = session.scalars(
            select(Notice)
            .where(Notice.world_id == world_id, Notice.day_index == day_index)
            .order_by(Notice.notice_id)
        )
        for notice in notices_today:
            emit_event(day_start_tick, None, "notice_published", {"notice_id": notice.notice_id})

        for entry in liveops_active:
            if entry.start_day == day_index:
                emit_event(entry.start_tick, None, "liveops_started", {
                    "liveops_id": entry.liveops_id, "event_kind": entry.event_kind,
                })

    for guild in session.scalars(
        select(Guild)
        .where(Guild.world_id == world_id, Guild.created_day == day_index)
        .order_by(Guild.guild_id)
    ):
        if config.domains.m2_community:
            emit_event(day_start_tick, guild.leader_user_id, "guild_created", {"guild_id": guild.guild_id})
    for report in reports_to_insert:
        emit_event(report.virtual_tick, report.reporter_user_id, "report_created", {"report_id": report.report_id})
    for ticket in tickets_to_insert:
        emit_event(ticket.virtual_tick, ticket.user_id, "ticket_created", {"ticket_id": ticket.ticket_id})
    for review in reviews_to_insert:
        emit_event(review.virtual_tick, review.user_id, "review_posted", {"review_id": review.review_id})

    # Keep equal-tick ledger and inventory operations in their original order.
    events_to_insert.sort(key=lambda event: event.virtual_tick)

    day_row = Day(
        world_id=world_id,
        day_index=day_index,
        status="completed",
        event_count=len(events_to_insert),
        generated_at=datetime.now(timezone.utc),
        config_snapshot=world.config,
        generator_version=GENERATOR_VERSION,
    )
    metric_row = DailyMetric(
        world_id=world_id,
        day_index=day_index,
        dau=len(dau_users),
        sessions=sessions_count,
        currency_supply=currency_supply,
        currency_sink=currency_sink,
    )

    session.add(day_row)
    session.flush()
    session.add_all(events_to_insert)
    if new_inventories:
        session.add_all(new_inventories)
    if stage_attempts_to_insert:
        session.add_all(stage_attempts_to_insert)
    if purchases_to_insert:
        session.add_all(purchases_to_insert)
    if reports_to_insert:
        session.add_all(reports_to_insert)
    if tickets_to_insert:
        session.add_all(tickets_to_insert)
    if reviews_to_insert:
        session.add_all(reviews_to_insert)
    if qa_test_runs:
        session.add_all(qa_test_runs)
    if qa_api_requests:
        session.add_all(qa_api_requests)
    if qa_spans:
        session.add_all(qa_spans)
        session.flush()
    if qa_logs:
        session.add_all(qa_logs)
    if qa_service_incidents:
        session.add_all(qa_service_incidents)
        session.flush()
    if qa_recovery_actions:
        session.add_all(qa_recovery_actions)
    session.add(metric_row)
    world.next_day_index = day_index + 1
    session.commit()
    session.refresh(day_row)
    session.refresh(metric_row)
    return day_row, metric_row, False


def generate_day(
    session: Session, world_id: str, expected_day_index: int
) -> tuple[Day, DailyMetric, bool]:
    """Generate a single virtual day atomically with per-world concurrency protection."""
    with _world_lock(session, world_id):
        try:
            return _generate_day_locked(session, world_id, expected_day_index)
        except Exception:
            session.rollback()
            raise
