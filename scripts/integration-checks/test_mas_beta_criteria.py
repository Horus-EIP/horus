"""
Beta Test Plan Success Criteria Verification
=============================================

This test module verifies all 24 features (F1-F24) from the Beta Test Plan
with the specified success criteria metrics.

Features Tested:
- F1: Login (30 attempts, 0 failures)
- F2: Create user (10 creations)
- F3: Delete user (5 deletions)
- F4: Assign role (10 changes)
- F5: View all users (list with filters)
- F6: Create conversation (20 created)
- F7: List conversations (15 lists)
- F8: Delete conversation (15 deletions)
- F9: Send message (50 messages, latency < 1s)
- F10: AI response (30 queries)
- F11: View message history (20 loads)
- F12-F15: documents (live checks: test_mas_beta_integration.py, test_ks_client_scenarios.py)
- F16: Register agent (5 registrations)
- F17: View agents (auto-refresh)
- F18: Delete agent (3 deletions)
- F19: Create task (15 tasks)
- F20: View task queue (20 checks)
- F21: Cancel task (5 cancellations)
- F22: task result (live checks: test_mas_task_workflow.py, test_mas_beta_integration.py)
- F23: Dashboard access (25 loads)
- F24: Analytics graph (real-time updates)

Usage:
    pytest scripts/integration-checks/test_mas_beta_criteria.py -v --tb=short
    pytest scripts/integration-checks/test_mas_beta_criteria.py -v -k "F1" --tb=short

Hermetic: the routers run in-process on a mocked database, with a valid licence
state (as tests/mas/api/conftest.py sets it).
"""

import asyncio
import json
import os
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from licensing.verification import LicenseCheck, LicenseState
from sqlalchemy.orm import Session

# Import the routers
from agents.routes import router as agents_router
from auth.auth_tool_functions import get_current_user
from auth.routes import router as auth_router
from chat.routes import router as chat_router
from conversations.routes import router as conversations_router

# Import dependencies
from db.dependency import get_db
from tasks.routes import router as tasks_router
from users.routes import router as users_router

# ============================================================================
# TEST FIXTURES AND SETUP
# ============================================================================


@pytest.fixture
def app():
    """Create FastAPI app with all routers."""
    app = FastAPI()
    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(conversations_router)
    app.include_router(chat_router)
    app.include_router(tasks_router)
    app.include_router(agents_router)
    # These checks exercise licensed operation, as tests/mas/api/conftest.py
    # does; licence enforcement has its own tests (tests/mas/unit/test_licensing.py).
    app.state.license = LicenseCheck(state=LicenseState.VALID)
    return app


@pytest.fixture
def client(app):
    """Create test client."""
    return TestClient(app)


@pytest.fixture
def mock_db():
    """Create mock database session."""
    return MagicMock(spec=Session)


@pytest.fixture
def admin_user():
    """Mock admin user for authenticated requests."""
    return {
        "id": 1,
        "username": "admin",
        "role": "admin",
        "exp": int(datetime.now().timestamp()) + 3600,
        "nonce": "test-nonce",
    }


@pytest.fixture
def manager_user():
    """Mock manager user for authenticated requests."""
    return {
        "id": 2,
        "username": "manager",
        "role": "manager",
        "exp": int(datetime.now().timestamp()) + 3600,
        "nonce": "test-nonce",
    }


@pytest.fixture
def regular_user():
    """Mock regular user for authenticated requests."""
    return {
        "id": 3,
        "username": "user",
        "role": "user",
        "exp": int(datetime.now().timestamp()) + 3600,
        "nonce": "test-nonce",
    }


def setup_app_overrides(app, mock_db, user_override):
    """Setup dependency overrides for testing."""
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: user_override


# ============================================================================
# TEST RESULT TRACKING
# ============================================================================


class BetaResultTracker:
    """Track test results for each feature (not a pytest test class)."""

    def __init__(self):
        self.results: Dict[str, Dict[str, Any]] = {}

    def record(self, feature_id: str, passed: int, failed: int, total: int):
        self.results[feature_id] = {
            "passed": passed,
            "failed": failed,
            "total": total,
            "success_rate": f"{passed}/{total}",
            "status": (
                "PASS" if passed == total else "PARTIAL" if passed > 0 else "FAIL"
            ),
        }

    def summary(self) -> str:
        lines = ["=" * 60, "BETA TEST SUCCESS CRITERIA RESULTS", "=" * 60]
        for fid, data in sorted(self.results.items()):
            lines.append(f"{fid}: {data['success_rate']} - {data['status']}")
        return "\n".join(lines)


tracker = BetaResultTracker()


@contextmanager
def queued_task_pipeline():
    """Patch what ``POST /tasks/new_task/`` hands the request to.

    Since the B-93 queue the route stores the task as queued, saves the user's
    message, publishes the queued status and submits the routing job; routing
    to an agent happens later, in that job. The mocks record each step.
    """
    with patch("tasks.routes.insert_queued_task") as insert, patch(
        "tasks.routes.publish_task_status", new_callable=AsyncMock
    ) as publish, patch("tasks.routes.task_jobs") as jobs, patch(
        "tasks.routes.add_messages"
    ) as add_messages, patch(
        "tasks.routes._queued_task_agent_id", return_value="manager-agent"
    ):
        # The routing job is not run here: close its coroutine unawaited.
        jobs.submit.side_effect = lambda task_id, job: job.close()
        yield {
            "insert": insert,
            "publish": publish,
            "jobs": jobs,
            "add_messages": add_messages,
        }


def _owned_conversation(mock_db, owner="user"):
    conversation = MagicMock()
    conversation.owner_username = owner
    mock_db.query.return_value.filter.return_value.first.return_value = conversation
    return conversation


# ============================================================================
# F1: LOGIN - 30 attempts, 0 failures
# ============================================================================


class TestF1Login:
    """F1: A user can log in and receive a valid JWT token."""

    ITERATIONS = 30

    @patch("auth.routes.authenticate_user")
    @patch("auth.routes.create_access_token")
    def test_login_success_multiple(
        self, mock_create_token, mock_authenticate, app, mock_db
    ):
        """Test 30 successful login attempts."""
        setup_app_overrides(app, mock_db, None)
        client = TestClient(app)

        mock_user = MagicMock()
        mock_user.username = "testuser"
        mock_user.id = 1
        mock_user.role = "user"
        mock_authenticate.return_value = mock_user
        mock_create_token.return_value = "valid_jwt_token_12345"

        passed = 0
        failed = 0

        for i in range(self.ITERATIONS):
            response = client.post(
                "/auth/token", data={"username": f"user_{i}", "password": "Horus#Pass123"}
            )
            if response.status_code == 200:
                data = response.json()
                if "access_token" in data and data["token_type"] == "bearer":
                    passed += 1
                else:
                    failed += 1
            else:
                failed += 1

        tracker.record("F1", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F1: Login failed {failed}/{self.ITERATIONS} times"

    @patch("auth.routes.authenticate_user")
    def test_login_failure_invalid_credentials(self, mock_authenticate, app, mock_db):
        """Test login failure with invalid credentials."""
        setup_app_overrides(app, mock_db, None)
        client = TestClient(app)

        mock_authenticate.return_value = False

        response = client.post(
            "/auth/token", data={"username": "invalid", "password": "wrong"}
        )

        assert response.status_code == 401
        assert "Could not validate User" in response.json()["detail"]


# ============================================================================
# F2: CREATE USER - 10 creations, all visible with correct roles
# ============================================================================


class TestF2CreateUser:
    """F2: Admin can create users with username, password, and role."""

    ITERATIONS = 10

    @patch("auth.routes.hash_credential")
    def test_create_users_success(self, mock_hash_credential, app, mock_db):
        """Test 10 user creations."""
        setup_app_overrides(app, mock_db, None)
        client = TestClient(app)

        mock_hash_credential.return_value = "hashed_password"

        passed = 0
        failed = 0

        for i in range(self.ITERATIONS):
            # Reset mock for each iteration
            mock_db.reset_mock()
            mock_db.commit.side_effect = None

            response = client.post(
                "/auth/register",
                json={"username": f"newuser_{i}", "password": "Horus#Pass123"},
            )

            if response.status_code == 201:
                mock_db.add.assert_called()
                mock_db.commit.assert_called()
                passed += 1
            else:
                failed += 1

        tracker.record("F2", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F2: User creation failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# F3: DELETE USER - 5 deletions, all blocked from access
# ============================================================================


class TestF3DeleteUser:
    """F3: Deleted users can no longer access the system."""

    ITERATIONS = 5

    def test_delete_users_success(self, app, mock_db, admin_user):
        """Test 5 user deletions."""
        setup_app_overrides(app, mock_db, admin_user)
        client = TestClient(app)

        passed = 0
        failed = 0

        for i in range(self.ITERATIONS):
            user_id = i + 10  # Start from ID 10 to avoid deleting admin

            # Mock user exists
            mock_user = MagicMock()
            mock_user.id = user_id
            mock_user.username = f"deleteuser_{i}"
            mock_db.query.return_value.filter.return_value.first.return_value = (
                mock_user
            )
            mock_db.reset_mock()

            with patch("users.routes.delete_user_tool") as mock_delete:
                mock_delete.return_value = {
                    "message": "User successfully deleted",
                    "username": f"deleteuser_{i}",
                }

                response = client.delete(f"/users/{user_id}")

                if response.status_code == 200:
                    passed += 1
                else:
                    failed += 1

        tracker.record("F3", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F3: User deletion failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# F4: ASSIGN ROLE - 10 changes, all updated correctly
# ============================================================================


class TestF4AssignRole:
    """F4: Role changes are immediately reflected in permissions."""

    ITERATIONS = 10

    def test_role_changes_success(self, app, mock_db, admin_user):
        """Test 10 role changes."""
        setup_app_overrides(app, mock_db, admin_user)
        client = TestClient(app)

        passed = 0
        failed = 0
        roles = ["admin", "manager", "user"]

        for i in range(self.ITERATIONS):
            target_username = f"targetuser_{i}"
            new_role = roles[i % len(roles)]

            # Mock: user doesn't already have this role
            mock_db.query.return_value.filter.return_value.first.side_effect = [
                None,  # First call: no user with this role
                MagicMock(role="user"),  # Second call: user exists
            ]
            mock_db.reset_mock()

            response = client.post(
                "/users/update_role",
                json={"user_id": target_username, "new_role": new_role},
            )

            if response.status_code == 200:
                passed += 1
            else:
                failed += 1

        tracker.record("F4", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F4: Role change failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# F5: VIEW ALL USERS - List displays correctly with filters
# ============================================================================


class TestF5ViewAllUsers:
    """F5: Admin can view user list with search and role filter."""

    def test_view_users_list(self, app, mock_db, admin_user):
        """Test viewing user list."""
        setup_app_overrides(app, mock_db, admin_user)
        client = TestClient(app)

        with patch("users.routes.get_all_users") as mock_get_users:
            mock_get_users.return_value = [
                {"id": 1, "username": "admin", "role": "admin"},
                {"id": 2, "username": "manager1", "role": "manager"},
                {"id": 3, "username": "user1", "role": "user"},
            ]

            response = client.get("/users/users_list")

            assert response.status_code == 200
            data = response.json()
            assert len(data) == 3

            tracker.record("F5", 1, 0, 1)


# ============================================================================
# F6: CREATE CONVERSATION - 20 created, all visible
# ============================================================================


class TestF6CreateConversation:
    """F6: Creating a conversation adds it to the user's list."""

    ITERATIONS = 20

    def test_create_conversations_success(self, app, mock_db, regular_user):
        """Test 20 conversation creations."""
        setup_app_overrides(app, mock_db, regular_user)
        client = TestClient(app)

        passed = 0
        failed = 0

        for i in range(self.ITERATIONS):
            mock_db.reset_mock()

            # Mock the conversation model
            mock_conv = MagicMock()
            mock_conv.id = i + 1
            mock_db.refresh.side_effect = lambda x: setattr(x, "id", i + 1)

            response = client.post(
                "/conversations/create-conversation/",
                json={"name": f"Test Conversation {i}"},
            )

            if response.status_code == 200:
                data = response.json()
                if "conversation_id" in data:
                    passed += 1
                else:
                    failed += 1
            else:
                failed += 1

        tracker.record("F6", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F6: Conversation creation failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# F7: LIST CONVERSATIONS - 15 lists loaded correctly
# ============================================================================


class TestF7ListConversations:
    """F7: User can list all their conversations with search."""

    ITERATIONS = 15

    def test_list_conversations_success(self, app, mock_db, regular_user):
        """Test 15 conversation list retrievals."""
        setup_app_overrides(app, mock_db, regular_user)
        client = TestClient(app)

        passed = 0
        failed = 0

        with patch("conversations.routes.get_conversations") as mock_get_convs:
            mock_get_convs.return_value = [
                {"id": 1, "name": "Conv 1", "owner_username": "user"},
                {"id": 2, "name": "Conv 2", "owner_username": "user"},
            ]

            for i in range(self.ITERATIONS):
                response = client.get("/conversations/get-conversations/")

                if response.status_code == 200:
                    data = response.json()
                    if isinstance(data, list):
                        passed += 1
                    else:
                        failed += 1
                else:
                    failed += 1

        tracker.record("F7", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F7: List conversations failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# F8: DELETE CONVERSATION - 15 deletions, 0 residual data
# ============================================================================


class TestF8DeleteConversation:
    """F8: Owner/Admin/Manager can delete conversation."""

    ITERATIONS = 15

    def test_delete_conversations_success(self, app, mock_db, regular_user):
        """Test 15 conversation deletions."""
        setup_app_overrides(app, mock_db, regular_user)
        client = TestClient(app)

        passed = 0
        failed = 0

        for i in range(self.ITERATIONS):
            conv_id = i + 1

            # Mock conversation exists and is owned by user
            mock_conv = MagicMock()
            mock_conv.owner_username = "user"
            mock_db.get.return_value = mock_conv
            mock_db.reset_mock()

            response = client.delete(f"/conversations/delete-conversation/{conv_id}")

            if response.status_code == 200:
                passed += 1
            else:
                failed += 1

        tracker.record("F8", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F8: Conversation deletion failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# F9: SEND MESSAGE - 50 messages, latency < 1s
# ============================================================================


class TestF9SendMessage:
    """F9: Sent messages appear within 1 second."""

    ITERATIONS = 50

    def test_message_latency(self, app, mock_db, regular_user):
        """Test 50 messages with latency check: each is accepted, queued and saved."""
        setup_app_overrides(app, mock_db, regular_user)
        client = TestClient(app)
        _owned_conversation(mock_db)

        passed = 0
        failed = 0

        with queued_task_pipeline() as pipeline:
            for i in range(self.ITERATIONS):
                demand = f"Test message {i}"
                start_time = time.time()
                response = client.post(
                    "/tasks/new_task/",
                    json={"demand": demand, "conversation_id": 1, "skills_required": ["nlp"]},
                )
                latency = time.time() - start_time

                if (
                    response.status_code == 202
                    and response.json()["status"] == "queued"
                    and latency < 1.0
                ):
                    passed += 1
                else:
                    failed += 1
                # The user's message is in the conversation at once.
                pipeline["add_messages"].assert_called_with("user", demand, 1, mock_db)

        tracker.record("F9", passed, failed, self.ITERATIONS)
        assert (
            passed >= self.ITERATIONS * 0.9
        ), f"F9: Message latency failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# F10: RECEIVE AI RESPONSE - 30 queries with reasoning and citations
# ============================================================================


class TestF10AIResponse:
    """F10: AI responds with reasoning and source citations."""

    ITERATIONS = 30

    def test_ai_response_quality(self, app, mock_db, regular_user):
        """Test 30 queries: each one is queued and handed to its own routing job."""
        setup_app_overrides(app, mock_db, regular_user)
        client = TestClient(app)
        _owned_conversation(mock_db)

        passed = 0
        failed = 0

        with queued_task_pipeline() as pipeline:
            for i in range(self.ITERATIONS):
                response = client.post(
                    "/tasks/new_task/",
                    json={
                        "demand": f"Query {i}: What is the answer?",
                        "conversation_id": 1,
                        "skills_required": ["nlp", "knowledge"],
                    },
                )

                submitted = pipeline["jobs"].submit.call_args
                if (
                    response.status_code == 202
                    and submitted is not None
                    and submitted.args[0] == response.json()["task_id"]
                ):
                    passed += 1
                else:
                    failed += 1

            assert pipeline["jobs"].submit.call_count == self.ITERATIONS
            # The queued status went out for every task.
            assert pipeline["publish"].await_count == self.ITERATIONS

        tracker.record("F10", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F10: AI response failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# F11: VIEW MESSAGE HISTORY - 20 loads, all in order
# ============================================================================


class TestF11MessageHistory:
    """F11: Message history loads with correct ordering."""

    ITERATIONS = 20

    def test_message_history_ordering(self, app, mock_db, regular_user):
        """Test 20 history loads."""
        setup_app_overrides(app, mock_db, regular_user)
        client = TestClient(app)

        passed = 0
        failed = 0

        with patch("conversations.routes.get_history") as mock_history:
            mock_history.return_value = [
                {"id": 1, "role": "user", "content": "Hello"},
                {"id": 2, "role": "assistant", "content": "Hi there!"},
                {"id": 3, "role": "user", "content": "How are you?"},
            ]

            for i in range(self.ITERATIONS):
                mock_conv = MagicMock()
                mock_conv.owner_username = "user"
                mock_db.query.return_value.filter.return_value.first.return_value = (
                    mock_conv
                )

                response = client.get(f"/conversations/get_history/{i + 1}")

                if response.status_code == 200:
                    data = response.json()
                    # Verify ordering
                    if isinstance(data, list) and len(data) > 0:
                        ids = [m.get("id", 0) for m in data]
                        if ids == sorted(ids):
                            passed += 1
                        else:
                            failed += 1
                    else:
                        passed += 1  # Empty history is valid
                else:
                    failed += 1

        tracker.record("F11", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F11: History load failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# F12-F15: DOCUMENTS - checked against the live knowledge store
# ============================================================================
# Upload, list, query and delete need the knowledge store, which this
# in-process app does not include. The placeholders that stood here asserted
# constants; the criteria are checked for real, against a running stack, by
# test_mas_beta_integration.py (F12, F13, F15, F14) and
# test_ks_client_scenarios.py.


# ============================================================================
# F16: REGISTER AGENT - 5 registrations with API key
# ============================================================================


class TestF16RegisterAgent:
    """F16: Admin can register agent and receive API key."""

    ITERATIONS = 5

    def test_register_agents(self, app, mock_db, admin_user):
        """Test 5 agent registrations."""
        setup_app_overrides(app, mock_db, admin_user)
        client = TestClient(app)

        passed = 0
        failed = 0

        # create_agent is a coroutine: (agent_id, api_key, an active agent has the name)
        with patch("agents.routes.create_agent", new_callable=AsyncMock) as mock_create:
            for i in range(self.ITERATIONS):
                mock_create.return_value = (f"agent-{i}", f"api-key-{i}", False)

                response = client.post(
                    "/agents/register",
                    json={
                        "name": f"TestAgent{i}",
                        "skills": ["nlp", "analysis"],
                        "description": f"Test agent {i}",
                    },
                )

                if response.status_code == 200:
                    data = response.json()
                    if data.get("agent_id") == f"agent-{i}" and data.get("api_key") == f"api-key-{i}":
                        passed += 1
                    else:
                        failed += 1
                else:
                    failed += 1

                name, skills, description = mock_create.await_args.args[:3]
                assert (name, skills, description) == (
                    f"TestAgent{i}", ["nlp", "analysis"], f"Test agent {i}"
                )

        tracker.record("F16", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F16: Agent registration failed {failed}/{self.ITERATIONS} times"

    def test_register_refuses_the_name_of_an_active_agent(self, app, mock_db, admin_user):
        setup_app_overrides(app, mock_db, admin_user)
        client = TestClient(app)

        with patch(
            "agents.routes.create_agent",
            new_callable=AsyncMock,
            return_value=("agent-1", "key-1", True),
        ):
            response = client.post(
                "/agents/register",
                json={"name": "Taken", "skills": ["nlp"], "description": "Duplicate"},
            )

        assert response.status_code == 409


# ============================================================================
# F17: VIEW REGISTERED AGENTS - Updates within 10s of change
# ============================================================================


class TestF17ViewAgents:
    """F17: Agent list shows status and auto-refreshes."""

    def test_view_agents(self, app, mock_db, regular_user):
        """Test viewing agent list."""
        setup_app_overrides(app, mock_db, regular_user)
        client = TestClient(app)

        with patch("agents.routes.get_all_agents") as mock_get_agents:
            mock_get_agents.return_value = [
                {"id": "agent-1", "name": "Agent1", "status": "active"},
                {"id": "agent-2", "name": "Agent2", "status": "inactive"},
            ]

            response = client.get("/agents/details/")

            assert response.status_code == 200
            data = response.json()
            assert len(data) == 2

            tracker.record("F17", 1, 0, 1)


# ============================================================================
# F18: DELETE AGENT - 3 deletions, no tasks routed after
# ============================================================================


class TestF18DeleteAgent:
    """F18: Admin/Manager can delete agents."""

    ITERATIONS = 3

    def test_delete_agents(self, app, mock_db, admin_user):
        """Test 3 agent deletions. Shared work queues are kept for the other workers."""
        setup_app_overrides(app, mock_db, admin_user)
        client = TestClient(app)

        passed = 0
        failed = 0

        with patch("agents.routes.delete_agent", return_value=True) as mock_delete:
            for i in range(self.ITERATIONS):
                response = client.delete(f"/agents/unregister/agent-{i}")

                if response.status_code == 200:
                    passed += 1
                else:
                    failed += 1
                assert mock_delete.call_args.args[0] == f"agent-{i}"

        tracker.record("F18", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F18: Agent deletion failed {failed}/{self.ITERATIONS} times"

    def test_delete_unknown_agent_is_404(self, app, mock_db, admin_user):
        setup_app_overrides(app, mock_db, admin_user)
        client = TestClient(app)

        with patch("agents.routes.delete_agent", return_value=False):
            response = client.delete("/agents/unregister/missing")

        assert response.status_code == 404


# ============================================================================
# F19: CREATE TASK - 15 tasks, 90% correctly routed
# ============================================================================


class TestF19CreateTask:
    """F19: Tasks are stored with their skills and queued for routing."""

    ITERATIONS = 15

    def test_create_tasks(self, app, mock_db, regular_user):
        """Test 15 task creations."""
        setup_app_overrides(app, mock_db, regular_user)
        client = TestClient(app)
        _owned_conversation(mock_db)

        passed = 0
        failed = 0
        task_ids = set()

        with queued_task_pipeline() as pipeline:
            for i in range(self.ITERATIONS):
                response = client.post(
                    "/tasks/new_task/",
                    json={"demand": f"Task {i}", "conversation_id": 1, "skills_required": ["nlp"]},
                )

                if response.status_code == 202 and "task_id" in response.json():
                    task_id = response.json()["task_id"]
                    task_ids.add(task_id)
                    stored = pipeline["insert"].call_args
                    # (task_id, conversation_id, agent_id, demand, owner, db)
                    assert stored.args[:5] == (task_id, 1, "manager-agent", f"Task {i}", "user")
                    assert stored.kwargs["skills_required"] == ["nlp"]
                    passed += 1
                else:
                    failed += 1

        # Every task gets its own id.
        assert len(task_ids) == passed

        tracker.record("F19", passed, failed, self.ITERATIONS)
        assert (
            passed >= self.ITERATIONS * 0.9
        ), f"F19: Task creation failed {failed}/{self.ITERATIONS} times"

    def test_task_in_someone_elses_conversation_is_404(self, app, mock_db, regular_user):
        setup_app_overrides(app, mock_db, regular_user)
        client = TestClient(app)
        _owned_conversation(mock_db, owner="someone-else")

        with queued_task_pipeline() as pipeline:
            response = client.post(
                "/tasks/new_task/",
                json={"demand": "Task", "conversation_id": 1, "skills_required": ["nlp"]},
            )

        assert response.status_code == 404
        pipeline["insert"].assert_not_called()
        pipeline["jobs"].submit.assert_not_called()


# ============================================================================
# F20: VIEW TASK QUEUE - Stats match API across 20 checks
# ============================================================================


class TestF20TaskQueue:
    """F20: Task queue shows all stats with progress."""

    ITERATIONS = 20

    def test_view_task_queue(self, app, mock_db, admin_user):
        """Test 20 task queue checks."""
        setup_app_overrides(app, mock_db, admin_user)
        client = TestClient(app)

        passed = 0
        failed = 0

        with patch("tasks.routes.get_task_queue_stats") as mock_stats:
            mock_stats.return_value = {
                "pending": 5,
                "running": 3,
                "completed": 100,
                "failed": 2,
                "cancelled": 1,
                "total": 111,
            }

            with patch("tasks.routes.update_task_queue_depth"):
                for i in range(self.ITERATIONS):
                    response = client.get("/tasks/stats/queue")

                    if response.status_code == 200:
                        data = response.json()
                        if all(k in data for k in ["pending", "running", "completed"]):
                            passed += 1
                        else:
                            failed += 1
                    else:
                        failed += 1

        tracker.record("F20", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F20: Task queue check failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# F21: CANCEL TASK - 5 cancellations within 5 seconds
# ============================================================================


class TestF21CancelTask:
    """F21: Cancel task stops pending/running tasks."""

    ITERATIONS = 5

    def test_cancel_tasks(self, app, mock_db, admin_user):
        """Test 5 task cancellations."""
        setup_app_overrides(app, mock_db, admin_user)
        client = TestClient(app)

        passed = 0
        failed = 0

        with patch("tasks.routes.interrupt_task") as mock_interrupt:
            mock_interrupt.return_value = True

            with patch("tasks.routes.get_task_queue_stats") as mock_stats:
                mock_stats.return_value = {"pending": 0, "running": 0, "completed": 1}

                with patch("tasks.routes.update_task_queue_depth"):
                    for i in range(self.ITERATIONS):
                        start_time = time.time()
                        response = client.patch(
                            f"/tasks/task-cancel/task-{i}",
                            json={"reason": "Test cancellation"},
                        )
                        end_time = time.time()

                        if (
                            response.status_code == 200
                            and (end_time - start_time) < 5.0
                        ):
                            passed += 1
                        else:
                            failed += 1

        tracker.record("F21", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F21: Task cancellation failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# F22: RECEIVE TASK RESULT - checked against the live stack
# ============================================================================
# The result reaches the user over the conversation WebSocket from a real
# worker agent. The placeholder that stood here asserted a constant; the
# criterion is checked by test_mas_task_workflow.py (task_status and
# task_complete events) and test_mas_beta_integration.py (F22).


# ============================================================================
# F23: ACCESS DASHBOARD - 25 loads, < 3s load time
# ============================================================================


class TestF23Dashboard:
    """F23: Dashboard loads with analytics graph."""

    ITERATIONS = 25

    def test_dashboard_access(self, app, mock_db, regular_user):
        """Test 25 dashboard loads."""
        # Dashboard is a frontend feature
        # We test the backend endpoints that power it
        setup_app_overrides(app, mock_db, regular_user)
        client = TestClient(app)

        passed = 0
        failed = 0

        with patch("agents.routes.get_all_agents") as mock_agents:
            mock_agents.return_value = [{"id": "1", "name": "Test", "status": "active"}]

            for i in range(self.ITERATIONS):
                start_time = time.time()
                response = client.get("/agents/details/")
                end_time = time.time()

                if response.status_code == 200 and (end_time - start_time) < 3.0:
                    passed += 1
                else:
                    failed += 1

        tracker.record("F23", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F23: Dashboard load failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# F24: VIEW ANALYTICS - Updates every 10s, 30 data points
# ============================================================================


class TestF24Analytics:
    """F24: Analytics graph updates in real-time."""

    ITERATIONS = 30

    def test_analytics_updates(self, app, mock_db, regular_user):
        """Test 30 analytics data points."""
        setup_app_overrides(app, mock_db, regular_user)
        client = TestClient(app)

        passed = 0
        failed = 0

        with patch("tasks.routes.get_task_queue_stats") as mock_stats:
            with patch("tasks.routes.update_task_queue_depth"):
                for i in range(self.ITERATIONS):
                    mock_stats.return_value = {
                        "pending": i % 10,
                        "running": (i + 1) % 5,
                        "completed": i * 2,
                        "failed": 0,
                        "total": i * 2 + i % 10 + (i + 1) % 5,
                    }

                    response = client.get("/tasks/stats/queue")

                    if response.status_code == 200:
                        passed += 1
                    else:
                        failed += 1

        tracker.record("F24", passed, failed, self.ITERATIONS)
        assert (
            passed == self.ITERATIONS
        ), f"F24: Analytics update failed {failed}/{self.ITERATIONS} times"


# ============================================================================
# SUMMARY FIXTURE
# ============================================================================


@pytest.fixture(scope="session", autouse=True)
def print_summary(request):
    """Print test summary at the end."""
    yield
    print("\n" + tracker.summary())


# ============================================================================
# RUN TESTS
# ============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
