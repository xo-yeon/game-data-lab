"""M2 gameplay, items/gacha, monetization, liveops, and community tables.

Revision ID: 0002_m2_gameplay
Revises: 0001_m1_core
Create Date: 2026-12-05
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0002_m2_gameplay"
down_revision: str | Sequence[str] | None = "0001_m1_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("players") as batch_op:
        batch_op.add_column(
            sa.Column("level", sa.Integer(), nullable=False, server_default="1")
        )
        batch_op.add_column(
            sa.Column("xp", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column(
                "tutorial_completed",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(sa.Column("guild_id", sa.String(length=64), nullable=True))

    op.create_table(
        "items",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("item_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("rarity", sa.String(length=16), nullable=False),
        sa.Column("base_price_gold", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("world_id", "item_id"),
    )

    op.create_table(
        "characters",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("character_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("rarity", sa.String(length=16), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("element", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("world_id", "character_id"),
    )

    op.create_table(
        "inventories",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("asset_type", sa.String(length=16), nullable=False),
        sa.Column("asset_id", sa.String(length=64), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_day", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(
            ["world_id", "user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_inventories_player",
        ),
        sa.PrimaryKeyConstraint("world_id", "user_id", "asset_type", "asset_id"),
    )
    op.create_index("ix_inventories_world_user", "inventories", ["world_id", "user_id"])

    op.create_table(
        "gacha_tables",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("gacha_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("cost_currency", sa.String(length=32), nullable=False, server_default="gem"),
        sa.Column("cost_amount", sa.Integer(), nullable=False),
        sa.Column("rate_table", sa.JSON(), nullable=False),
        sa.Column("active_from_day", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("active_to_day", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("world_id", "gacha_id"),
    )

    op.create_table(
        "quests",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("quest_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("quest_type", sa.String(length=24), nullable=False),
        sa.Column("reward_gold", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reward_gem", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reward_xp", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reward_item_id", sa.String(length=64), nullable=True),
        sa.Column("stage_id", sa.String(length=32), nullable=True),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "reward_item_id"],
            ["items.world_id", "items.item_id"],
            ondelete="SET NULL",
            name="fk_quests_reward_item",
        ),
        sa.PrimaryKeyConstraint("world_id", "quest_id"),
    )

    op.create_table(
        "stage_attempts",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("attempt_id", sa.String(length=64), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("stage_id", sa.String(length=32), nullable=False),
        sa.Column("chapter", sa.Integer(), nullable=False),
        sa.Column("cleared", sa.Boolean(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("game_version", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_stage_attempts_player",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_stage_attempts_day",
        ),
        sa.PrimaryKeyConstraint("world_id", "attempt_id"),
    )
    op.create_index("ix_stage_attempts_world_day", "stage_attempts", ["world_id", "day_index"])

    op.create_table(
        "products",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("product_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("price_usd_cents", sa.Integer(), nullable=False),
        sa.Column("gem_amount", sa.Integer(), nullable=False),
        sa.Column("bonus_item_id", sa.String(length=64), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "bonus_item_id"],
            ["items.world_id", "items.item_id"],
            ondelete="SET NULL",
            name="fk_products_bonus_item",
        ),
        sa.PrimaryKeyConstraint("world_id", "product_id"),
    )

    op.create_table(
        "purchases",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("purchase_id", sa.String(length=64), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("product_id", sa.String(length=64), nullable=False),
        sa.Column("price_usd_cents", sa.Integer(), nullable=False),
        sa.Column("gem_granted", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="completed"),
        sa.Column("refunded_day", sa.Integer(), nullable=True),
        sa.Column("game_version", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_purchases_player",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "product_id"],
            ["products.world_id", "products.product_id"],
            ondelete="CASCADE",
            name="fk_purchases_product",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_purchases_day",
        ),
        sa.PrimaryKeyConstraint("world_id", "purchase_id"),
    )
    op.create_index("ix_purchases_world_day", "purchases", ["world_id", "day_index"])

    op.create_table(
        "patches",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("patch_id", sa.String(length=64), nullable=False),
        sa.Column("game_version", sa.String(length=40), nullable=False),
        sa.Column("release_day", sa.Integer(), nullable=False),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("world_id", "patch_id"),
    )
    op.create_index("ix_patches_world_day", "patches", ["world_id", "release_day"])

    op.create_table(
        "liveops_events",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("liveops_id", sa.String(length=64), nullable=False),
        sa.Column("event_kind", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("start_day", sa.Integer(), nullable=False),
        sa.Column("end_day", sa.Integer(), nullable=False),
        sa.Column("start_tick", sa.BigInteger(), nullable=False),
        sa.Column("reward_multiplier", sa.Float(), nullable=False, server_default="1.0"),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("world_id", "liveops_id"),
    )
    op.create_index(
        "ix_liveops_world_days", "liveops_events", ["world_id", "start_day", "end_day"]
    )

    op.create_table(
        "notices",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("notice_id", sa.String(length=64), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("related_patch_id", sa.String(length=64), nullable=True),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "related_patch_id"],
            ["patches.world_id", "patches.patch_id"],
            ondelete="SET NULL",
            name="fk_notices_patch",
        ),
        sa.PrimaryKeyConstraint("world_id", "notice_id"),
    )
    op.create_index("ix_notices_world_day", "notices", ["world_id", "day_index"])

    op.create_table(
        "guilds",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("guild_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("leader_user_id", sa.String(length=64), nullable=False),
        sa.Column("created_day", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("member_count", sa.Integer(), nullable=False, server_default="1"),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "leader_user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_guilds_leader",
        ),
        sa.PrimaryKeyConstraint("world_id", "guild_id"),
    )

    op.create_table(
        "reports",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("report_id", sa.String(length=64), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False),
        sa.Column("reporter_user_id", sa.String(length=64), nullable=False),
        sa.Column("target_user_id", sa.String(length=64), nullable=False),
        sa.Column("reason_code", sa.String(length=32), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "reporter_user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_reports_reporter",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "target_user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_reports_target",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_reports_day",
        ),
        sa.PrimaryKeyConstraint("world_id", "report_id"),
    )
    op.create_index("ix_reports_world_day", "reports", ["world_id", "day_index"])

    op.create_table(
        "tickets",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("ticket_id", sa.String(length=64), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="open"),
        sa.Column("subject", sa.String(length=160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("game_version", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_tickets_player",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_tickets_day",
        ),
        sa.PrimaryKeyConstraint("world_id", "ticket_id"),
    )
    op.create_index("ix_tickets_world_day", "tickets", ["world_id", "day_index"])

    op.create_table(
        "reviews",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("review_id", sa.String(length=64), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("platform", sa.String(length=16), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("game_version", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "user_id"],
            ["players.world_id", "players.user_id"],
            ondelete="CASCADE",
            name="fk_reviews_player",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_reviews_day",
        ),
        sa.PrimaryKeyConstraint("world_id", "review_id"),
    )
    op.create_index("ix_reviews_world_day", "reviews", ["world_id", "day_index"])


def downgrade() -> None:
    op.drop_index("ix_reviews_world_day", table_name="reviews")
    op.drop_table("reviews")
    op.drop_index("ix_tickets_world_day", table_name="tickets")
    op.drop_table("tickets")
    op.drop_index("ix_reports_world_day", table_name="reports")
    op.drop_table("reports")
    op.drop_table("guilds")
    op.drop_index("ix_notices_world_day", table_name="notices")
    op.drop_table("notices")
    op.drop_index("ix_liveops_world_days", table_name="liveops_events")
    op.drop_table("liveops_events")
    op.drop_index("ix_patches_world_day", table_name="patches")
    op.drop_table("patches")
    op.drop_index("ix_purchases_world_day", table_name="purchases")
    op.drop_table("purchases")
    op.drop_table("products")
    op.drop_index("ix_stage_attempts_world_day", table_name="stage_attempts")
    op.drop_table("stage_attempts")
    op.drop_table("quests")
    op.drop_table("gacha_tables")
    op.drop_index("ix_inventories_world_user", table_name="inventories")
    op.drop_table("inventories")
    op.drop_table("characters")
    op.drop_table("items")

    with op.batch_alter_table("players") as batch_op:
        batch_op.drop_column("guild_id")
        batch_op.drop_column("tutorial_completed")
        batch_op.drop_column("xp")
        batch_op.drop_column("level")
