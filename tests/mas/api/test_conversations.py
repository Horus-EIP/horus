"""Conversation-routes contract tests (hermetic).

Routes under test (``src/services/mas/conversations/routes.py``):

* ``POST   /conversations/create-conversation/``    body: ConversationCreation(name)
* ``GET    /conversations/get-conversations/``      list user's conversations
* ``GET    /conversations/get_history/{chat_id}``   message history
* ``DELETE /conversations/delete-conversation/{chat_id}``  delete (TASK_DELETE)
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from conversations.routes import router
from db.database import get_db
from db.models import Conversations


@pytest.fixture
def conversation_client(make_client, routing_db):
    routing_db.add_all(
        [
            Conversations(id=8, owner_username="other", name="Other chat"),
            Conversations(id=9, owner_username="admin", name="Admin chat"),
            Conversations(id=10, owner_username="manager", name="Manager chat"),
            Conversations(id=11, owner_username=None, name="Orphaned chat"),
        ]
    )
    routing_db.commit()

    def _client(user):
        client = make_client(router, current_user=user)
        client.app.dependency_overrides[get_db] = lambda: routing_db
        return client

    return _client


class TestConversationCreate:
    def test_user_can_create_conversation(self, make_client, mock_db, as_user):
        # db.refresh(conv) is expected to populate conv.id from the database.
        # Simulate that so the response model (conversation_id: int) validates.
        def _refresh(conv):
            conv.id = 42

        mock_db.refresh.side_effect = _refresh
        client = make_client(router, current_user=as_user)
        r = client.post(
            "/conversations/create-conversation/",
            json={"name": "My chat"},
        )
        assert r.status_code == 200
        assert r.json() == {"conversation_id": 42}

    def test_create_requires_authentication(self, make_client, mock_db):
        client = make_client(router, current_user=None)
        r = client.post(
            "/conversations/create-conversation/",
            json={"name": "x"},
        )
        assert r.status_code == 401

    def test_create_rejects_missing_name(self, make_client, mock_db, as_user):
        client = make_client(router, current_user=as_user)
        r = client.post("/conversations/create-conversation/", json={})
        assert r.status_code == 422


class TestConversationList:
    def test_list_returns_200_with_empty_array(self, make_client, mock_db, as_user):
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        client = make_client(router, current_user=as_user)
        r = client.get("/conversations/get-conversations/")
        assert r.status_code == 200


class TestConversationDetail:
    def test_get_returns_404_for_unknown(self, make_client, mock_db, as_user):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        client = make_client(router, current_user=as_user)
        r = client.get("/conversations/get_history/9999")
        assert r.status_code == 404


class TestConversationDelete:
    def test_owner_can_delete(self, make_client, mock_db, as_user):
        conv = MagicMock(owner_username=as_user["username"])
        # delete handler uses db.get(Conversations, id), not query.filter.first
        mock_db.get.return_value = conv
        client = make_client(router, current_user=as_user)
        r = client.delete("/conversations/delete-conversation/1")
        assert r.status_code == 200

    def test_delete_missing_returns_404(self, make_client, mock_db, as_user):
        mock_db.get.return_value = None
        client = make_client(router, current_user=as_user)
        r = client.delete("/conversations/delete-conversation/9999")
        assert r.status_code == 404

    def test_non_owner_non_admin_gets_404(self, make_client, mock_db, as_user):
        conv = MagicMock(owner_username="someone-else")
        mock_db.get.return_value = conv
        client = make_client(router, current_user=as_user)
        r = client.delete("/conversations/delete-conversation/1")
        # Handler returns 404 (not 403) to avoid leaking existence
        assert r.status_code == 404


@pytest.mark.regression
class TestF24ConversationOversight:
    """Regression F24 (ATP v8 BUG-012 and BUG-016).

    Listing was limited to the caller, and managers could not delete another
    user's conversation. Check role-based list and delete against SQLite.
    Found in ATP v8; fixed in the working tree on 2026-12-05.
    """

    @pytest.mark.parametrize("role_fixture", ["as_admin", "as_manager"])
    def test_f24_admin_and_manager_list_all_conversations_with_owners(
        self, conversation_client, request, role_fixture
    ):
        client = conversation_client(request.getfixturevalue(role_fixture))

        response = client.get("/conversations/get-conversations/")

        assert response.status_code == 200
        assert {item["id"]: item["owner_username"] for item in response.json()} == {
            7: "user",
            8: "other",
            9: "admin",
            10: "manager",
            11: None,
        }

    def test_f24_user_lists_only_own_conversations(self, conversation_client, as_user):
        client = conversation_client(as_user)

        response = client.get("/conversations/get-conversations/")

        assert response.status_code == 200
        assert {item["id"]: item["owner_username"] for item in response.json()} == {7: "user"}

    @pytest.mark.parametrize("role_fixture", ["as_admin", "as_manager"])
    def test_f24_admin_and_manager_delete_another_users_conversation(
        self, conversation_client, routing_db, request, role_fixture
    ):
        client = conversation_client(request.getfixturevalue(role_fixture))

        response = client.delete("/conversations/delete-conversation/7")

        assert response.status_code == 200
        assert routing_db.get(Conversations, 7) is None
        assert routing_db.get(Conversations, 8) is not None

    def test_f24_user_cannot_delete_another_users_conversation(
        self, conversation_client, routing_db, as_user
    ):
        client = conversation_client(as_user)

        response = client.delete("/conversations/delete-conversation/8")
        missing = client.delete("/conversations/delete-conversation/9999")

        assert response.status_code == missing.status_code == 404
        assert response.json() == missing.json()
        assert routing_db.get(Conversations, 8) is not None
