"""
Database Model Tests - Direct Database Verification

Checks the Task and TaskResult models against the stack's real Postgres:
- Task model with parent_task_id for hierarchical structure
- TaskResult model with result_data, history, and future_actions
- Relationships between Task and TaskResult
- Query and retrieval operations
- Data persistence across sessions

The checks connect to the published Postgres port (TEST_DB_HOST, TEST_DB_PORT)
with the stack's credentials (POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB, read by
MAS's settings from src/infra/.env). They create their own conversation and
delete it at the end, which deletes its tasks and results (ON DELETE CASCADE).
"""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from core.config import settings
from db.models import Conversations, Task, TaskResult

pytestmark = pytest.mark.requires_stack


@pytest.fixture(scope="module")
def engine(stack_site_id):
    """The Postgres of the probed stack, checked by its site ID before any write."""
    url = URL.create(
        "postgresql+psycopg2",
        username=settings.postgres_user,
        password=settings.postgres_password,
        host=os.environ["TEST_DB_HOST"],
        port=int(os.environ["TEST_DB_PORT"]),
        database=settings.postgres_db,
    )
    engine = create_engine(url, pool_pre_ping=True)
    # Another Postgres on that port (another project, another Horus install) has
    # no or another site ID: stop before writing to it.
    try:
        with engine.connect() as connection:
            site_id = connection.execute(
                text("SELECT site_id FROM global_config WHERE id = 1")
            ).scalar()
    except Exception as exc:
        engine.dispose()
        pytest.fail(
            f"Postgres at {url.host}:{url.port} is not this stack's database ({exc!r}); "
            "set TEST_DB_PORT to the stack's published port",
            pytrace=False,
        )
    if str(site_id) != stack_site_id:
        engine.dispose()
        pytest.fail(
            f"Postgres at {url.host}:{url.port} belongs to site {site_id}, not to the "
            f"probed MAS ({stack_site_id}); set TEST_DB_PORT to the stack's published port",
            pytrace=False,
        )
    yield engine
    engine.dispose()


@pytest.fixture(scope="module")
def make_session(engine):
    return sessionmaker(bind=engine)


@pytest.fixture
def session(make_session):
    session = make_session()
    yield session
    session.rollback()
    session.close()


@pytest.fixture(scope="module")
def conversation_id(make_session):
    """A conversation of the admin's, deleted with its tasks after the module."""
    with make_session() as session:
        conversation = Conversations(
            name=f"DB Model Test Conversation {uuid4()}",
            owner_username=os.environ["TEST_ADMIN_USER"],
        )
        session.add(conversation)
        session.commit()
        conversation_id = conversation.id
    yield conversation_id
    with make_session() as session:
        session.query(Conversations).filter(Conversations.id == conversation_id).delete()
        session.commit()


@pytest.fixture(scope="module")
def task_tree(make_session, conversation_id):
    """A main task with its result and one subtask: ``(task_id, result_id, subtask_id)``."""
    task_id, result_id, subtask_id = str(uuid4()), str(uuid4()), str(uuid4())
    with make_session() as session:
        session.add(
            Task(
                id=task_id,
                conversation_id=conversation_id,
                agent_id="agent_001",
                status="running",
                query="Calculate the square root of 4",
                parent_task_id=None,
                order=0,
            )
        )
        session.flush()
        session.add(
            TaskResult(
                id=result_id,
                task_id=task_id,
                result_data="The square root of 4 is 2.",
                history=[{"role": "user", "message": "Calculate the square root of 4"}],
                future_actions=[["agent_002", "Translate the result into English"]],
            )
        )
        session.add(
            Task(
                id=subtask_id,
                conversation_id=conversation_id,
                agent_id="agent_002",
                status="running",
                query="Translate result into English",
                parent_task_id=task_id,
                order=1,
            )
        )
        session.commit()
    return task_id, result_id, subtask_id


def test_task_model_creation(session, conversation_id, task_tree):
    """A main task is stored with its fields, no parent and a creation time."""
    task_id, _, _ = task_tree
    task = session.get(Task, task_id)

    assert task is not None
    assert task.conversation_id == conversation_id
    assert task.agent_id == "agent_001"
    assert task.status == "running"
    assert task.query == "Calculate the square root of 4"
    assert task.parent_task_id is None
    assert task.order == 0
    assert task.created_at is not None


def test_task_result_model_creation(session, task_tree):
    """A TaskResult keeps its JSON result, history and future actions, linked to its task."""
    task_id, result_id, _ = task_tree
    result = session.get(TaskResult, result_id)

    assert result is not None
    assert result.task_id == task_id
    assert result.result_data == "The square root of 4 is 2."
    assert result.history == [{"role": "user", "message": "Calculate the square root of 4"}]
    assert result.future_actions == [["agent_002", "Translate the result into English"]]
    assert result.created_at is not None


def test_subtask_creation(session, conversation_id, task_tree):
    """A subtask points at its parent and shares its conversation."""
    task_id, _, subtask_id = task_tree
    subtask = session.get(Task, subtask_id)

    assert subtask is not None
    assert subtask.parent_task_id == task_id
    assert subtask.conversation_id == conversation_id
    assert subtask.order == 1
    assert subtask.parent_task.id == task_id


def test_task_retrieval(session, task_tree):
    """Task.result and Task.subtasks load the related rows."""
    task_id, result_id, subtask_id = task_tree
    task = session.get(Task, task_id)

    assert task.result is not None
    assert task.result.id == result_id
    assert [s.id for s in task.subtasks] == [subtask_id]


def test_query_chains(session, conversation_id, task_tree):
    """Filters on conversation, parent and status return the expected tasks."""
    task_id, _, subtask_id = task_tree
    in_conversation = session.query(Task).filter(Task.conversation_id == conversation_id)

    assert {t.id for t in in_conversation.all()} == {task_id, subtask_id}
    main = in_conversation.filter(Task.parent_task_id.is_(None)).all()
    assert [t.id for t in main] == [task_id]
    subtasks = in_conversation.filter(Task.parent_task_id.isnot(None)).all()
    assert [t.id for t in subtasks] == [subtask_id]
    assert in_conversation.filter(Task.status == "running").count() == 2
    assert in_conversation.filter(Task.status == "completed").count() == 0


def test_data_persistence(make_session, task_tree):
    """A new session, on a new connection, reads the same task and its result."""
    task_id, result_id, _ = task_tree
    with make_session() as new_session:
        task = new_session.get(Task, task_id)

        assert task is not None
        assert task.agent_id == "agent_001"
        assert task.result is not None
        assert task.result.id == result_id
        assert task.result.result_data == "The square root of 4 is 2."
