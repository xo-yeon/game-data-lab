"""M3 lore tables: canon_versions, lore_documents, lore_passages, entities, relations.

Revision ID: 0003_m3_lore
Revises: 0002_m2_gameplay
Create Date: 2026-12-05
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0003_m3_lore"
down_revision: str | Sequence[str] | None = "0002_m2_gameplay"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "canon_versions",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("canon_version_id", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("game_version", sa.String(length=40), nullable=False),
        sa.Column("introduced_day", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("world_id", "canon_version_id"),
    )

    op.create_table(
        "lore_documents",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("document_id", sa.String(length=64), nullable=False),
        sa.Column("canon_version_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("doc_type", sa.String(length=32), nullable=False),
        sa.Column("published_day", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("game_version", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "canon_version_id"],
            ["canon_versions.world_id", "canon_versions.canon_version_id"],
            ondelete="CASCADE",
            name="fk_lore_documents_canon",
        ),
        sa.PrimaryKeyConstraint("world_id", "document_id"),
    )
    op.create_index(
        "ix_lore_documents_world_day", "lore_documents", ["world_id", "published_day"]
    )

    op.create_table(
        "lore_passages",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("passage_id", sa.String(length=64), nullable=False),
        sa.Column("document_id", sa.String(length=64), nullable=False),
        sa.Column("passage_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "document_id"],
            ["lore_documents.world_id", "lore_documents.document_id"],
            ondelete="CASCADE",
            name="fk_lore_passages_document",
        ),
        sa.PrimaryKeyConstraint("world_id", "passage_id"),
    )
    op.create_index(
        "ix_lore_passages_world_doc", "lore_passages", ["world_id", "document_id"]
    )

    op.create_table(
        "entities",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("world_id", "entity_id"),
    )
    op.create_index("ix_entities_world_type", "entities", ["world_id", "entity_type"])

    op.create_table(
        "relations",
        sa.Column("world_id", sa.String(length=32), nullable=False),
        sa.Column("relation_id", sa.String(length=64), nullable=False),
        sa.Column("canon_version_id", sa.String(length=64), nullable=False),
        sa.Column("subject", sa.String(length=64), nullable=False),
        sa.Column("predicate", sa.String(length=64), nullable=False),
        sa.Column("object", sa.String(length=64), nullable=False),
        sa.Column("valid_from", sa.Integer(), nullable=False),
        sa.Column("valid_to", sa.Integer(), nullable=False),
        sa.Column("passage_id", sa.String(length=64), nullable=True),
        sa.Column("published_day", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["world_id"], ["worlds.world_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["world_id", "canon_version_id"],
            ["canon_versions.world_id", "canon_versions.canon_version_id"],
            ondelete="CASCADE",
            name="fk_relations_canon",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "subject"],
            ["entities.world_id", "entities.entity_id"],
            ondelete="CASCADE",
            name="fk_relations_subject",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "object"],
            ["entities.world_id", "entities.entity_id"],
            ondelete="CASCADE",
            name="fk_relations_object",
        ),
        sa.ForeignKeyConstraint(
            ["world_id", "passage_id"],
            ["lore_passages.world_id", "lore_passages.passage_id"],
            ondelete="SET NULL",
            name="fk_relations_passage",
        ),
        sa.PrimaryKeyConstraint("world_id", "relation_id"),
    )
    op.create_index(
        "ix_relations_world_canon_subj_pred",
        "relations",
        ["world_id", "canon_version_id", "subject", "predicate"],
    )


def downgrade() -> None:
    op.drop_index("ix_relations_world_canon_subj_pred", table_name="relations")
    op.drop_table("relations")
    op.drop_index("ix_entities_world_type", table_name="entities")
    op.drop_table("entities")
    op.drop_index("ix_lore_passages_world_doc", table_name="lore_passages")
    op.drop_table("lore_passages")
    op.drop_index("ix_lore_documents_world_day", table_name="lore_documents")
    op.drop_table("lore_documents")
    op.drop_table("canon_versions")
