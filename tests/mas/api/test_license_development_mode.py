"""The built-in development licence (the default mode) gates nothing.

Production enforcement is covered by test_license_enforcement.py, test_auth.py
and unit/test_licensing_access.py, which set non-active states explicitly.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from licensing.access import enforce_user_reactivation_license
from licensing.development import (
    DEVELOPMENT_LICENSE_NAME,
    development_license_check,
    is_development_license,
)
from licensing.routes import router as license_router
from licensing.verification import LicenseCheck, LicenseState
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect

from agents.routes import router as agents_router
from auth.routes import router as auth_router
from chat.routes import router as chat_router
from db.models import Users
from tasks.routes import router as tasks_router


@pytest.fixture
def dev_client(make_client):
    def _factory(router, current_user=None):
        client = make_client(router, current_user=current_user)
        client.app.state.license = development_license_check()
        return client

    return _factory


def test_development_licence_is_valid_uncapped_and_named():
    check = development_license_check()

    assert check.state is LicenseState.VALID
    assert check.claims is not None
    assert check.claims.customer_name == DEVELOPMENT_LICENSE_NAME == "Development licence"
    assert check.claims.tier == "dev"
    assert check.claims.license_type == "development"
    assert check.claims.user_cap is None
    assert check.claims.valid_until.year == 9999
    assert "not for production" in check.reason
    assert "HORUS_LICENSE_MODE=production" in check.reason
    assert is_development_license(check)


def test_a_signed_licence_is_not_mistaken_for_the_development_licence():
    signed = LicenseCheck(
        state=LicenseState.VALID,
        claims=SimpleNamespace(license_type="commercial"),
    )
    assert not is_development_license(signed)
    assert not is_development_license(LicenseCheck(state=LicenseState.MISSING))
    assert not is_development_license(None)


def test_development_licence_allows_the_tasks_router(dev_client, mock_db, as_admin):
    mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
    response = dev_client(tasks_router, current_user=as_admin).get("/tasks/list")

    assert response.status_code != 403
    assert "License is not active" not in response.text


def test_development_licence_allows_the_agents_router(dev_client, mock_db, as_admin):
    mock_db.query.return_value.all.return_value = []
    response = dev_client(agents_router, current_user=as_admin).get("/agents/details/")

    assert response.status_code == 200


def test_production_missing_licence_still_blocks_the_agents_router(make_client, mock_db, as_admin):
    mock_db.query.return_value.all.return_value = []
    client = make_client(agents_router, current_user=as_admin)
    client.app.state.license = LicenseCheck(state=LicenseState.MISSING)

    assert client.get("/agents/details/").status_code == 403


def test_development_licence_lets_the_chat_socket_past_the_licence_gate():
    app = FastAPI()
    app.include_router(chat_router)
    app.state.license = development_license_check()
    client = TestClient(app)

    # No token: the licence gate passes, then authentication closes with 1008.
    # A licence refusal would be a 403 WebSocketDenialResponse instead.
    with pytest.raises(WebSocketDisconnect) as closed:
        with client.websocket_connect("/chat/1/"):
            pass

    assert not isinstance(closed.value, WebSocketDenialResponse)
    assert closed.value.code == 1008


def test_development_licence_allows_registration(dev_client):
    response = dev_client(auth_router).post(
        "/auth/register",
        json={"username": "fresh", "password": "Strongp@ss1!"},
    )

    assert response.status_code == 201


def test_development_licence_registration_ignores_any_user_count(dev_client, mock_db):
    mock_db.query.return_value.filter.return_value.count.return_value = 10_000
    response = dev_client(auth_router).post(
        "/auth/register",
        json={"username": "fresh", "password": "Strongp@ss1!"},
    )

    assert response.status_code == 201


def test_development_licence_allows_reactivation_with_many_active_users():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    engine = create_engine("sqlite://")
    Users.__table__.create(engine)
    with Session(engine) as db:
        db.add_all(
            [Users(username=f"u{i}", hashed_password="h", is_active=True) for i in range(150)]
        )
        db.commit()
        enforce_user_reactivation_license(development_license_check(), db)
    engine.dispose()


def test_license_status_reports_the_development_licence(dev_client, mock_db, as_admin):
    mock_db.query.return_value.filter.return_value.count.return_value = 3
    client = dev_client(license_router, current_user=as_admin)
    with patch("licensing.routes.get_or_create_site_id", return_value="site-id"):
        response = client.get("/license/status")

    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "valid"
    assert body["mode"] == "development"
    assert body["is_capped"] is False
    assert body["active_user_count"] == 3
    assert "not for production" in body["reason"]
    assert body["license"]["customer_name"] == "Development licence"
    assert body["license"]["tier"] == "dev"
    assert body["license"]["license_type"] == "development"
    assert body["license"]["user_cap"] is None
    assert body["license"]["valid_until"] == "9999-12-31"


def test_live_status_reports_the_development_licence(dev_client):
    response = dev_client(license_router).get("/license/live-status")

    assert response.status_code == 200
    assert response.json() == {
        "state": "valid",
        "warning_threshold_days": None,
        "tier": "dev",
        "features": ["core"],
        "mode": "development",
    }


def test_upload_is_refused_in_development_mode(make_client, as_admin, monkeypatch, tmp_path):
    monkeypatch.setattr(
        "licensing.routes.settings",
        SimpleNamespace(
            license_path=str(tmp_path / "licence.jws"),
            trusted_license_keys={},
            license_mode="development",
        ),
    )
    client = make_client(license_router, current_user=as_admin)
    response = client.post(
        "/license/upload",
        files={"file": ("license.jws", b"signed-license")},
    )

    assert response.status_code == 409
    assert "HORUS_LICENSE_MODE=production" in response.json()["detail"]
    assert not (tmp_path / "licence.jws").exists()


def test_upload_with_an_unknown_mode_is_a_configuration_error(
    make_client, as_admin, monkeypatch, tmp_path
):
    monkeypatch.setattr(
        "licensing.routes.settings",
        SimpleNamespace(
            license_path=str(tmp_path / "licence.jws"),
            trusted_license_keys={},
            license_mode="prodution",
        ),
    )
    client = make_client(license_router, current_user=as_admin)
    response = client.post(
        "/license/upload",
        files={"file": ("license.jws", b"signed-license")},
    )

    assert response.status_code == 500
    assert "HORUS_LICENSE_MODE" in response.json()["detail"]
    assert "prodution" not in response.text


def test_status_mode_is_none_when_the_setting_is_invalid(
    make_client, mock_db, as_admin, monkeypatch
):
    monkeypatch.setattr("licensing.routes.settings", SimpleNamespace(license_mode="prodution"))
    mock_db.query.return_value.filter.return_value.count.return_value = 0
    client = make_client(license_router, current_user=as_admin)
    client.app.state.license = LicenseCheck(state=LicenseState.INVALID, reason="bad mode")
    with patch("licensing.routes.get_or_create_site_id", return_value="site-id"):
        response = client.get("/license/status")

    assert response.status_code == 200
    assert response.json()["mode"] is None
