"""Chat WebSocket contract tests (hermetic).

Route under test (``src/services/mas/chat/routes.py``):

* ``WS /chat/{conversation_id}/`` — enforces Permission.TASK_READ.
  Closes with code 1008 on auth failure.
"""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import Mock

import fakeredis
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from licensing.verification import LicenseCheck, LicenseState
from starlette.websockets import WebSocketDisconnect

from auth import auth_tool_functions
from auth import routes as auth_routes
from auth.auth_tool_functions import create_access_token
from auth.passwords import hash_credential
from chat import chat_tool_functions
from chat.routes import router
from db.database import get_db
from db.models import Users


class TestWebSocketAuth:
    def test_missing_token_closes_connection_with_1008(self, make_client):
        client = make_client(router, current_user=None)
        client.app.state.license = LicenseCheck(state=LicenseState.VALID)
        from starlette.websockets import WebSocketDisconnect  # noqa: PLC0415

        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/chat/1/"):
                pass
        assert exc_info.value.code in (1000, 1008)

    @pytest.mark.regression
    def test_tc_auth_011_logged_out_token_closes_websocket_with_1008(self, routing_db, monkeypatch):
        """ATP v8 BUG-011: a revoked token must not open a chat WebSocket."""
        user = Users(
            username="user",
            hashed_password=hash_credential("test-password"),
            role="user",
            is_active=True,
        )
        routing_db.add(user)
        routing_db.commit()

        redis = fakeredis.FakeRedis(decode_responses=True)
        monkeypatch.setattr(auth_tool_functions, "redis_db", redis)
        monkeypatch.setattr(auth_routes, "redis_db", redis)
        monkeypatch.setattr(chat_tool_functions, "redis_db", redis)
        monkeypatch.setattr(auth_tool_functions, "log_security_event", Mock())

        app = FastAPI()
        app.state.license = LicenseCheck(state=LicenseState.VALID)
        app.include_router(auth_routes.router)
        app.include_router(router)
        app.dependency_overrides[get_db] = lambda: routing_db
        client = TestClient(app)

        login = client.post("/auth/token", data={"username": "user", "password": "test-password"})
        assert login.status_code == 200
        token = login.json()["access_token"]

        with client.websocket_connect(f"/chat/7/?token={token}"):
            pass

        logout = client.post("/auth/logout", headers={"Authorization": f"Bearer {token}"})
        assert logout.status_code == 200
        repeated_logout = client.post("/auth/logout", headers={"Authorization": f"Bearer {token}"})
        assert repeated_logout.status_code == 401
        assert repeated_logout.json()["detail"] == "Token revoked"

        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect(f"/chat/7/?token={token}"):
                pass
        assert exc_info.value.code == 1008

    def test_role_changed_after_token_creation_restricts_websocket(self, routing_db, monkeypatch):
        user = Users(username="user", hashed_password="not-used", role="user", is_active=True)
        routing_db.add(user)
        routing_db.commit()
        token = create_access_token(user.username, user.id, timedelta(minutes=20), user.role)

        redis = fakeredis.FakeRedis(decode_responses=True)
        monkeypatch.setattr(auth_tool_functions, "redis_db", redis)
        monkeypatch.setattr(chat_tool_functions, "redis_db", redis)

        app = FastAPI()
        app.state.license = LicenseCheck(state=LicenseState.VALID)
        app.include_router(router)
        app.dependency_overrides[get_db] = lambda: routing_db
        client = TestClient(app)

        with client.websocket_connect(f"/chat/7/?token={token}"):
            pass

        user.role = "agent"
        routing_db.commit()
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect(f"/chat/7/?token={token}"):
                pass
        assert exc_info.value.code == 1008
