"""Retain cancelled incident records and their identifiers."""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0006_incident_cancellation"
down_revision: str | Sequence[str] | None = "0005_lore_passage_integrity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("incidents", sa.Column(
        "cancelled", sa.Boolean(), nullable=False, server_default=sa.false(),
    ))


def downgrade() -> None:
    op.drop_column("incidents", "cancelled")
