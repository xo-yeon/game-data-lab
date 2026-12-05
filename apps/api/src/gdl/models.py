"""M1 and M2 ORM models for Game Data Lab."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from gdl.db import Base

SeqType = BigInteger().with_variant(Integer, "sqlite")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# M1 Core Tables
# ---------------------------------------------------------------------------


class World(Base):
    __tablename__ = "worlds"

    world_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    epoch_start_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    next_day_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class Player(Base):
    __tablename__ = "players"

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    segment: Mapped[str] = mapped_column(String(40), nullable=False)
    country: Mapped[str] = mapped_column(String(8), nullable=False)
    platform: Mapped[str] = mapped_column(String(16), nullable=False)
    joined_day: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # M2 progression & guild membership
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    xp: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tutorial_completed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    guild_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Wallet(Base):
    __tablename__ = "wallets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_wallets_player",
        ),
    )

    world_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    currency: Mapped[str] = mapped_column(String(32), primary_key=True)
    balance: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)


class Day(Base):
    __tablename__ = "days"

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    day_index: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    event_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    config_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    generator_version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="m2-1.0"
    )


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("world_id", "event_id", name="uq_events_world_event_id"),
        ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_events_day",
        ),
        Index("ix_events_world_seq", "world_id", "seq"),
        Index("ix_events_world_day_tick", "world_id", "day_index", "virtual_tick"),
    )

    seq: Mapped[int] = mapped_column(SeqType, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        nullable=False,
    )
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    game_version: Mapped[str] = mapped_column(String(40), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class DailyMetric(Base):
    __tablename__ = "daily_metrics"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_daily_metrics_day",
        ),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    day_index: Mapped[int] = mapped_column(Integer, primary_key=True)
    dau: Mapped[int] = mapped_column(Integer, nullable=False)
    sessions: Mapped[int] = mapped_column(Integer, nullable=False)
    currency_supply: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency_sink: Mapped[int] = mapped_column(BigInteger, nullable=False)


class Incident(Base):
    """Admin-only injected ground-truth incidents. Never exposed on read APIs."""

    __tablename__ = "incidents"
    __table_args__ = (
        Index("ix_incidents_world_days", "world_id", "start_day", "end_day"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    incident_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    start_day: Mapped[int] = mapped_column(Integer, nullable=False)
    end_day: Mapped[int] = mapped_column(Integer, nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    cancelled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


# ---------------------------------------------------------------------------
# M2 Gameplay, Economy, LiveOps & Community Tables (15 tables)
# ---------------------------------------------------------------------------


class Item(Base):
    __tablename__ = "items"

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    item_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    rarity: Mapped[str] = mapped_column(String(16), nullable=False)
    base_price_gold: Mapped[int] = mapped_column(Integer, nullable=False)


class Character(Base):
    __tablename__ = "characters"

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    character_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    rarity: Mapped[str] = mapped_column(String(16), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    element: Mapped[str] = mapped_column(String(32), nullable=False)


class Inventory(Base):
    __tablename__ = "inventories"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_inventories_player",
        ),
        Index("ix_inventories_world_user", "world_id", "user_id"),
    )

    world_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    asset_type: Mapped[str] = mapped_column(String(16), primary_key=True)
    asset_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_day: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class GachaTable(Base):
    __tablename__ = "gacha_tables"

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    gacha_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    cost_currency: Mapped[str] = mapped_column(String(32), nullable=False, default="gem")
    cost_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    rate_table: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    active_from_day: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active_to_day: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Quest(Base):
    __tablename__ = "quests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "reward_item_id"],
            ["items.world_id", "items.item_id"],
            ondelete="SET NULL",
            name="fk_quests_reward_item",
        ),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    quest_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    quest_type: Mapped[str] = mapped_column(String(24), nullable=False)
    reward_gold: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reward_gem: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reward_xp: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reward_item_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stage_id: Mapped[str | None] = mapped_column(String(32), nullable=True)


class StageAttempt(Base):
    __tablename__ = "stage_attempts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_stage_attempts_player",
        ),
        ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_stage_attempts_day",
        ),
        Index("ix_stage_attempts_world_day", "world_id", "day_index"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    attempt_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stage_id: Mapped[str] = mapped_column(String(32), nullable=False)
    chapter: Mapped[int] = mapped_column(Integer, nullable=False)
    cleared: Mapped[bool] = mapped_column(Boolean, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    game_version: Mapped[str] = mapped_column(String(40), nullable=False)


class Product(Base):
    """Virtual store product catalog. Contains zero payment method/PII fields."""

    __tablename__ = "products"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "bonus_item_id"],
            ["items.world_id", "items.item_id"],
            ondelete="SET NULL",
            name="fk_products_bonus_item",
        ),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    product_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    price_usd_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    gem_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    bonus_item_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Purchase(Base):
    """Virtual purchase/refund ledger. Contains zero payment method/card fields."""

    __tablename__ = "purchases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_purchases_player",
        ),
        ForeignKeyConstraint(
            ["world_id", "product_id"],
            ["products.world_id", "products.product_id"],
            ondelete="CASCADE",
            name="fk_purchases_product",
        ),
        ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_purchases_day",
        ),
        Index("ix_purchases_world_day", "world_id", "day_index"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    purchase_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[str] = mapped_column(String(64), nullable=False)
    price_usd_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    gem_granted: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="completed")
    refunded_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    game_version: Mapped[str] = mapped_column(String(40), nullable=False)


class Patch(Base):
    __tablename__ = "patches"
    __table_args__ = (
        Index("ix_patches_world_day", "world_id", "release_day"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    patch_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    game_version: Mapped[str] = mapped_column(String(40), nullable=False)
    release_day: Mapped[int] = mapped_column(Integer, nullable=False)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False)


class LiveOpsEvent(Base):
    __tablename__ = "liveops_events"
    __table_args__ = (
        Index("ix_liveops_world_days", "world_id", "start_day", "end_day"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    liveops_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    start_day: Mapped[int] = mapped_column(Integer, nullable=False)
    end_day: Mapped[int] = mapped_column(Integer, nullable=False)
    start_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reward_multiplier: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)


class Notice(Base):
    __tablename__ = "notices"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "related_patch_id"],
            ["patches.world_id", "patches.patch_id"],
            ondelete="SET NULL",
            name="fk_notices_patch",
        ),
        Index("ix_notices_world_day", "world_id", "day_index"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    notice_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    related_patch_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Guild(Base):
    __tablename__ = "guilds"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "leader_user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_guilds_leader",
        ),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    guild_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    leader_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_day: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    member_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "reporter_user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_reports_reporter",
        ),
        ForeignKeyConstraint(
            ["world_id", "target_user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_reports_target",
        ),
        ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_reports_day",
        ),
        Index("ix_reports_world_day", "world_id", "day_index"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    report_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reporter_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    target_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(32), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_tickets_player",
        ),
        ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_tickets_day",
        ),
        Index("ix_tickets_world_day", "world_id", "day_index"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    ticket_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    subject: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    game_version: Mapped[str] = mapped_column(String(40), nullable=False)


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_reviews_player",
        ),
        ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_reviews_day",
        ),
        Index("ix_reviews_world_day", "world_id", "day_index"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    review_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    platform: Mapped[str] = mapped_column(String(16), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    game_version: Mapped[str] = mapped_column(String(40), nullable=False)


# ---------------------------------------------------------------------------
# M3 Lore / Worldbuilding Tables (5 tables)
# ---------------------------------------------------------------------------


class CanonVersion(Base):
    __tablename__ = "canon_versions"

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    canon_version_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    game_version: Mapped[str] = mapped_column(String(40), nullable=False)
    introduced_day: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class LoreDocument(Base):
    __tablename__ = "lore_documents"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "canon_version_id"],
            ["canon_versions.world_id", "canon_versions.canon_version_id"],
            ondelete="CASCADE",
            name="fk_lore_documents_canon",
        ),
        Index("ix_lore_documents_world_day", "world_id", "published_day"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    document_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    canon_version_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False)
    published_day: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    game_version: Mapped[str] = mapped_column(String(40), nullable=False)


class LorePassage(Base):
    __tablename__ = "lore_passages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "document_id"],
            ["lore_documents.world_id", "lore_documents.document_id"],
            ondelete="CASCADE",
            name="fk_lore_passages_document",
        ),
        Index("ix_lore_passages_world_doc", "world_id", "document_id"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    passage_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(64), nullable=False)
    passage_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)


class Entity(Base):
    """Lore entities sharing exact IDs with M2 characters (CHR-*) and items (ITM-*)."""

    __tablename__ = "entities"
    __table_args__ = (
        Index("ix_entities_world_type", "world_id", "entity_type"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    entity_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)


class Relation(Base):
    __tablename__ = "relations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "canon_version_id"],
            ["canon_versions.world_id", "canon_versions.canon_version_id"],
            ondelete="CASCADE",
            name="fk_relations_canon",
        ),
        ForeignKeyConstraint(
            ["world_id", "subject"],
            ["entities.world_id", "entities.entity_id"],
            ondelete="CASCADE",
            name="fk_relations_subject",
        ),
        ForeignKeyConstraint(
            ["world_id", "object"],
            ["entities.world_id", "entities.entity_id"],
            ondelete="CASCADE",
            name="fk_relations_object",
        ),
        ForeignKeyConstraint(
            ["world_id", "passage_id"],
            ["lore_passages.world_id", "lore_passages.passage_id"],
            name="fk_relations_passage",
        ),
        Index(
            "ix_relations_world_canon_subj_pred",
            "world_id",
            "canon_version_id",
            "subject",
            "predicate",
        ),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    relation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    canon_version_id: Mapped[str] = mapped_column(String(64), nullable=False)
    subject: Mapped[str] = mapped_column(String(64), nullable=False)
    predicate: Mapped[str] = mapped_column(String(64), nullable=False)
    object: Mapped[str] = mapped_column(String(64), nullable=False)
    valid_from: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_to: Mapped[int] = mapped_column(Integer, nullable=False)
    passage_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    published_day: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


# ---------------------------------------------------------------------------
# M4 Quality, Observability & Service Incident Tables (8 tables)
# ---------------------------------------------------------------------------


class Build(Base):
    __tablename__ = "builds"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "patch_id"],
            ["patches.world_id", "patches.patch_id"],
            ondelete="SET NULL",
            name="fk_builds_patch",
        ),
        Index("ix_builds_world_day", "world_id", "built_day"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    build_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    game_version: Mapped[str] = mapped_column(String(40), nullable=False)
    patch_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    built_day: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="released")


class TestCase(Base):
    __tablename__ = "test_cases"

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    test_case_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    suite: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    target: Mapped[str] = mapped_column(String(120), nullable=False)
    is_critical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class TestRun(Base):
    __tablename__ = "test_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_test_runs_day",
        ),
        ForeignKeyConstraint(
            ["world_id", "build_id"],
            ["builds.world_id", "builds.build_id"],
            ondelete="CASCADE",
            name="fk_test_runs_build",
        ),
        ForeignKeyConstraint(
            ["world_id", "test_case_id"],
            ["test_cases.world_id", "test_cases.test_case_id"],
            ondelete="CASCADE",
            name="fk_test_runs_case",
        ),
        Index("ix_test_runs_world_build", "world_id", "build_id"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    test_run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    build_id: Mapped[str] = mapped_column(String(64), nullable=False)
    test_case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    error_signature: Mapped[str | None] = mapped_column(String(160), nullable=True)


class ApiRequest(Base):
    __tablename__ = "api_requests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_api_requests_day",
        ),
        ForeignKeyConstraint(
            ["world_id", "build_id"],
            ["builds.world_id", "builds.build_id"],
            ondelete="CASCADE",
            name="fk_api_requests_build",
        ),
        Index("ix_api_requests_world_trace", "world_id", "trace_id"),
        Index("ix_api_requests_world_day", "world_id", "day_index"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    request_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    build_id: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    method: Mapped[str] = mapped_column(String(12), nullable=False)
    route: Mapped[str] = mapped_column(String(120), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    request_key: Mapped[str] = mapped_column(String(64), nullable=False)


class Span(Base):
    __tablename__ = "spans"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_spans_day",
        ),
        ForeignKeyConstraint(
            ["world_id", "build_id"],
            ["builds.world_id", "builds.build_id"],
            ondelete="CASCADE",
            name="fk_spans_build",
        ),
        Index("ix_spans_world_trace", "world_id", "trace_id"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    span_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    parent_span_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    build_id: Mapped[str] = mapped_column(String(64), nullable=False)
    service: Mapped[str] = mapped_column(String(40), nullable=False)
    operation: Mapped[str] = mapped_column(String(120), nullable=False)
    start_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)


class LogEntry(Base):
    __tablename__ = "logs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_logs_day",
        ),
        ForeignKeyConstraint(
            ["world_id", "span_id"],
            ["spans.world_id", "spans.span_id"],
            ondelete="CASCADE",
            name="fk_logs_span",
        ),
        ForeignKeyConstraint(
            ["world_id", "build_id"],
            ["builds.world_id", "builds.build_id"],
            ondelete="CASCADE",
            name="fk_logs_build",
        ),
        Index("ix_logs_world_trace", "world_id", "trace_id"),
        Index("ix_logs_world_level", "world_id", "level"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    log_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    span_id: Mapped[str] = mapped_column(String(64), nullable=False)
    build_id: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False)
    service: Mapped[str] = mapped_column(String(40), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)


class ServiceIncident(Base):
    """Observable service incident tickets. Strictly separated from admin-only ground-truth incidents."""

    __tablename__ = "service_incidents"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "opened_day"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_service_incidents_day",
        ),
        ForeignKeyConstraint(
            ["world_id", "build_id"],
            ["builds.world_id", "builds.build_id"],
            ondelete="CASCADE",
            name="fk_service_incidents_build",
        ),
        Index("ix_service_incidents_world_day", "world_id", "opened_day"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    service_incident_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    opened_day: Mapped[int] = mapped_column(Integer, nullable=False)
    resolved_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    build_id: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    affected_route: Mapped[str] = mapped_column(String(120), nullable=False)
    symptom_summary: Mapped[str] = mapped_column(Text, nullable=False)


class RecoveryAction(Base):
    __tablename__ = "recovery_actions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_recovery_actions_day",
        ),
        ForeignKeyConstraint(
            ["world_id", "service_incident_id"],
            ["service_incidents.world_id", "service_incidents.service_incident_id"],
            ondelete="CASCADE",
            name="fk_recovery_actions_incident",
        ),
        ForeignKeyConstraint(
            ["world_id", "build_id"],
            ["builds.world_id", "builds.build_id"],
            ondelete="CASCADE",
            name="fk_recovery_actions_build",
        ),
        Index("ix_recovery_actions_world_inc", "world_id", "service_incident_id"),
    )

    world_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("worlds.world_id", ondelete="CASCADE"),
        primary_key=True,
    )
    action_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    virtual_tick: Mapped[int] = mapped_column(BigInteger, nullable=False)
    service_incident_id: Mapped[str] = mapped_column(String(64), nullable=False)
    build_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action_type: Mapped[str] = mapped_column(String(24), nullable=False)
    target_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
