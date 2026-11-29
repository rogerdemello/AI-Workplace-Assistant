"""Bring pre-existing databases up to the full model schema.

Revision ID: f9a8b7c6d5e4
Revises: a9d41c7e2b58
Create Date: 2026-11-28

The original chain only ever created a handful of tables (its root revision
alters ``tickets`` without creating it); the rest of the schema used to come
from ``create_all``. Fresh databases are now built by ``alembic/env.py`` (full
schema, then stamped at head). This revision covers the other case: a database
that was built by ``create_all`` and then stamped. It idempotently

  * creates any model table that does not exist yet (e.g. survey_participations),
  * creates the foreign-key indexes the models declare but older databases lack.

Both steps look at the live database first, so running it twice, or on a
database that already has everything, is a no-op.
"""
from alembic import op
import sqlalchemy as sa

revision = "f9a8b7c6d5e4"
down_revision = "a9d41c7e2b58"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.database import Base
    import app.models  # noqa: F401 - register every model on Base.metadata

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)

    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            continue
        have = {ix["name"] for ix in inspector.get_indexes(table.name)}
        have_cols = {c["name"] for c in inspector.get_columns(table.name)}
        for index in table.indexes:
            if index.name in have:
                continue
            if not all(col.name in have_cols for col in index.columns):
                continue
            index.create(bind=bind)
            have.add(index.name)


def downgrade() -> None:
    # Additive and idempotent; dropping model tables on downgrade would destroy data.
    pass
