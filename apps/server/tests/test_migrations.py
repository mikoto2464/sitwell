from __future__ import annotations

from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect

from sitwell_server.db import make_engine
from sitwell_server.migrations import upgrade
from sitwell_server.models import Base


def test_alembic_upgrade_matches_models(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    upgrade(url)
    engine = make_engine(url)
    try:
        with engine.connect() as conn:
            assert set(Base.metadata.tables) <= set(inspect(conn).get_table_names())
            diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
            assert diff == []
    finally:
        engine.dispose()


def test_sqlite_parent_directory_is_created(tmp_path):
    """A fresh clone has no ./data/; migrate must not fail with 'unable to open database file'."""
    from sitwell_server.migrations import upgrade

    db = tmp_path / "missing" / "nested" / "server.db"
    upgrade(f"sqlite:///{db}")
    assert db.is_file()
