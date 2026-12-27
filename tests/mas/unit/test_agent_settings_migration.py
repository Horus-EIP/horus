from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import Column, Integer, MetaData, Table, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

ALEMBIC_DIR = Path(__file__).resolve().parents[3] / "src" / "services" / "mas" / "db" / "alembic"
REVISION = "a6b2d8e4f901"


def _load_migration():
    (path,) = (ALEMBIC_DIR / "versions").glob(f"{REVISION}_*.py")
    spec = importlib.util.spec_from_file_location(f"migration_{REVISION}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def database():
    engine = create_engine("sqlite://")
    metadata = MetaData()
    users = Table("users", metadata, Column("id", Integer, primary_key=True))
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")
        conn.execute(users.insert(), [{"id": 1}, {"id": 2}])
    yield engine
    engine.dispose()


def _run(engine, step):
    with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
        step()


def test_agent_settings_migration_follows_previous_head():
    script = ScriptDirectory(str(ALEMBIC_DIR))

    assert script.get_revision(REVISION).down_revision == "c5d8e1f3a7b9"
    assert script.get_heads() == [REVISION]


def test_upgrade_creates_default_settings_for_existing_users(database):
    _run(database, _load_migration().upgrade)

    with database.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT user_id, enabled, allowed_sources, schedule_time, timezone, quiet_hours, tone "
                "FROM agent_settings ORDER BY user_id"
            )
        ).all()

    assert rows == [
        (1, 0, "[]", "09:00:00", "UTC", None, "detailed"),
        (2, 0, "[]", "09:00:00", "UTC", None, "detailed"),
    ]


def test_upgrade_enforces_one_row_per_user_and_cascades_deletion(database):
    _run(database, _load_migration().upgrade)

    with pytest.raises(IntegrityError), database.begin() as conn:
        conn.execute(text("INSERT INTO agent_settings (user_id, tone) VALUES (1, 'short')"))
    with pytest.raises(IntegrityError), database.begin() as conn:
        conn.execute(text("INSERT INTO agent_settings (user_id, tone) VALUES (999, 'short')"))
    with database.begin() as conn:
        conn.execute(text("DELETE FROM users WHERE id = 1"))
        assert conn.execute(text("SELECT user_id FROM agent_settings")).scalars().all() == [2]


def test_downgrade_removes_settings_without_removing_users(database):
    migration = _load_migration()
    _run(database, migration.upgrade)

    _run(database, migration.downgrade)

    assert not inspect(database).has_table("agent_settings")
    with database.connect() as conn:
        assert conn.execute(text("SELECT id FROM users ORDER BY id")).scalars().all() == [1, 2]
