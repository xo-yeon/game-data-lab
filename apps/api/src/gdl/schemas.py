"""Pydantic v2 request/response schemas for Game Data Lab API v1 (M1 + M2)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from gdl.catalogs import API_ROUTES, TEST_CASES_CATALOG

MAX_DB_INTEGER = 2**31 - 1
MIN_DB_INTEGER = -(2**31)

SUPPORTED_INCIDENT_TYPES = (
    "activity_drop",
    "reward_duplicate",
    "farming",
    "refund_spike",
    "gacha_rate_mismatch",
    "canon_conflict",
    "timeline_error",
    "missing_source",
    "api_5xx",
    "timeout",
    "duplicate_request",
    "regression_after_patch",
    "flaky_test",
)
IncidentTypeLiteral = Literal[
    "activity_drop",
    "reward_duplicate",
    "farming",
    "refund_spike",
    "gacha_rate_mismatch",
    "canon_conflict",
    "timeline_error",
    "missing_source",
    "api_5xx",
    "timeout",
    "duplicate_request",
    "regression_after_patch",
    "flaky_test",
]


class DomainToggles(BaseModel):
    model_config = ConfigDict(extra="forbid")

    m1_core: bool = True
    m2_progression: bool = True
    m2_items_gacha: bool = True
    m2_monetization: bool = True
    m2_liveops: bool = True
    m2_community: bool = True
    m3_lore: bool = True
    m4_qa: bool = True


class WorldConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_count: int = Field(default=100, ge=10, le=1000)
    daily_login_rate: float = Field(default=0.6, ge=0.0, le=1.0)
    quest_reward_gold: int = Field(default=100, ge=0, le=MAX_DB_INTEGER)
    shop_price_gold: int = Field(default=80, ge=1, le=MAX_DB_INTEGER)
    purchase_probability: float = Field(default=0.4, ge=0.0, le=1.0)
    game_version: str = Field(default="1.0.0", min_length=1, max_length=40)
    # M2 knobs
    gacha_pull_probability: float = Field(default=0.35, ge=0.0, le=1.0)
    iap_purchase_probability: float = Field(default=0.12, ge=0.0, le=1.0)
    base_refund_rate: float = Field(default=0.02, ge=0.0, le=1.0)
    domains: DomainToggles = Field(default_factory=DomainToggles)


class WorldConfigPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_count: int | None = Field(default=None, ge=10, le=1000)
    daily_login_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    quest_reward_gold: int | None = Field(default=None, ge=0, le=MAX_DB_INTEGER)
    shop_price_gold: int | None = Field(default=None, ge=1, le=MAX_DB_INTEGER)
    purchase_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    game_version: str | None = Field(default=None, min_length=1, max_length=40)
    gacha_pull_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    iap_purchase_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    base_refund_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    domains: DomainToggles | None = None


class WorldCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    world_id: str | None = Field(default=None, pattern=r"^[a-z0-9_-]{2,32}$")
    name: str = Field(min_length=1, max_length=120)
    seed: int = Field(default=42, ge=MIN_DB_INTEGER, le=MAX_DB_INTEGER)
    epoch_start_utc: datetime = Field(
        default_factory=lambda: datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    )
    config: WorldConfig = Field(default_factory=WorldConfig)


class WorldPublic(BaseModel):
    """Read-API world representation. Explicitly excludes seed, config, and incidents."""

    model_config = ConfigDict(extra="forbid")

    world_id: str
    name: str
    epoch_start_utc: str
    next_day_index: int


class WorldAdmin(BaseModel):
    """Admin-only world representation including seed and config."""

    model_config = ConfigDict(extra="forbid")

    world_id: str
    name: str
    seed: int
    epoch_start_utc: str
    next_day_index: int
    config: WorldConfig


class WorldsListResponse(BaseModel):
    worlds: list[WorldPublic]


class DayGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_day_index: int = Field(ge=0)


class DailyMetricOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day_index: int
    dau: int
    sessions: int
    currency_supply: int
    currency_sink: int


class DayGenerateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    world_id: str
    day_index: int
    status: str
    event_count: int
    generated_at: str
    idempotent: bool
    metrics: DailyMetricOut


class InvalidIncidentError(ValueError):
    pass


_probability = TypeAdapter(Annotated[float, Field(strict=True, ge=0, le=1)])
_extra_grants = TypeAdapter(Annotated[int, Field(strict=True, ge=1, le=100)])
_qa_count = TypeAdapter(Annotated[int, Field(strict=True, ge=1, le=100)])
_qa_route = TypeAdapter(str)
_era_year = TypeAdapter(
    Annotated[int, Field(strict=True, ge=MIN_DB_INTEGER, le=MAX_DB_INTEGER)]
)
_lore_id = TypeAdapter(Annotated[str, Field(min_length=1, max_length=64)])
_lore_fields: dict[str, TypeAdapter[Any]] = {
    "canon_version_id": TypeAdapter(Literal["CV-001", "CV-002"]),
    "subject": _lore_id,
    "predicate": _lore_id,
    "object": _lore_id,
    "valid_from": _era_year,
    "valid_to": _era_year,
}
_incident_fields: dict[str, dict[str, TypeAdapter[Any]]] = {
    "activity_drop": {
        "factor": _probability,
        "segment": TypeAdapter(Literal["casual", "midcore", "hardcore", "newbie"]),
        "platform": TypeAdapter(Literal["ios", "android", "pc"]),
    },
    "reward_duplicate": {"rate": _probability, "extra_grants": _extra_grants},
    "farming": {"user_ratio": _probability, "extra_rewards": _extra_grants},
    "refund_spike": {"refund_rate": _probability},
    "gacha_rate_mismatch": {"legendary_multiplier": _probability},
    "canon_conflict": _lore_fields,
    "timeline_error": _lore_fields,
    "missing_source": _lore_fields,
    "api_5xx": {"route": _qa_route, "count": _qa_count},
    "timeout": {"route": _qa_route, "count": _qa_count},
    "duplicate_request": {"route": _qa_route, "groups": _qa_count},
    "regression_after_patch": {"route": _qa_route, "count": _qa_count},
    "flaky_test": {"test_case_id": TypeAdapter(str)},
}
QA_INCIDENT_TYPES = frozenset(
    {"api_5xx", "timeout", "duplicate_request", "regression_after_patch", "flaky_test"}
)
_QA_METHOD_BY_ROUTE = {route: method for method, route, _, _ in API_ROUTES}
_QA_TEST_CASE_IDS = {case["test_case_id"] for case in TEST_CASES_CATALOG}


def validate_incident_params(kind: str, params: dict[str, Any]) -> None:
    fields = _incident_fields.get(kind)
    if fields is None:
        return
    for key, value in params.items():
        if key not in fields:
            raise InvalidIncidentError(f"Unknown parameter '{key}' for {kind}")
        try:
            fields[key].validate_python(value)
        except ValueError as exc:
            raise InvalidIncidentError(f"Invalid parameter '{key}' for {kind}") from exc
    if kind in QA_INCIDENT_TYPES:
        if "route" in params:
            method = _QA_METHOD_BY_ROUTE.get(params["route"])
            if method is None or (kind == "duplicate_request" and method != "POST"):
                raise InvalidIncidentError(f"Unsupported synthetic route for {kind}")
        if "test_case_id" in params and params["test_case_id"] not in _QA_TEST_CASE_IDS:
            raise InvalidIncidentError("Unknown synthetic test case")
    if kind == "timeline_error":
        valid_range = params.get("valid_from", 340) > params.get("valid_to", 210)
    elif kind == "canon_conflict":
        valid_range = params.get("valid_from", 120) <= params.get("valid_to", 210)
    elif kind == "missing_source":
        valid_range = params.get("valid_from", 70) <= params.get("valid_to", 95)
    else:
        return
    if not valid_range:
        raise InvalidIncidentError(f"Invalid era range for {kind}")


class IncidentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: IncidentTypeLiteral
    start_day: int = Field(ge=0, le=MAX_DB_INTEGER)
    end_day: int = Field(ge=0, le=MAX_DB_INTEGER)
    params: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_range(self) -> IncidentCreate:
        if self.end_day < self.start_day:
            raise ValueError("end_day must be greater than or equal to start_day")
        validate_incident_params(self.type, self.params)
        return self


class IncidentAdminOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    incident_id: str
    world_id: str
    type: str
    start_day: int
    end_day: int
    params: dict[str, Any]
    cancelled: bool
    created_at: str


class IncidentsListResponse(BaseModel):
    world_id: str
    incidents: list[IncidentAdminOut]


class PlayerOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    segment: str
    country: str
    platform: str
    joined_day: int
    level: int
    xp: int
    tutorial_completed: bool
    guild_id: str | None


class PlayersResponse(BaseModel):
    world_id: str
    players: list[PlayerOut]
    next_after: str | None
    has_more: bool


class EventOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seq: int
    event_id: str
    event_type: str
    virtual_tick: int
    user_id: str | None
    game_version: str
    payload: dict[str, Any]


class EventsResponse(BaseModel):
    world_id: str
    events: list[EventOut]
    next_after_seq: int
    has_more: bool


class DailyMetricsResponse(BaseModel):
    world_id: str
    metrics: list[DailyMetricOut]


class HealthResponse(BaseModel):
    status: str
    db: str


# ---------------------------------------------------------------------------
# M2 Read Response Schemas
# ---------------------------------------------------------------------------


class ItemOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    name: str
    category: str
    rarity: str
    base_price_gold: int


class CharacterOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    character_id: str
    name: str
    rarity: str
    role: str
    element: str


class InventoryOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    asset_type: str
    asset_id: str
    quantity: int
    updated_day: int


class GachaTableOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gacha_id: str
    name: str
    cost_currency: str
    cost_amount: int
    rate_table: list[dict[str, Any]]
    active_from_day: int
    active_to_day: int | None


class QuestOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quest_id: str
    title: str
    quest_type: str
    reward_gold: int
    reward_gem: int
    reward_xp: int
    reward_item_id: str | None
    stage_id: str | None


class StageAttemptOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt_id: str
    day_index: int
    virtual_tick: int
    user_id: str
    stage_id: str
    chapter: int
    cleared: bool
    duration_seconds: int
    game_version: str


class ProductOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    name: str
    price_usd_cents: int
    gem_amount: int
    bonus_item_id: str | None
    is_active: bool


class PurchaseOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_id: str
    day_index: int
    virtual_tick: int
    user_id: str
    product_id: str
    price_usd_cents: int
    gem_granted: int
    status: str
    refunded_day: int | None
    game_version: str


class PatchOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patch_id: str
    game_version: str
    release_day: int
    virtual_tick: int
    title: str
    notes: str


class LiveOpsEventOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    liveops_id: str
    event_kind: str
    title: str
    start_day: int
    end_day: int
    start_tick: int
    reward_multiplier: float


class NoticeOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notice_id: str
    day_index: int
    category: str
    title: str
    body: str
    related_patch_id: str | None


class GuildOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    guild_id: str
    name: str
    leader_user_id: str
    created_day: int
    member_count: int


class ReportOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_id: str
    day_index: int
    virtual_tick: int
    reporter_user_id: str
    target_user_id: str
    reason_code: str
    summary: str


class TicketOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: str
    day_index: int
    virtual_tick: int
    user_id: str
    category: str
    status: str
    subject: str
    body: str
    game_version: str


class ReviewOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str
    day_index: int
    virtual_tick: int
    user_id: str
    platform: str
    rating: int
    title: str
    body: str
    game_version: str


class CursorListResponse(BaseModel):
    world_id: str
    items: list[Any]
    next_after: str | None
    has_more: bool


# ---------------------------------------------------------------------------
# M3 Lore Read Response Schemas
# ---------------------------------------------------------------------------


class CanonVersionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canon_version_id: str
    label: str
    game_version: str
    introduced_day: int
    is_active: bool


class LoreDocumentOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    canon_version_id: str
    title: str
    doc_type: str
    published_day: int
    game_version: str


class LorePassageOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passage_id: str
    document_id: str
    passage_index: int
    text: str


class EntityOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity_id: str
    entity_type: str
    name: str
    summary: str


class RelationOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    relation_id: str
    canon_version_id: str
    subject: str
    predicate: str
    object: str
    valid_from: int
    valid_to: int
    passage_id: str | None
    published_day: int


# ---------------------------------------------------------------------------
# M4 QA & Observability Read Response Schemas
# ---------------------------------------------------------------------------


class BuildOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    build_id: str
    game_version: str
    patch_id: str | None
    commit_sha: str
    built_day: int
    virtual_tick: int
    status: str


class TestCaseOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_case_id: str
    suite: str
    title: str
    target: str
    is_critical: bool


class TestRunOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_run_id: str
    day_index: int
    virtual_tick: int
    build_id: str
    test_case_id: str
    status: str
    duration_ms: int
    error_signature: str | None


class ApiRequestOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    day_index: int
    virtual_tick: int
    trace_id: str
    build_id: str
    user_id: str | None
    method: str
    route: str
    status_code: int
    latency_ms: int
    request_key: str


class SpanOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    span_id: str
    day_index: int
    trace_id: str
    parent_span_id: str | None
    build_id: str
    service: str
    operation: str
    start_tick: int
    duration_ms: int
    status: str


class LogEntryOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    log_id: str
    day_index: int
    virtual_tick: int
    trace_id: str
    span_id: str
    build_id: str
    level: str
    service: str
    message: str
    error_code: str | None


class ServiceIncidentOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service_incident_id: str
    opened_day: int
    resolved_day: int | None
    virtual_tick: int
    build_id: str
    severity: str
    status: str
    affected_route: str
    symptom_summary: str


class RecoveryActionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_id: str
    day_index: int
    virtual_tick: int
    service_incident_id: str
    build_id: str
    action_type: str
    target_version: str | None
    notes: str
