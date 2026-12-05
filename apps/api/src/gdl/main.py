"""FastAPI application and /api/v1 routes for Game Data Lab (M1 + M2)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text, tuple_
from sqlalchemy.orm import Session

from gdl.auth import require_admin_key, require_read_key
from gdl.config import get_settings
from gdl.db import format_utc_z, get_db
from gdl.generator import (
    DayConflictError,
    IncidentNotFoundError,
    InvalidConfigUpdateError,
    WorldAlreadyExistsError,
    WorldNotFoundError,
    cancel_incident,
    create_incident,
    create_world,
    generate_day,
    update_world_config,
)
from gdl.models import (
    ApiRequest,
    Build,
    CanonVersion,
    Character,
    DailyMetric,
    Entity,
    Event,
    GachaTable,
    Guild,
    Incident,
    Inventory,
    Item,
    LiveOpsEvent,
    LogEntry,
    LoreDocument,
    LorePassage,
    Notice,
    Patch,
    Player,
    Product,
    Purchase,
    Quest,
    RecoveryAction,
    Relation,
    Report,
    Review,
    ServiceIncident,
    Span,
    StageAttempt,
    TestCase,
    TestRun,
    Ticket,
    World,
)
from gdl.observations import build_observations
from gdl.schemas import (
    ApiRequestOut,
    BuildOut,
    CanonVersionOut,
    CharacterOut,
    CursorListResponse,
    DailyMetricOut,
    DailyMetricsResponse,
    DayGenerateRequest,
    DayGenerateResponse,
    EntityOut,
    EventOut,
    EventsResponse,
    GachaTableOut,
    GuildOut,
    HealthResponse,
    IncidentAdminOut,
    IncidentCreate,
    InvalidIncidentError,
    IncidentsListResponse,
    InventoryOut,
    ItemOut,
    LiveOpsEventOut,
    LogEntryOut,
    LoreDocumentOut,
    LorePassageOut,
    NoticeOut,
    PatchOut,
    PlayerOut,
    PlayersResponse,
    ProductOut,
    PurchaseOut,
    QuestOut,
    RecoveryActionOut,
    RelationOut,
    ReportOut,
    ReviewOut,
    ServiceIncidentOut,
    SpanOut,
    StageAttemptOut,
    TestCaseOut,
    TestRunOut,
    TicketOut,
    WorldAdmin,
    WorldConfig,
    WorldConfigPatch,
    WorldCreate,
    WorldPublic,
    WorldsListResponse,
)

api_v1 = APIRouter(prefix="/api/v1")


def _to_world_public(world: World) -> WorldPublic:
    return WorldPublic(
        world_id=world.world_id,
        name=world.name,
        epoch_start_utc=format_utc_z(world.epoch_start_utc),
        next_day_index=world.next_day_index,
    )


def _to_world_admin(world: World) -> WorldAdmin:
    return WorldAdmin(
        world_id=world.world_id,
        name=world.name,
        seed=world.seed,
        epoch_start_utc=format_utc_z(world.epoch_start_utc),
        next_day_index=world.next_day_index,
        config=WorldConfig.model_validate(world.config),
    )


def _ensure_world_exists(session: Session, world_id: str) -> World:
    world = session.get(World, world_id)
    if world is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"World '{world_id}' not found",
        )
    return world


def _cursor_paginate_single_id(
    session: Session,
    model_cls: Any,
    id_col: Any,
    world_id: str,
    after: str,
    limit: int,
) -> tuple[list[Any], str | None, bool]:
    stmt = select(model_cls).where(model_cls.world_id == world_id)
    if after:
        stmt = stmt.where(id_col > after)
    stmt = stmt.order_by(id_col.asc()).limit(limit + 1)
    rows = list(session.scalars(stmt))
    has_more = len(rows) > limit
    page = rows[:limit]
    next_after = getattr(page[-1], id_col.key) if page else (after or None)
    return page, next_after, has_more


# ---------------------------------------------------------------------------
# Health (no auth)
# ---------------------------------------------------------------------------


@api_v1.get("/health", response_model=HealthResponse, tags=["health"])
def health(session: Session = Depends(get_db)) -> HealthResponse:
    session.execute(text("SELECT 1"))
    return HealthResponse(status="ok", db="ok")


# ---------------------------------------------------------------------------
# Admin endpoints (GDL_ADMIN_KEY)
# ---------------------------------------------------------------------------


@api_v1.post(
    "/worlds",
    response_model=WorldAdmin,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_key)],
    tags=["admin"],
)
def post_world(
    payload: WorldCreate, session: Session = Depends(get_db)
) -> WorldAdmin:
    try:
        world = create_world(session, payload)
    except WorldAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    return _to_world_admin(world)


@api_v1.get(
    "/worlds/{world_id}/admin",
    response_model=WorldAdmin,
    dependencies=[Depends(require_admin_key)],
    tags=["admin"],
)
def get_world_admin(
    world_id: str, session: Session = Depends(get_db)
) -> WorldAdmin:
    world = _ensure_world_exists(session, world_id)
    return _to_world_admin(world)


@api_v1.patch(
    "/worlds/{world_id}/config",
    response_model=WorldAdmin,
    dependencies=[Depends(require_admin_key)],
    tags=["admin"],
)
def patch_world_config(
    world_id: str,
    payload: WorldConfigPatch,
    session: Session = Depends(get_db),
) -> WorldAdmin:
    try:
        world = update_world_config(session, world_id, payload)
    except WorldNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except InvalidConfigUpdateError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    return _to_world_admin(world)


@api_v1.post(
    "/worlds/{world_id}/days",
    response_model=DayGenerateResponse,
    dependencies=[Depends(require_admin_key)],
    tags=["admin"],
)
def post_generate_day(
    world_id: str,
    payload: DayGenerateRequest,
    session: Session = Depends(get_db),
) -> DayGenerateResponse:
    try:
        day_row, metric_row, idempotent = generate_day(
            session, world_id, payload.expected_day_index
        )
    except WorldNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except (DayConflictError, InvalidIncidentError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc

    return DayGenerateResponse(
        world_id=day_row.world_id,
        day_index=day_row.day_index,
        status=day_row.status,
        event_count=day_row.event_count,
        generated_at=format_utc_z(day_row.generated_at),
        idempotent=idempotent,
        metrics=DailyMetricOut(
            day_index=metric_row.day_index,
            dau=metric_row.dau,
            sessions=metric_row.sessions,
            currency_supply=metric_row.currency_supply,
            currency_sink=metric_row.currency_sink,
        ),
    )


@api_v1.post(
    "/worlds/{world_id}/incidents",
    response_model=IncidentAdminOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_key)],
    tags=["admin"],
)
def post_incident(
    world_id: str,
    payload: IncidentCreate,
    session: Session = Depends(get_db),
) -> IncidentAdminOut:
    try:
        inc = create_incident(
            session=session,
            world_id=world_id,
            incident_type=payload.type,
            start_day=payload.start_day,
            end_day=payload.end_day,
            params=payload.params,
        )
    except WorldNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except InvalidIncidentError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    return IncidentAdminOut(
        incident_id=inc.incident_id,
        world_id=inc.world_id,
        type=inc.type,
        start_day=inc.start_day,
        end_day=inc.end_day,
        params=inc.params,
        cancelled=inc.cancelled,
        created_at=format_utc_z(inc.created_at),
    )


@api_v1.get(
    "/worlds/{world_id}/incidents",
    response_model=IncidentsListResponse,
    dependencies=[Depends(require_admin_key)],
    tags=["admin"],
)
def get_incidents(
    world_id: str, session: Session = Depends(get_db)
) -> IncidentsListResponse:
    _ensure_world_exists(session, world_id)
    rows = list(
        session.scalars(
            select(Incident)
            .where(Incident.world_id == world_id)
            .order_by(Incident.start_day.asc(), Incident.incident_id.asc())
        )
    )
    return IncidentsListResponse(
        world_id=world_id,
        incidents=[
            IncidentAdminOut(
                incident_id=row.incident_id,
                world_id=row.world_id,
                type=row.type,
                start_day=row.start_day,
                end_day=row.end_day,
                params=row.params,
                cancelled=row.cancelled,
                created_at=format_utc_z(row.created_at),
            )
            for row in rows
        ],
    )


@api_v1.post(
    "/worlds/{world_id}/incidents/{incident_id}/cancel",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin_key)],
    tags=["admin"],
)
def post_cancel_incident(
    world_id: str, incident_id: str, session: Session = Depends(get_db)
) -> Response:
    try:
        cancel_incident(session, world_id, incident_id)
    except (WorldNotFoundError, IncidentNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# M1 Read endpoints (GDL_READ_KEY) — never expose seed, config, or incidents
# ---------------------------------------------------------------------------


@api_v1.get(
    "/worlds",
    response_model=WorldsListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["read"],
)
def list_worlds(session: Session = Depends(get_db)) -> WorldsListResponse:
    worlds = list(
        session.scalars(
            select(World).order_by(World.created_at.asc(), World.world_id.asc())
        )
    )
    return WorldsListResponse(worlds=[_to_world_public(w) for w in worlds])


@api_v1.get(
    "/worlds/{world_id}/players",
    response_model=PlayersResponse,
    dependencies=[Depends(require_read_key)],
    tags=["read"],
)
def get_players(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> PlayersResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Player, Player.user_id, world_id, after, limit
    )
    return PlayersResponse(
        world_id=world_id,
        players=[
            PlayerOut(
                user_id=p.user_id,
                segment=p.segment,
                country=p.country,
                platform=p.platform,
                joined_day=p.joined_day,
                level=p.level,
                xp=p.xp,
                tutorial_completed=p.tutorial_completed,
                guild_id=p.guild_id,
            )
            for p in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/events",
    response_model=EventsResponse,
    dependencies=[Depends(require_read_key)],
    tags=["read"],
)
def get_events(
    world_id: str,
    after_seq: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> EventsResponse:
    _ensure_world_exists(session, world_id)
    stmt = (
        select(Event)
        .where(Event.world_id == world_id, Event.seq > after_seq)
        .order_by(Event.seq.asc())
        .limit(limit + 1)
    )
    rows = list(session.scalars(stmt))
    has_more = len(rows) > limit
    page = rows[:limit]
    next_after_seq = page[-1].seq if page else after_seq
    return EventsResponse(
        world_id=world_id,
        events=[
            EventOut(
                seq=e.seq,
                event_id=e.event_id,
                event_type=e.event_type,
                virtual_tick=e.virtual_tick,
                user_id=e.user_id,
                game_version=e.game_version,
                payload=e.payload,
            )
            for e in page
        ],
        next_after_seq=next_after_seq,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/metrics/daily",
    response_model=DailyMetricsResponse,
    dependencies=[Depends(require_read_key)],
    tags=["read"],
)
def get_daily_metrics(
    world_id: str,
    from_day: int | None = Query(default=None, ge=0),
    to_day: int | None = Query(default=None, ge=0),
    session: Session = Depends(get_db),
) -> DailyMetricsResponse:
    _ensure_world_exists(session, world_id)
    if from_day is not None and to_day is not None and from_day > to_day:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="from_day must be less than or equal to to_day",
        )
    stmt = select(DailyMetric).where(DailyMetric.world_id == world_id)
    if from_day is not None:
        stmt = stmt.where(DailyMetric.day_index >= from_day)
    if to_day is not None:
        stmt = stmt.where(DailyMetric.day_index <= to_day)
    stmt = stmt.order_by(DailyMetric.day_index.asc())
    rows = list(session.scalars(stmt))
    return DailyMetricsResponse(
        world_id=world_id,
        metrics=[
            DailyMetricOut(
                day_index=m.day_index,
                dau=m.dau,
                sessions=m.sessions,
                currency_supply=m.currency_supply,
                currency_sink=m.currency_sink,
            )
            for m in rows
        ],
    )


@api_v1.get(
    "/worlds/{world_id}/observations",
    dependencies=[Depends(require_read_key)],
    tags=["read"],
)
def get_observations(
    world_id: str,
    from_day: int | None = Query(default=None, ge=0),
    to_day: int | None = Query(default=None, ge=0),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    return build_observations(session, world_id, from_day, to_day)


# ---------------------------------------------------------------------------
# M2 Domain Read endpoints (GDL_READ_KEY, cursor pagination)
# ---------------------------------------------------------------------------


@api_v1.get(
    "/worlds/{world_id}/items",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_items(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Item, Item.item_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            ItemOut(
                item_id=r.item_id,
                name=r.name,
                category=r.category,
                rarity=r.rarity,
                base_price_gold=r.base_price_gold,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/characters",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_characters(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Character, Character.character_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            CharacterOut(
                character_id=r.character_id,
                name=r.name,
                rarity=r.rarity,
                role=r.role,
                element=r.element,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/inventories",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_inventories(
    world_id: str,
    after: str = Query(default="", max_length=160),
    user_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    stmt = select(Inventory).where(Inventory.world_id == world_id)
    if user_id:
        stmt = stmt.where(Inventory.user_id == user_id)
    if after:
        parts = after.split(":", 2)
        if len(parts) != 3:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="after cursor for inventories must be 'user_id:asset_type:asset_id'",
            )
        stmt = stmt.where(
            tuple_(Inventory.user_id, Inventory.asset_type, Inventory.asset_id)
            > tuple(parts)
        )
    stmt = stmt.order_by(
        Inventory.user_id.asc(),
        Inventory.asset_type.asc(),
        Inventory.asset_id.asc(),
    ).limit(limit + 1)
    rows = list(session.scalars(stmt))
    has_more = len(rows) > limit
    page = rows[:limit]
    next_after = (
        f"{page[-1].user_id}:{page[-1].asset_type}:{page[-1].asset_id}"
        if page
        else (after or None)
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            InventoryOut(
                user_id=r.user_id,
                asset_type=r.asset_type,
                asset_id=r.asset_id,
                quantity=r.quantity,
                updated_day=r.updated_day,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/gacha-tables",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_gacha_tables(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, GachaTable, GachaTable.gacha_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            GachaTableOut(
                gacha_id=r.gacha_id,
                name=r.name,
                cost_currency=r.cost_currency,
                cost_amount=r.cost_amount,
                rate_table=r.rate_table,
                active_from_day=r.active_from_day,
                active_to_day=r.active_to_day,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/quests",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_quests(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Quest, Quest.quest_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            QuestOut(
                quest_id=r.quest_id,
                title=r.title,
                quest_type=r.quest_type,
                reward_gold=r.reward_gold,
                reward_gem=r.reward_gem,
                reward_xp=r.reward_xp,
                reward_item_id=r.reward_item_id,
                stage_id=r.stage_id,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/stage-attempts",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_stage_attempts(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, StageAttempt, StageAttempt.attempt_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            StageAttemptOut(
                attempt_id=r.attempt_id,
                day_index=r.day_index,
                virtual_tick=r.virtual_tick,
                user_id=r.user_id,
                stage_id=r.stage_id,
                chapter=r.chapter,
                cleared=r.cleared,
                duration_seconds=r.duration_seconds,
                game_version=r.game_version,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/products",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_products(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Product, Product.product_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            ProductOut(
                product_id=r.product_id,
                name=r.name,
                price_usd_cents=r.price_usd_cents,
                gem_amount=r.gem_amount,
                bonus_item_id=r.bonus_item_id,
                is_active=r.is_active,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/purchases",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_purchases(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Purchase, Purchase.purchase_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            PurchaseOut(
                purchase_id=r.purchase_id,
                day_index=r.day_index,
                virtual_tick=r.virtual_tick,
                user_id=r.user_id,
                product_id=r.product_id,
                price_usd_cents=r.price_usd_cents,
                gem_granted=r.gem_granted,
                status=r.status,
                refunded_day=r.refunded_day,
                game_version=r.game_version,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/liveops-events",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_liveops_events(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, LiveOpsEvent, LiveOpsEvent.liveops_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            LiveOpsEventOut(
                liveops_id=r.liveops_id,
                event_kind=r.event_kind,
                title=r.title,
                start_day=r.start_day,
                end_day=r.end_day,
                start_tick=r.start_tick,
                reward_multiplier=r.reward_multiplier,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/patches",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_patches(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Patch, Patch.patch_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            PatchOut(
                patch_id=r.patch_id,
                game_version=r.game_version,
                release_day=r.release_day,
                virtual_tick=r.virtual_tick,
                title=r.title,
                notes=r.notes,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/notices",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_notices(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Notice, Notice.notice_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            NoticeOut(
                notice_id=r.notice_id,
                day_index=r.day_index,
                category=r.category,
                title=r.title,
                body=r.body,
                related_patch_id=r.related_patch_id,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/guilds",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_guilds(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Guild, Guild.guild_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            GuildOut(
                guild_id=r.guild_id,
                name=r.name,
                leader_user_id=r.leader_user_id,
                created_day=r.created_day,
                member_count=r.member_count,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/tickets",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_tickets(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Ticket, Ticket.ticket_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            TicketOut(
                ticket_id=r.ticket_id,
                day_index=r.day_index,
                virtual_tick=r.virtual_tick,
                user_id=r.user_id,
                category=r.category,
                status=r.status,
                subject=r.subject,
                body=r.body,
                game_version=r.game_version,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/reviews",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_reviews(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Review, Review.review_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            ReviewOut(
                review_id=r.review_id,
                day_index=r.day_index,
                virtual_tick=r.virtual_tick,
                user_id=r.user_id,
                platform=r.platform,
                rating=r.rating,
                title=r.title,
                body=r.body,
                game_version=r.game_version,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/reports",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m2-read"],
)
def get_reports(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Report, Report.report_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            ReportOut(
                report_id=r.report_id,
                day_index=r.day_index,
                virtual_tick=r.virtual_tick,
                reporter_user_id=r.reporter_user_id,
                target_user_id=r.target_user_id,
                reason_code=r.reason_code,
                summary=r.summary,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


# ---------------------------------------------------------------------------
# M3 Lore Read endpoints (GDL_READ_KEY, cursor pagination)
# ---------------------------------------------------------------------------


@api_v1.get(
    "/worlds/{world_id}/canon-versions",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m3-read"],
)
def get_canon_versions(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, CanonVersion, CanonVersion.canon_version_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            CanonVersionOut(
                canon_version_id=r.canon_version_id,
                label=r.label,
                game_version=r.game_version,
                introduced_day=r.introduced_day,
                is_active=r.is_active,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/lore/documents",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m3-read"],
)
def get_lore_documents(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, LoreDocument, LoreDocument.document_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            LoreDocumentOut(
                document_id=r.document_id,
                canon_version_id=r.canon_version_id,
                title=r.title,
                doc_type=r.doc_type,
                published_day=r.published_day,
                game_version=r.game_version,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/lore/passages",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m3-read"],
)
def get_lore_passages(
    world_id: str,
    after: str = Query(default="", max_length=64),
    document_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    stmt = select(LorePassage).where(LorePassage.world_id == world_id)
    if document_id:
        stmt = stmt.where(LorePassage.document_id == document_id)
    if after:
        stmt = stmt.where(LorePassage.passage_id > after)
    stmt = stmt.order_by(LorePassage.passage_id.asc()).limit(limit + 1)
    rows = list(session.scalars(stmt))
    has_more = len(rows) > limit
    page = rows[:limit]
    next_after = page[-1].passage_id if page else (after or None)
    return CursorListResponse(
        world_id=world_id,
        items=[
            LorePassageOut(
                passage_id=r.passage_id,
                document_id=r.document_id,
                passage_index=r.passage_index,
                text=r.text,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/lore/entities",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m3-read"],
)
def get_lore_entities(
    world_id: str,
    after: str = Query(default="", max_length=64),
    entity_type: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    stmt = select(Entity).where(Entity.world_id == world_id)
    if entity_type:
        stmt = stmt.where(Entity.entity_type == entity_type)
    if after:
        stmt = stmt.where(Entity.entity_id > after)
    stmt = stmt.order_by(Entity.entity_id.asc()).limit(limit + 1)
    rows = list(session.scalars(stmt))
    has_more = len(rows) > limit
    page = rows[:limit]
    next_after = page[-1].entity_id if page else (after or None)
    return CursorListResponse(
        world_id=world_id,
        items=[
            EntityOut(
                entity_id=r.entity_id,
                entity_type=r.entity_type,
                name=r.name,
                summary=r.summary,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/lore/relations",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m3-read"],
)
def get_lore_relations(
    world_id: str,
    after: str = Query(default="", max_length=64),
    canon_version_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    stmt = select(Relation).where(Relation.world_id == world_id)
    if canon_version_id:
        stmt = stmt.where(Relation.canon_version_id == canon_version_id)
    if after:
        stmt = stmt.where(Relation.relation_id > after)
    stmt = stmt.order_by(Relation.relation_id.asc()).limit(limit + 1)
    rows = list(session.scalars(stmt))
    has_more = len(rows) > limit
    page = rows[:limit]
    next_after = page[-1].relation_id if page else (after or None)
    return CursorListResponse(
        world_id=world_id,
        items=[
            RelationOut(
                relation_id=r.relation_id,
                canon_version_id=r.canon_version_id,
                subject=r.subject,
                predicate=r.predicate,
                object=r.object,
                valid_from=r.valid_from,
                valid_to=r.valid_to,
                passage_id=r.passage_id,
                published_day=r.published_day,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


# ---------------------------------------------------------------------------
# M4 QA & Observability Read endpoints (GDL_READ_KEY, cursor pagination)
# ---------------------------------------------------------------------------


@api_v1.get(
    "/worlds/{world_id}/builds",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m4-read"],
)
def get_builds(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, Build, Build.build_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            BuildOut(
                build_id=r.build_id,
                game_version=r.game_version,
                patch_id=r.patch_id,
                commit_sha=r.commit_sha,
                built_day=r.built_day,
                virtual_tick=r.virtual_tick,
                status=r.status,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/test-cases",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m4-read"],
)
def get_test_cases(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session, TestCase, TestCase.test_case_id, world_id, after, limit
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            TestCaseOut(
                test_case_id=r.test_case_id,
                suite=r.suite,
                title=r.title,
                target=r.target,
                is_critical=r.is_critical,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/test-runs",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m4-read"],
)
def get_test_runs(
    world_id: str,
    after: str = Query(default="", max_length=64),
    build_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    stmt = select(TestRun).where(TestRun.world_id == world_id)
    if build_id:
        stmt = stmt.where(TestRun.build_id == build_id)
    if after:
        stmt = stmt.where(TestRun.test_run_id > after)
    stmt = stmt.order_by(TestRun.test_run_id.asc()).limit(limit + 1)
    rows = list(session.scalars(stmt))
    has_more = len(rows) > limit
    page = rows[:limit]
    next_after = page[-1].test_run_id if page else (after or None)
    return CursorListResponse(
        world_id=world_id,
        items=[
            TestRunOut(
                test_run_id=r.test_run_id,
                day_index=r.day_index,
                virtual_tick=r.virtual_tick,
                build_id=r.build_id,
                test_case_id=r.test_case_id,
                status=r.status,
                duration_ms=r.duration_ms,
                error_signature=r.error_signature,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/api-requests",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m4-read"],
)
def get_api_requests(
    world_id: str,
    after: str = Query(default="", max_length=64),
    trace_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    stmt = select(ApiRequest).where(ApiRequest.world_id == world_id)
    if trace_id:
        stmt = stmt.where(ApiRequest.trace_id == trace_id)
    if after:
        stmt = stmt.where(ApiRequest.request_id > after)
    stmt = stmt.order_by(ApiRequest.request_id.asc()).limit(limit + 1)
    rows = list(session.scalars(stmt))
    has_more = len(rows) > limit
    page = rows[:limit]
    next_after = page[-1].request_id if page else (after or None)
    return CursorListResponse(
        world_id=world_id,
        items=[
            ApiRequestOut(
                request_id=r.request_id,
                day_index=r.day_index,
                virtual_tick=r.virtual_tick,
                trace_id=r.trace_id,
                build_id=r.build_id,
                user_id=r.user_id,
                method=r.method,
                route=r.route,
                status_code=r.status_code,
                latency_ms=r.latency_ms,
                request_key=r.request_key,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/logs",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m4-read"],
)
def get_logs(
    world_id: str,
    after: str = Query(default="", max_length=64),
    trace_id: str | None = Query(default=None, max_length=64),
    level: str | None = Query(default=None, max_length=16),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    stmt = select(LogEntry).where(LogEntry.world_id == world_id)
    if trace_id:
        stmt = stmt.where(LogEntry.trace_id == trace_id)
    if level:
        stmt = stmt.where(LogEntry.level == level)
    if after:
        stmt = stmt.where(LogEntry.log_id > after)
    stmt = stmt.order_by(LogEntry.log_id.asc()).limit(limit + 1)
    rows = list(session.scalars(stmt))
    has_more = len(rows) > limit
    page = rows[:limit]
    next_after = page[-1].log_id if page else (after or None)
    return CursorListResponse(
        world_id=world_id,
        items=[
            LogEntryOut(
                log_id=r.log_id,
                day_index=r.day_index,
                virtual_tick=r.virtual_tick,
                trace_id=r.trace_id,
                span_id=r.span_id,
                build_id=r.build_id,
                level=r.level,
                service=r.service,
                message=r.message,
                error_code=r.error_code,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/traces",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m4-read"],
)
def get_traces(
    world_id: str,
    after: str = Query(default="", max_length=64),
    trace_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    stmt = select(Span).where(Span.world_id == world_id)
    if trace_id:
        stmt = stmt.where(Span.trace_id == trace_id)
    if after:
        stmt = stmt.where(Span.span_id > after)
    stmt = stmt.order_by(Span.span_id.asc()).limit(limit + 1)
    rows = list(session.scalars(stmt))
    has_more = len(rows) > limit
    page = rows[:limit]
    next_after = page[-1].span_id if page else (after or None)
    return CursorListResponse(
        world_id=world_id,
        items=[
            SpanOut(
                span_id=r.span_id,
                day_index=r.day_index,
                trace_id=r.trace_id,
                parent_span_id=r.parent_span_id,
                build_id=r.build_id,
                service=r.service,
                operation=r.operation,
                start_tick=r.start_tick,
                duration_ms=r.duration_ms,
                status=r.status,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/service-incidents",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m4-read"],
)
def get_service_incidents(
    world_id: str,
    after: str = Query(default="", max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    page, next_after, has_more = _cursor_paginate_single_id(
        session,
        ServiceIncident,
        ServiceIncident.service_incident_id,
        world_id,
        after,
        limit,
    )
    return CursorListResponse(
        world_id=world_id,
        items=[
            ServiceIncidentOut(
                service_incident_id=r.service_incident_id,
                opened_day=r.opened_day,
                resolved_day=r.resolved_day,
                virtual_tick=r.virtual_tick,
                build_id=r.build_id,
                severity=r.severity,
                status=r.status,
                affected_route=r.affected_route,
                symptom_summary=r.symptom_summary,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


@api_v1.get(
    "/worlds/{world_id}/recovery-actions",
    response_model=CursorListResponse,
    dependencies=[Depends(require_read_key)],
    tags=["m4-read"],
)
def get_recovery_actions(
    world_id: str,
    after: str = Query(default="", max_length=64),
    service_incident_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> CursorListResponse:
    _ensure_world_exists(session, world_id)
    stmt = select(RecoveryAction).where(RecoveryAction.world_id == world_id)
    if service_incident_id:
        stmt = stmt.where(RecoveryAction.service_incident_id == service_incident_id)
    if after:
        stmt = stmt.where(RecoveryAction.action_id > after)
    stmt = stmt.order_by(RecoveryAction.action_id.asc()).limit(limit + 1)
    rows = list(session.scalars(stmt))
    has_more = len(rows) > limit
    page = rows[:limit]
    next_after = page[-1].action_id if page else (after or None)
    return CursorListResponse(
        world_id=world_id,
        items=[
            RecoveryActionOut(
                action_id=r.action_id,
                day_index=r.day_index,
                virtual_tick=r.virtual_tick,
                service_incident_id=r.service_incident_id,
                build_id=r.build_id,
                action_type=r.action_type,
                target_version=r.target_version,
                notes=r.notes,
            ).model_dump()
            for r in page
        ],
        next_after=next_after,
        has_more=has_more,
    )


def create_app() -> FastAPI:
    app = FastAPI(title="Game Data Lab API", version="0.4.0")
    try:
        origins = list(get_settings().cors_origins)
    except RuntimeError:
        origins = ["http://localhost:3000"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(api_v1)
    return app


app = create_app()
