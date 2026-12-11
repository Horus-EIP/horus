"""Migration b4e2c7a9d1f3: who approved a finished task's answer, and when (issue #142)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import Column, MetaData, String, Table, create_engine, inspect, text

ALEMBIC_DIR = Path(__file__).resolve().parents[3] / "src" / "services" / "mas" / "db" / "alembic"
REVISION = "b4e2c7a9d1f3"
PREVIOUS_HEAD = "a13c9e4b6d02"


def _load_migration():
    (path,) = (ALEMBIC_DIR / "versions").glob(f"{REVISION}_*.py")
    spec = importlib.util.spec_from_file_location(f"migration_{REVISION}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def tasks_db():
    engine = create_engine("sqlite://")
    metadata = MetaData()
    tasks = Table(
        "tasks", metadata, Column("id", String, primary_key=True), Column("status", String)
    )
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(tasks.insert(), [{"id": "done", "status": "completed"}])
    yield engine
    engine.dispose()


def _run(engine, step):
    with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
        step()


def _columns(engine):
    return {column["name"] for column in inspect(engine).get_columns("tasks")}


def test_the_migration_follows_the_previous_head_and_the_chain_has_one_head():
    script = ScriptDirectory(str(ALEMBIC_DIR))
    assert script.get_revision(REVISION).down_revision == PREVIOUS_HEAD
    assert len(script.get_heads()) == 1


def test_upgrade_adds_empty_approval_columns_and_keeps_the_tasks(tasks_db):
    migration = _load_migration()

    _run(tasks_db, migration.upgrade)

    assert {"approved_by", "approved_at"} <= _columns(tasks_db)
    with tasks_db.connect() as conn:
        row = conn.execute(text("SELECT status, approved_by, approved_at FROM tasks")).one()
    assert tuple(row) == ("completed", None, None)


def test_downgrade_removes_the_approval_columns(tasks_db):
    migration = _load_migration()
    _run(tasks_db, migration.upgrade)

    _run(tasks_db, migration.downgrade)

    assert not {"approved_by", "approved_at"} & _columns(tasks_db)
