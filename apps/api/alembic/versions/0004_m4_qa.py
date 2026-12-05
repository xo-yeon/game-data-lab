"""M4 QA, observability, and service incident tables.

Revision ID: 0004_m4_qa
Revises: 0003_m3_lore
Create Date: 2026-12-05
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0004_m4_qa"
down_revision: str | Sequence[str] | None = "0003_m3_lore"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "builds",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("build_id", sa.String(length=64), nullable=False),
        sa.Column("game_version", sa.String(length=40), nullable=False),
        sa.Column("patch_id", sa.String(length=64), nullable=True),
        sa.Column("commit_sha", sa.String(length=40), nullable=False),
        sa.Column("built_day", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="released"),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "patch_id"],
            ["patches.world_id", "patches.patch_id"],
            ondelete="SET NULL",
            name="fk_builds_patch",
        ),
        sa.PrimaryKeyConstraint("world_id", "build_id"),
    )
    op.create_index("ix_builds_world_day", "builds", ["world_id", "built_day"])

    op.create_table(
        "test_cases",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("test_case_id", sa.String(length=64), nullable=False),
        sa.Column("suite", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("target", sa.String(length=120), nullable=False),
        sa.Column("is_critical", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("world_id", "test_case_id"),
    )

    op.create_table(
        "test_runs",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("test_run_id", sa.String(length=64), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False),
        sa.Column("build_id", sa.String(length=64), nullable=False),
        sa.Column("test_case_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("error_signature", sa.String(length=160), nullable=True),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_test_runs_day",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "build_id"],
            ["builds.world_id", "builds.build_id"],
            ondelete="CASCADE",
            name="fk_test_runs_build",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "test_case_id"],
            ["test_cases.world_id", "test_cases.test_case_id"],
            ondelete="CASCADE",
            name="fk_test_runs_case",
        ),
        sa.PrimaryKeyConstraint("world_id", "test_run_id"),
    )
    op.create_index("ix_test_runs_world_build", "test_runs", ["world_id", "build_id"])

    op.create_table(
        "api_requests",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False),
        sa.Column("trace_id", sa.String(length=64), nullable=False),
        sa.Column("build_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=True),
        sa.Column("method", sa.String(length=12), nullable=False),
        sa.Column("route", sa.String(length=120), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("request_key", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_api_requests_day",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "build_id"],
            ["builds.world_id", "builds.build_id"],
            ondelete="CASCADE",
            name="fk_api_requests_build",
        ),
        sa.PrimaryKeyConstraint("world_id", "request_id"),
    )
    op.create_index("ix_api_requests_world_trace", "api_requests", ["world_id", "trace_id"])
    op.create_index("ix_api_requests_world_day", "api_requests", ["world_id", "day_index"])

    op.create_table(
        "spans",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("span_id", sa.String(length=64), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("trace_id", sa.String(length=64), nullable=False),
        sa.Column("parent_span_id", sa.String(length=64), nullable=True),
        sa.Column("build_id", sa.String(length=64), nullable=False),
        sa.Column("service", sa.String(length=40), nullable=False),
        sa.Column("operation", sa.String(length=120), nullable=False),
        sa.Column("start_tick", sa.BigInteger(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_spans_day",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "build_id"],
            ["builds.world_id", "builds.build_id"],
            ondelete="CASCADE",
            name="fk_spans_build",
        ),
        sa.PrimaryKeyConstraint("world_id", "span_id"),
    )
    op.create_index("ix_spans_world_trace", "spans", ["world_id", "trace_id"])

    op.create_table(
        "logs",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("log_id", sa.String(length=64), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False),
        sa.Column("trace_id", sa.String(length=64), nullable=False),
        sa.Column("span_id", sa.String(length=64), nullable=False),
        sa.Column("build_id", sa.String(length=64), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column("service", sa.String(length=40), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_logs_day",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "span_id"],
            ["spans.world_id", "spans.span_id"],
            ondelete="CASCADE",
            name="fk_logs_span",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "build_id"],
            ["builds.world_id", "builds.build_id"],
            ondelete="CASCADE",
            name="fk_logs_build",
        ),
        sa.PrimaryKeyConstraint("world_id", "log_id"),
    )
    op.create_index("ix_logs_world_trace", "logs", ["world_id", "trace_id"])
    op.create_index("ix_logs_world_level", "logs", ["world_id", "level"])

    op.create_table(
        "service_incidents",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("service_incident_id", sa.String(length=64), nullable=False),
        sa.Column("opened_day", sa.Integer(), nullable=False),
        sa.Column("resolved_day", sa.Integer(), nullable=True),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False),
        sa.Column("build_id", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("affected_route", sa.String(length=120), nullable=False),
        sa.Column("symptom_summary", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "opened_day"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_service_incidents_day",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "build_id"],
            ["builds.world_id", "builds.build_id"],
            ondelete="CASCADE",
            name="fk_service_incidents_build",
        ),
        sa.PrimaryKeyConstraint("world_id", "service_incident_id"),
    )
    op.create_index(
        "ix_service_incidents_world_day",
        "service_incidents",
        ["world_id", "opened_day"],
    )

    op.create_table(
        "recovery_actions",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("action_id", sa.String(length=64), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("virtual_tick", sa.BigInteger(), nullable=False),
        sa.Column("service_incident_id", sa.String(length=64), nullable=False),
        sa.Column("build_id", sa.String(length=64), nullable=False),
        sa.Column("action_type", sa.String(length=24), nullable=False),
        sa.Column("target_version", sa.String(length=40), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "day_index"],
            ["days.world_id", "days.day_index"],
            ondelete="CASCADE",
            name="fk_recovery_actions_day",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "service_incident_id"],
            ["service_incidents.world_id", "service_incidents.service_incident_id"],
            ondelete="CASCADE",
            name="fk_recovery_actions_incident",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "build_id"],
            ["builds.world_id", "builds.build_id"],
            ondelete="CASCADE",
            name="fk_recovery_actions_build",
        ),
        sa.PrimaryKeyConstraint("world_id", "action_id"),
    )
    op.create_index(
        "ix_recovery_actions_world_inc",
        "recovery_actions",
        ["world_id", "service_incident_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_recovery_actions_world_inc", table_name="recovery_actions")
    op.drop_table("recovery_actions")
    op.drop_index("ix_service_incidents_world_day", table_name="service_incidents")
    op.drop_table("service_incidents")
    op.drop_index("ix_logs_world_level", table_name="logs")
    op.drop_index("ix_logs_world_trace", table_name="logs")
    op.drop_table("logs")
    op.drop_index("ix_spans_world_trace", table_name="spans")
    op.drop_table("spans")
    op.drop_index("ix_api_requests_world_day", table_name="api_requests")
    op.drop_index("ix_api_requests_world_trace", table_name="api_requests")
    op.drop_table("api_requests")
    op.drop_index("ix_test_runs_world_build", table_name="test_runs")
    op.drop_table("test_runs")
    op.drop_table("test_cases")
    op.drop_index("ix_builds_world_day", table_name="builds")
    op.drop_table("builds")
