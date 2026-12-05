"""M1 core tables: worlds, players, wallets, days, events, daily_metrics, incidents.

Revision ID: 0001_m1_core
Revises:
Create Date: 2026-12-05
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0001_m1_core"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SeqType = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "worlds",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("epoch_start_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_day_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("world_id"),
    )

    op.create_table(
        "players",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("segment", sa.String(length=40), nullable=False),
        sa.Column("country", sa.String(length=8), nullable=False),
        sa.Column("platform", sa.String(length=16), nullable=False),
        sa.Column("joined_day", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("world_id", "user_id"),
    )

    op.create_table(
        "wallets",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("currency", sa.String(length=32), nullable=False),
        sa.Column("balance", sa.BigInteger(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(
            ["world_id", "user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_wallets_player",
        ),
        sa.PrimaryKeyConstraint("world_id", "user_id", "currency"),
    )

    op.create_table(
        "days",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="completed"),
        sa.Column("event_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("config_snapshot", sa.JSON(), nullable=False),
        sa.Column("generator_version", sa.String(length=32), nullable=False, server_default="m1-1.0"),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("world_id", "day_index"),
    )

    op.create_table(
        "events",
        sa.Column("seq", SeqType, autoincrement=True, nullable=False),
        sa.Column("event_id", sa.String(length=64), nullable=False),
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("game_version", sa.String(length=40), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_events_day",
        ),
        sa.PrimaryKeyConstraint("seq"),
        sa.UniqueConstraint("world_id", "event_id", name="uq_events_world_event_id"),
    )
    op.create_index("ix_events_world_seq", "events", ["world_id", "seq"])
    op.create_index(
        "ix_events_world_day_tick", "events", ["world_id", "day_index", "virtual_tick"]
    )

    op.create_table(
        "daily_metrics",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("dau", sa.Integer(), nullable=False),
        sa.Column("sessions", sa.Integer(), nullable=False),
        sa.Column("currency_supply", sa.BigInteger(), nullable=False),
        sa.Column("currency_sink", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_daily_metrics_day",
        ),
        sa.PrimaryKeyConstraint("world_id", "day_index"),
    )

    op.create_table(
        "incidents",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("incident_id", sa.String(length=64), nullable=False),
        sa.Column("type", sa.String(length=64), nullable=False),
        sa.Column("start_day", sa.Integer(), nullable=False),
        sa.Column("end_day", sa.Integer(), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("world_id", "incident_id"),
    )
    op.create_index(
        "ix_incidents_world_days", "incidents", ["world_id", "start_day", "end_day"]
    )


def downgrade() -> None:
    op.drop_index("ix_incidents_world_days", table_name="incidents")
    op.drop_table("incidents")
    op.drop_table("daily_metrics")
    op.drop_index("ix_events_world_day_tick", table_name="events")
    op.drop_index("ix_events_world_seq", table_name="events")
    op.drop_table("events")
    op.drop_table("days")
    op.drop_table("wallets")
    op.drop_table("players")
    op.drop_table("worlds")
