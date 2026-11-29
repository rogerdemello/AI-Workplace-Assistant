"""Audit P0-17: `alembic upgrade head` builds the full schema and matches the models."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("alembic")

BACKEND = Path(__file__).resolve().parent.parent


def _alembic(db_path, *args):
    env = dict(os.environ, DATABASE_URL=f"sqlite:///{db_path.as_posix()}")
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND, env=env, capture_output=True, text=True, timeout=300,
    )


def test_fresh_database_upgrade_matches_models_and_has_no_drift(tmp_path):
    import sqlalchemy as sa
    from app.database import Base
    import app.models  # noqa: F401

    db = tmp_path / "fresh.db"
    r = _alembic(db, "upgrade", "head")
    assert r.returncode == 0, r.stderr[-2000:]
    names = set(sa.inspect(sa.create_engine(f"sqlite:///{db.as_posix()}")).get_table_names())
    assert names - {"alembic_version"} == set(Base.metadata.tables), (
        set(Base.metadata.tables) ^ (names - {"alembic_version"})
    )
    r = _alembic(db, "check")
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    # idempotent
    assert _alembic(db, "upgrade", "head").returncode == 0


def test_legacy_stamped_database_is_synced(tmp_path):
    import sqlalchemy as sa
    from app.database import Base
    import app.models  # noqa: F401

    db = tmp_path / "legacy.db"
    engine = sa.create_engine(f"sqlite:///{db.as_posix()}")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(sa.text("DROP TABLE survey_participations"))
        conn.execute(sa.text("DROP INDEX ix_users_manager_id"))
    engine.dispose()
    assert _alembic(db, "stamp", "a9d41c7e2b58").returncode == 0
    r = _alembic(db, "upgrade", "head")
    assert r.returncode == 0, r.stderr[-2000:]
    insp = sa.inspect(sa.create_engine(f"sqlite:///{db.as_posix()}"))
    assert "survey_participations" in insp.get_table_names()
    assert "ix_users_manager_id" in {i["name"] for i in insp.get_indexes("users")}
