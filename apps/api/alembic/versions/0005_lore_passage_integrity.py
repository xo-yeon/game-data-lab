"""Keep a referenced lore passage as long as its claim exists."""

from collections.abc import Sequence

from alembic import op

revision: str = "0005_lore_passage_integrity"
down_revision: str | Sequence[str] | None = "0004_m4_qa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _replace_passage_constraint(ondelete: str | None) -> None:
    with op.batch_alter_table("relations") as batch:
        batch.drop_constraint("fk_relations_passage", type_="foreignkey")
        batch.create_foreign_key(
            "fk_relations_passage",
            "lore_passages",
            ["world_id", "passage_id"],
            ["world_id", "passage_id"],
            ondelete=ondelete,
        )


def upgrade() -> None:
    _replace_passage_constraint(None)


def downgrade() -> None:
    _replace_passage_constraint("SET NULL")
