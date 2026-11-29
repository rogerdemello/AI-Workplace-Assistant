"""Persist RAG chunk embeddings at ingest

Revision ID: a9d41c7e2b58
Revises: c3e8b21f7a44
Create Date: 2026-11-28 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "a9d41c7e2b58"
down_revision = "c3e8b21f7a44"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_chunk_embeddings",
        sa.Column("chunk_id", sa.UUID(), sa.ForeignKey("document_chunks.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("dimensions", sa.Integer(), nullable=True),
        sa.Column("vector", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("document_chunk_embeddings")
