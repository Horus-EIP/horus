"""Consolidated user-management API tests (hermetic).

User routes under test (``src/services/mas/users/routes.py``):

* ``POST   /users/update_role``                          (body: UpdateRole)
* ``GET    /users/users_list``
* ``GET    /users/user_details/{user_id:int}``
* ``GET    /users/me``
* ``DELETE /users/{user_id:int}``
* ``POST   /users/me/password_modification``             (body: UserPasswordModification)
* ``POST   /users/me/username_modification/{new_username}``

The licence API cases use ``src/services/mas/licensing/routes.py`` and the
dedicated ``/license`` API paths.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import UUID

import pytest
from licensing.routes import router as license_router
from licensing.verification import LicenseCheck, LicenseState
from sqlalchemy.exc import SQLAlchemyError

from db.database import get_db
from db.models import AgentSettings, Users
from db.models.agent_settings import ToneEnum
from users.routes import router

HASH = "$2b$12$abcdefghijklmnopqrstuuABCDEFGHIJKLMNOPQRSTUVWXYZ012345"


def _assert_no_hash(response):
    assert "hashed_password" not in response.text
    assert "$2b$" not in response.text


class TestNoPasswordHashLeak:
    def test_users_list_exposes_public_fields_only(self, make_client, mock_db, as_admin):
        rows = [
            SimpleNamespace(
                id=1, username="admin", role="admin", is_active=True, hashed_password=HASH
            ),
            SimpleNamespace(
                id=2, username="bob", role="user", is_active=False, hashed_password=HASH
            ),
        ]
        mock_db.query.return_value.all.return_value = rows
        client = make_client(router, current_user=as_admin)

        r = client.get("/users/users_list")

        assert r.status_code == 200
        assert [set(u) for u in r.json()] == [{"id", "username", "role", "is_active"}] * 2
        _assert_no_hash(r)

    def test_user_details_exposes_public_fields_only(self, make_client, as_admin):
        client = make_client(router, current_user=as_admin)
        with patch("users.routes.get_user_details", return_value=(2, "bob", "user", True)):
            r = client.get("/users/user_details/2")

        assert r.status_code == 200
        assert set(r.json()) == {"id", "username", "role", "is_active"}
        _assert_no_hash(r)

    def test_me_exposes_public_fields_only(self, make_client, as_user):
        client = make_client(router, current_user={**as_user, "hashed_password": HASH})

        r = client.get("/users/me")

        assert r.status_code == 200
        assert set(r.json()) == {"id", "username", "role", "is_active"}
        _assert_no_hash(r)


class TestUsersList:
    def test_admin_can_list_users(self, make_client, mock_db, as_admin):
        mock_db.query.return_value.all.return_value = []
        client = make_client(router, current_user=as_admin)
        r = client.get("/users/users_list")
        assert r.status_code == 200
        assert r.json() == []

    @patch("users.routes.get_user_details", return_value=None)
    def test_user_details_returns_404_for_unknown_user(self, _gud, make_client, as_admin):
        client = make_client(router, current_user=as_admin)
        r = client.get("/users/user_details/9999")  # int path
        assert r.status_code == 404


class TestCurrentAgentSettings:
    def test_agent_settings_routes_publish_request_and_response_docs(self, make_client, as_user):
        client = make_client(router, current_user=as_user)

        schema = client.get("/openapi.json").json()
        operations = schema["paths"]["/users/me/agent-settings"]

        assert operations["get"]["summary"] == "Get current user's personal agent settings"
        assert operations["get"]["responses"]["401"]["description"] == "Authentication Failed"
        assert operations["get"]["responses"]["404"]["description"] == "Agent settings not found"
        assert operations["put"]["summary"] == "Update current user's personal agent settings"
        assert operations["put"]["requestBody"]["required"] is True
        assert "422" in operations["put"]["responses"]
        assert "500" in operations["put"]["responses"]

    def test_user_gets_their_agent_settings(self, make_client, mock_db, as_user):
        mock_db.get.return_value = SimpleNamespace(
            enabled=False,
            schedule_time=time(9, 0),
            timezone="UTC",
            quiet_hours=None,
            tone=ToneEnum.DETAILED,
            allowed_sources=[],
        )
        client = make_client(router, current_user=as_user)

        response = client.get("/users/me/agent-settings")

        assert response.status_code == 200
        assert response.json() == {
            "enabled": False,
            "schedule_time": "09:00:00",
            "timezone": "UTC",
            "quiet_hours": None,
            "tone": "detailed",
            "allowed_sources": [],
        }
        mock_db.get.assert_called_once()

    def test_missing_agent_settings_returns_404(self, make_client, mock_db, as_user):
        mock_db.get.return_value = None
        client = make_client(router, current_user=as_user)

        response = client.get("/users/me/agent-settings")

        assert response.status_code == 404
        assert response.json()["detail"] == "Agent settings not found"

    def test_get_requires_authentication(self, make_client):
        client = make_client(router)

        response = client.get("/users/me/agent-settings")

        assert response.status_code == 401

    def test_user_can_replace_their_agent_settings(self, make_client, mock_db, as_user):
        stored_settings = SimpleNamespace(
            enabled=False,
            allowed_sources=[],
            schedule_time=time(9, 0),
            timezone="UTC",
            quiet_hours=None,
            tone=ToneEnum.DETAILED,
        )
        mock_db.get.return_value = stored_settings
        client = make_client(router, current_user=as_user)

        response = client.put(
            "/users/me/agent-settings",
            json={
                "enabled": True,
                "allowed_sources": ["tasks", "conversations"],
                "schedule_time": "08:15",
                "timezone": "Europe/Paris",
                "quiet_hours": {"start": "22:00", "end": "08:00"},
                "tone": "short",
            },
        )

        assert response.status_code == 200
        assert response.json() == {
            "enabled": True,
            "schedule_time": "08:15:00",
            "timezone": "Europe/Paris",
            "quiet_hours": {"start": "22:00:00", "end": "08:00:00"},
            "tone": "short",
            "allowed_sources": ["tasks", "conversations"],
        }
        assert stored_settings.enabled is True
        assert stored_settings.schedule_time == time(8, 15)
        assert stored_settings.timezone == "Europe/Paris"
        assert stored_settings.quiet_hours == {"start": "22:00:00", "end": "08:00:00"}
        assert stored_settings.tone == ToneEnum.SHORT
        assert stored_settings.allowed_sources == ["tasks", "conversations"]
        mock_db.get.assert_called_once_with(AgentSettings, as_user["id"])
        mock_db.commit.assert_called_once()

    @pytest.mark.parametrize(
        ("field", "value", "expected_message"),
        [
            (
                "allowed_sources",
                ["not-a-source"],
                "Unknown source. Use tasks, conversations or knowledge_store.",
            ),
            ("schedule_time", "25:99", "Schedule time must be a valid time."),
            ("timezone", "Not/A_Real_Zone", "Choose a valid IANA timezone."),
        ],
    )
    def test_put_rejects_invalid_settings_with_fixed_messages(
        self, make_client, mock_db, as_user, field, value, expected_message
    ):
        payload = {
            "enabled": True,
            "allowed_sources": [],
            "schedule_time": "09:30",
            "timezone": "UTC",
            "quiet_hours": None,
            "tone": "short",
        }
        payload[field] = value
        client = make_client(router, current_user=as_user)

        response = client.put("/users/me/agent-settings", json=payload)

        assert response.status_code == 422
        errors = response.json()["detail"]
        assert expected_message in [error["msg"] for error in errors]
        mock_db.commit.assert_not_called()

    def test_put_requires_authentication(self, make_client):
        client = make_client(router)

        response = client.put(
            "/users/me/agent-settings",
            json={
                "enabled": True,
                "allowed_sources": [],
                "schedule_time": "09:30",
                "timezone": "UTC",
                "quiet_hours": None,
                "tone": "short",
            },
        )

        assert response.status_code == 401

    def test_put_returns_404_when_settings_are_missing(self, make_client, mock_db, as_user):
        mock_db.get.return_value = None
        client = make_client(router, current_user=as_user)

        response = client.put(
            "/users/me/agent-settings",
            json={
                "enabled": True,
                "allowed_sources": [],
                "schedule_time": "09:30",
                "timezone": "UTC",
                "quiet_hours": None,
                "tone": "short",
            },
        )

        assert response.status_code == 404
        assert response.json()["detail"] == "Agent settings not found"

    def test_user_can_only_read_and_update_their_own_settings(
        self, make_client, routing_db, as_user
    ):
        user_a = Users(
            id=as_user["id"],
            username=as_user["username"],
            hashed_password="not-a-real-password",
            role="user",
            agent_settings=AgentSettings(
                enabled=False,
                allowed_sources=["tasks"],
                schedule_time=time(9, 0),
                timezone="UTC",
                tone=ToneEnum.SHORT,
            ),
        )
        user_b = Users(
            id=4,
            username="another-user",
            hashed_password="not-a-real-password",
            role="user",
            agent_settings=AgentSettings(
                enabled=False,
                allowed_sources=["conversations"],
                schedule_time=time(10, 0),
                timezone="Europe/Paris",
                quiet_hours={"start": "22:00:00", "end": "08:00:00"},
                tone=ToneEnum.DETAILED,
            ),
        )
        routing_db.add_all([user_a, user_b])
        routing_db.commit()

        client = make_client(router, current_user=as_user)
        client.app.dependency_overrides[get_db] = lambda: routing_db

        own_settings = client.get("/users/me/agent-settings")
        assert own_settings.status_code == 200
        assert own_settings.json()["allowed_sources"] == ["tasks"]

        update_response = client.put(
            "/users/me/agent-settings",
            json={
                "enabled": True,
                "allowed_sources": ["tasks", "knowledge_store"],
                "schedule_time": "07:30",
                "timezone": "UTC",
                "quiet_hours": None,
                "tone": "short",
            },
        )
        assert update_response.status_code == 200

        assert client.get("/users/4/agent-settings").status_code == 404
        assert (
            client.put(
                "/users/4/agent-settings",
                json={
                    "enabled": True,
                    "allowed_sources": [],
                    "schedule_time": "09:00",
                    "timezone": "UTC",
                    "quiet_hours": None,
                    "tone": "short",
                },
            ).status_code
            == 404
        )

        routing_db.expire_all()
        settings_a = routing_db.get(AgentSettings, as_user["id"])
        settings_b = routing_db.get(AgentSettings, 4)
        assert settings_a.enabled is True
        assert settings_a.allowed_sources == ["tasks", "knowledge_store"]
        assert settings_b.enabled is False
        assert settings_b.allowed_sources == ["conversations"]
        assert settings_b.schedule_time == time(10, 0)
        assert settings_b.timezone == "Europe/Paris"
        assert settings_b.quiet_hours == {"start": "22:00:00", "end": "08:00:00"}
        assert settings_b.tone == ToneEnum.DETAILED

    def test_admin_can_update_only_their_own_agent_settings(self, make_client, mock_db, as_admin):
        admin_settings = SimpleNamespace(
            enabled=False,
            allowed_sources=[],
            schedule_time=time(9, 0),
            timezone="UTC",
            quiet_hours=None,
            tone=ToneEnum.DETAILED,
        )
        mock_db.get.return_value = admin_settings
        client = make_client(router, current_user=as_admin)

        own_settings_response = client.put(
            "/users/me/agent-settings",
            json={
                "enabled": True,
                "allowed_sources": [],
                "schedule_time": "09:00",
                "timezone": "UTC",
                "quiet_hours": None,
                "tone": "short",
            },
        )
        target_settings_response = client.put(
            "/users/2/agent-settings",
            json={
                "enabled": True,
                "allowed_sources": [],
                "schedule_time": "09:00",
                "timezone": "UTC",
                "quiet_hours": None,
                "tone": "short",
            },
        )

        assert own_settings_response.status_code == 200
        assert admin_settings.enabled is True
        assert admin_settings.tone == ToneEnum.SHORT
        assert target_settings_response.status_code == 404
        mock_db.get.assert_called_once_with(AgentSettings, as_admin["id"])

    def test_put_hides_database_error_details(self, make_client, mock_db, as_user):
        mock_db.get.return_value = SimpleNamespace(
            enabled=False,
            allowed_sources=[],
            schedule_time=time(9, 0),
            timezone="UTC",
            quiet_hours=None,
            tone=ToneEnum.DETAILED,
        )
        mock_db.commit.side_effect = SQLAlchemyError("private database detail")
        client = make_client(router, current_user=as_user)

        response = client.put(
            "/users/me/agent-settings",
            json={
                "enabled": True,
                "allowed_sources": [],
                "schedule_time": "09:30",
                "timezone": "UTC",
                "quiet_hours": None,
                "tone": "short",
            },
        )

        assert response.status_code == 500
        assert "private database detail" not in response.text
        mock_db.rollback.assert_called_once()


class TestUserUpdateRole:
    def test_admin_can_promote_a_user(self, make_client, mock_db, as_admin):
        target = MagicMock()
        # The handler does two lookups: role-existence then user. side_effect
        # returns None (no existing role) then the user model.
        mock_db.query.return_value.filter.return_value.first.side_effect = [None, target]
        client = make_client(router, current_user=as_admin)
        r = client.post(
            "/users/update_role",
            json={"user_id": "target-id", "new_role": "admin"},
        )
        assert r.status_code == 200

    def test_update_role_returns_404_when_user_missing(self, make_client, mock_db, as_admin):
        mock_db.query.return_value.filter.return_value.first.side_effect = [None, None]
        client = make_client(router, current_user=as_admin)
        r = client.post(
            "/users/update_role",
            json={"user_id": "ghost", "new_role": "admin"},
        )
        assert r.status_code == 404

    def test_update_role_hides_unexpected_database_error(self, make_client, mock_db, as_admin):
        mock_db.query.return_value.filter.return_value.first.side_effect = [None, MagicMock()]
        mock_db.commit.side_effect = RuntimeError("private database detail")
        client = make_client(router, current_user=as_admin)
        r = client.post("/users/update_role", json={"user_id": "target-id", "new_role": "admin"})
        assert r.status_code == 500
        assert "private database detail" not in r.text

    def test_admin_cannot_change_the_agent_account_role(
        self, make_client, mock_db, as_admin, monkeypatch
    ):
        monkeypatch.setattr("users.routes.settings.super_agent_username", "agent")
        client = make_client(router, current_user=as_admin)

        response = client.post(
            "/users/update_role",
            json={"user_id": "agent", "new_role": "admin"},
        )

        assert response.status_code == 403
        mock_db.query.assert_not_called()

    @pytest.mark.parametrize("new_role", ["user", "manager", "admin"])
    def test_admin_cannot_change_their_own_role(self, make_client, mock_db, as_admin, new_role):
        # Issue #157: the web client keeps the role read at login, and the
        # last admin could lock everyone out, so self-changes are refused.
        client = make_client(router, current_user=as_admin)

        response = client.post(
            "/users/update_role",
            json={"user_id": as_admin["username"], "new_role": new_role},
        )

        assert response.status_code == 403
        assert response.json()["detail"] == "Cannot change your own role"
        mock_db.query.assert_not_called()
        mock_db.commit.assert_not_called()

    @pytest.mark.parametrize("bad_role", ["root", "", "ADMIN", "xx"])
    def test_update_role_rejects_invalid_role_string(
        self, make_client, mock_db, as_admin, bad_role
    ):
        client = make_client(router, current_user=as_admin)
        r = client.post(
            "/users/update_role",
            json={"user_id": "target-id", "new_role": bad_role},
        )
        assert r.status_code == 422  # Pydantic Role(str, Enum) validation


class TestUserActiveStatus:
    def test_admin_can_suspend_a_user(self, make_client, mock_db, as_admin):
        target = MagicMock(
            id=2,
            username="target",
            role="user",
            is_active=True,
        )
        mock_db.query.return_value.filter.return_value.first.return_value = target
        client = make_client(router, current_user=as_admin)

        response = client.patch(
            "/users/2/active",
            json={"is_active": False},
        )

        assert response.status_code == 200
        assert response.json()["is_active"] is False
        mock_db.commit.assert_called_once()

    @patch("users.routes.enforce_user_reactivation_license")
    def test_admin_can_reactivate_a_user(self, mock_enforce, make_client, mock_db, as_admin):
        target = MagicMock(
            id=2,
            username="target",
            role="user",
            is_active=False,
        )
        mock_db.query.return_value.filter.return_value.first.return_value = target
        client = make_client(router, current_user=as_admin)
        client.app.state.license = LicenseCheck(state=LicenseState.VALID)

        response = client.patch(
            "/users/2/active",
            json={"is_active": True},
        )

        assert response.status_code == 200
        assert response.json()["is_active"] is True
        mock_enforce.assert_called_once_with(client.app.state.license, mock_db)
        mock_db.commit.assert_called_once()

    def test_admin_cannot_suspend_self(self, make_client, mock_db, as_admin):
        target = MagicMock(
            id=as_admin["id"],
            username=as_admin["username"],
            role="admin",
            is_active=True,
        )
        mock_db.query.return_value.filter.return_value.first.return_value = target
        client = make_client(router, current_user=as_admin)

        response = client.patch(
            f"/users/{as_admin['id']}/active",
            json={"is_active": False},
        )

        assert response.status_code == 403
        mock_db.commit.assert_not_called()

    def test_configured_superuser_is_protected_when_name_is_not_admin(
        self, make_client, mock_db, as_admin, monkeypatch
    ):
        monkeypatch.setattr("users.routes.settings.super_user_username", "root-user")
        target = MagicMock(id=42, username="root-user", role="admin", is_active=True)
        mock_db.query.return_value.filter.return_value.first.return_value = target
        client = make_client(router, current_user=as_admin)

        response = client.patch("/users/42/active", json={"is_active": False})

        assert response.status_code == 403
        mock_db.commit.assert_not_called()


class TestUserSelfService:
    @patch("users.routes.modify_user_password", return_value=True)
    def test_password_change_with_valid_payload(self, _mod, make_client, as_user):
        client = make_client(router, current_user=as_user)
        r = client.post(
            "/users/me/password_modification",
            json={"old_password": "Olds3cret!", "new_password": "News3cret!"},
        )
        assert r.status_code == 200

    @pytest.mark.parametrize("body", [{"old_password": "x"}, {"new_password": "y"}, {}])
    def test_password_change_rejects_invalid_body(self, make_client, as_user, body):
        client = make_client(router, current_user=as_user)
        r = client.post("/users/me/password_modification", json=body)
        assert r.status_code == 422  # Pydantic rejects missing fields

    @patch("users.routes.modify_user_username", return_value=True)
    def test_username_change_returns_200_on_success(self, _mod, make_client, as_user):
        client = make_client(router, current_user=as_user)
        r = client.post("/users/me/username_modification/newname")
        assert r.status_code == 200


class TestUserDelete:
    @patch("users.routes.delete_user_tool", return_value={"message": "deleted"})
    def test_admin_can_delete_a_user(self, mock_del, make_client, as_admin):
        # Targeting user_id != admin's id (admin has id=1, we delete id=99)
        client = make_client(router, current_user=as_admin)
        r = client.delete("/users/99")
        assert r.status_code == 200
        mock_del.assert_called_once()

    def test_delete_returns_403_when_targeting_self(self, make_client, as_admin):
        # as_admin has id=1; deleting /users/1 hits the self-check guard.
        client = make_client(router, current_user=as_admin)
        r = client.delete(f"/users/{as_admin['id']}")
        assert r.status_code == 403


class TestLicenseUpload:
    @pytest.fixture(autouse=True)
    def production_mode(self, monkeypatch):
        # These cases cover the real signed-licence path, which needs an
        # explicit HORUS_LICENSE_MODE=production since development became the
        # default. Tests that need more settings replace this namespace.
        monkeypatch.setattr("licensing.routes.settings", SimpleNamespace(license_mode="production"))

    def test_admin_can_read_license_status_and_site_id(self, make_client, as_admin, mock_db):
        mock_db.query.return_value.filter.return_value.count.return_value = 0
        client = make_client(license_router, current_user=as_admin)
        client.app.state.license = LicenseCheck(
            state=LicenseState.INVALID,
            reason="Public key configuration is invalid",
        )
        with patch("licensing.routes.get_or_create_site_id", return_value="site-id"):
            response = client.get("/license/status")

        assert response.status_code == 200
        assert response.json() == {
            "site_id": "site-id",
            "state": "invalid",
            "reason": "Public key configuration is invalid",
            "license": None,
            "active_user_count": 0,
            "is_capped": False,
            "mode": "production",
        }

    def test_admin_can_read_verified_license_summary(self, make_client, as_admin, mock_db):
        mock_db.query.return_value.filter.return_value.count.return_value = 100
        claims = SimpleNamespace(
            license_id=UUID("018f0f6a-7b2c-7d5a-9b8c-0123456789ab"),
            license_type="commercial",
            customer_id=UUID("018f0f6a-7b2c-7d5a-9b8c-0123456789ac"),
            customer_name="Example Customer",
            site_ids=(UUID("018f0f6a-7b2c-7d5a-9b8c-0123456789ad"),),
            tier="team",
            user_cap=100,
            issued_at=datetime(2026, 10, 24, 12, tzinfo=UTC),
            valid_from=date(2026, 1, 1),
            valid_until=date(2026, 12, 31),
            grace_days=15,
            features=("core",),
            clock_reset_nonce=UUID("018f0f6a-7b2c-7d5a-9b8c-0123456789ae"),
        )
        client = make_client(license_router, current_user=as_admin)
        client.app.state.license = LicenseCheck(
            state=LicenseState.VALID,
            claims=claims,
        )
        with patch(
            "licensing.routes.get_or_create_site_id",
            return_value="018f0f6a-7b2c-7d5a-9b8c-0123456789ad",
        ):
            response = client.get("/license/status")

        assert response.status_code == 200
        assert response.json() == {
            "site_id": "018f0f6a-7b2c-7d5a-9b8c-0123456789ad",
            "state": "valid",
            "reason": None,
            "active_user_count": 100,
            "is_capped": True,
            "license": {
                "license_id": "018f0f6a-7b2c-7d5a-9b8c-0123456789ab",
                "license_type": "commercial",
                "customer_id": "018f0f6a-7b2c-7d5a-9b8c-0123456789ac",
                "customer_name": "Example Customer",
                "site_ids": ["018f0f6a-7b2c-7d5a-9b8c-0123456789ad"],
                "tier": "team",
                "user_cap": 100,
                "issued_at": "2026-10-24T12:00:00+00:00",
                "valid_from": "2026-01-01",
                "valid_until": "2026-12-31",
                "grace_days": 15,
                "features": ["core"],
            },
            "mode": "production",
        }

    def test_admin_can_install_a_valid_license(
        self, make_client, as_admin, mock_db, monkeypatch, tmp_path
    ):
        license_path = tmp_path / "license.jws"
        trusted_keys = {"test-key": b"\x00" * 32}
        monkeypatch.setattr(
            "licensing.routes.settings",
            SimpleNamespace(
                license_path=str(license_path),
                trusted_license_keys=trusted_keys,
                license_mode="production",
            ),
        )
        license_check = LicenseCheck(state=LicenseState.VALID)

        with (
            patch("licensing.routes.get_last_seen_clock", return_value=None),
            patch("licensing.routes.get_or_create_site_id", return_value="site-id"),
            patch("licensing.routes.advance_last_seen_clock") as advance_clock,
            patch("licensing.routes.verify_license", return_value=license_check) as verify,
            patch(
                "licensing.routes.editing_license_file",
                side_effect=lambda content: license_path.write_bytes(content),
            ),
        ):
            client = make_client(license_router, current_user=as_admin)
            response = client.post(
                "/license/upload",
                files={"file": ("license.jws", b"signed-license")},
            )

        assert response.status_code == 200
        assert response.json() == {
            "message": "License installed successfully",
            "state": "valid",
        }
        assert license_path.read_bytes() == b"signed-license"
        verify.assert_called_once()
        assert verify.call_args.kwargs["trusted_keys"] == trusted_keys
        advance_clock.assert_called_once_with(mock_db, verify.call_args.kwargs["now"])

    def test_invalid_public_key_configuration_has_actionable_error(
        self, make_client, as_admin, monkeypatch, tmp_path
    ):
        license_path = tmp_path / "license.jws"

        class InvalidLicenseSettings:
            def __init__(self):
                self.license_path = str(license_path)
                self.license_mode = "production"

            @property
            def trusted_license_keys(self):
                raise ValueError(
                    "HORUS_LICENSE_PUBKEY_HEX must be a hexadecimal Ed25519 public key."
                )

        monkeypatch.setattr("licensing.routes.settings", InvalidLicenseSettings())
        with (
            patch("licensing.routes.get_last_seen_clock", return_value=None),
            patch("licensing.routes.get_or_create_site_id", return_value="site-id"),
            patch("licensing.routes.verify_license") as verify,
        ):
            client = make_client(license_router, current_user=as_admin)
            response = client.post(
                "/license/upload",
                files={"file": ("license.jws", b"signed-license")},
            )

        assert response.status_code == 500
        assert "HORUS_LICENSE_PUBKEY_HEX" in response.json()["detail"]
        assert "hexadecimal Ed25519 public key" not in response.text
        assert not license_path.exists()
        verify.assert_not_called()

    def test_invalid_license_is_not_installed(self, make_client, as_admin, monkeypatch, tmp_path):
        license_path = tmp_path / "license.jws"
        monkeypatch.setattr(
            "licensing.routes.settings",
            SimpleNamespace(
                license_path=str(license_path),
                trusted_license_keys={"test-key": b"\x00" * 32},
                license_mode="production",
            ),
        )

        with (
            patch("licensing.routes.get_last_seen_clock", return_value=None),
            patch("licensing.routes.get_or_create_site_id", return_value="site-id"),
            patch("licensing.routes.advance_last_seen_clock") as advance_clock,
            patch(
                "licensing.routes.verify_license",
                return_value=LicenseCheck(
                    state=LicenseState.INVALID,
                    reason="Invalid signature",
                ),
            ),
        ):
            client = make_client(license_router, current_user=as_admin)
            response = client.post(
                "/license/upload",
                files={"file": ("license.jws", b"invalid-license")},
            )

        assert response.status_code == 400
        assert not license_path.exists()
        advance_clock.assert_not_called()

    def test_replayed_reset_nonce_does_not_replace_existing_license(
        self, make_client, as_admin, monkeypatch, tmp_path
    ):
        license_path = tmp_path / "license.jws"
        original_license = b"currently-installed-license"
        license_path.write_bytes(original_license)
        monkeypatch.setattr(
            "licensing.routes.settings",
            SimpleNamespace(
                license_path=str(license_path),
                trusted_license_keys={"test-key": b"\x00" * 32},
                license_mode="production",
            ),
        )
        rollback_check = LicenseCheck(
            state=LicenseState.CLOCK_ROLLBACK,
            claims=SimpleNamespace(clock_reset_nonce=UUID("018f0f6a-7b2c-7d5a-9b8c-0123456789ab")),
        )

        with (
            patch("licensing.routes.get_last_seen_clock", return_value=None),
            patch("licensing.routes.get_or_create_site_id", return_value="site-id"),
            patch("licensing.routes.verify_license", return_value=rollback_check),
            patch("licensing.routes.consume_reset_nonce", return_value=False) as consume,
            patch("licensing.routes.force_reset_last_seen_clock") as reset_clock,
            patch("licensing.routes.editing_license_file") as write_license,
        ):
            client = make_client(license_router, current_user=as_admin)
            response = client.post(
                "/license/upload",
                files={"file": ("license.jws", b"replayed-recovery-license")},
            )

        assert response.status_code == 400
        assert "already been used" in response.json()["detail"]
        assert license_path.read_bytes() == original_license
        consume.assert_called_once()
        reset_clock.assert_not_called()
        write_license.assert_not_called()

    def test_commit_failure_restores_existing_license_file(
        self, make_client, as_admin, mock_db, monkeypatch, tmp_path
    ):
        license_path = tmp_path / "license.jws"
        original_license = b"currently-installed-license"
        license_path.write_bytes(original_license)
        monkeypatch.setattr(
            "licensing.routes.settings",
            SimpleNamespace(
                license_path=str(license_path),
                trusted_license_keys={"test-key": b"\x00" * 32},
                license_mode="production",
            ),
        )
        rollback_check = LicenseCheck(
            state=LicenseState.CLOCK_ROLLBACK,
            claims=SimpleNamespace(clock_reset_nonce=UUID("018f0f6a-7b2c-7d5a-9b8c-0123456789ac")),
        )
        valid_check = LicenseCheck(state=LicenseState.VALID)

        def replace_license(content: bytes) -> None:
            license_path.write_bytes(content)

        mock_db.commit.side_effect = SQLAlchemyError("simulated commit failure")
        with (
            patch("licensing.routes.get_last_seen_clock", return_value=None),
            patch("licensing.routes.get_or_create_site_id", return_value="site-id"),
            patch(
                "licensing.routes.verify_license",
                side_effect=[rollback_check, valid_check],
            ),
            patch("licensing.routes.consume_reset_nonce", return_value=True),
            patch("licensing.routes.force_reset_last_seen_clock"),
            patch(
                "licensing.routes.editing_license_file",
                side_effect=replace_license,
            ) as write_license,
        ):
            client = make_client(license_router, current_user=as_admin)
            response = client.post(
                "/license/upload",
                files={"file": ("license.jws", b"new-recovery-license")},
            )

        assert response.status_code == 500
        assert license_path.read_bytes() == original_license
        assert write_license.call_count == 2
        mock_db.rollback.assert_called_once()

    def test_upload_rejects_files_over_the_size_limit(self, make_client, as_admin):
        with patch("licensing.routes.verify_license") as verify:
            client = make_client(license_router, current_user=as_admin)
            response = client.post(
                "/license/upload",
                files={"file": ("license.jws", b"x" * (16 * 1024 + 1))},
            )

        assert response.status_code == 413
        verify.assert_not_called()


class TestUserErrors:
    def test_unauthenticated_caller_is_rejected(self, make_client):
        client = make_client(router, current_user=None)
        for path in ("/users/users_list", "/users/me"):
            assert client.get(path).status_code == 401

    def test_update_role_rejects_user_role(self, make_client, as_user):
        client = make_client(router, current_user=as_user)
        r = client.post(
            "/users/update_role",
            json={"user_id": "x", "new_role": "admin"},
        )
        assert r.status_code == 403

    def test_delete_rejects_manager_role(self, make_client, as_manager):
        client = make_client(router, current_user=as_manager)
        r = client.delete("/users/99")
        assert r.status_code == 403

    def test_agent_role_is_denied_user_routes(self, make_client, mock_db, as_agent):
        client = make_client(router, current_user=as_agent)

        response = client.get("/users/users_list")

        assert response.status_code == 403
        mock_db.query.assert_not_called()

    def test_agent_role_is_denied_admin_routes(self, make_client, mock_db, as_agent):
        client = make_client(router, current_user=as_agent)

        response = client.post(
            "/users/update_role",
            json={"user_id": "target-user", "new_role": "admin"},
        )

        assert response.status_code == 403
        mock_db.query.assert_not_called()
