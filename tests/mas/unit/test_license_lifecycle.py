import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from licensing import lifecycle
from licensing.clock import get_last_seen_clock
from licensing.models import GlobalConfig, LicenseClockState
from licensing.verification import LicenseState
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from db.database import Base
from unit.test_licensing import KEY_ID, NOW, SITE_ID, payload, public_key_bytes, sign


@pytest.fixture
def license_environment(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'license.db'}")
    Base.metadata.create_all(engine, tables=[GlobalConfig.__table__, LicenseClockState.__table__])
    sessions = sessionmaker(bind=engine)
    with sessions.begin() as db:
        db.add(GlobalConfig(id=1, site_id=SITE_ID))
    key = Ed25519PrivateKey.generate()
    path = tmp_path / "licence.jws"
    path.write_text(sign(key, payload(valid_until="2026-10-24")), encoding="ascii")
    monkeypatch.setattr(lifecycle, "SessionLocal", sessions)
    monkeypatch.setattr(
        lifecycle,
        "settings",
        SimpleNamespace(
            license_path=str(path),
            trusted_license_keys={KEY_ID: public_key_bytes(key)},
            license_mode="production",
        ),
    )
    yield sessions
    engine.dispose()


def test_initialize_commits_and_detects_clock_rollback(license_environment):
    with patch.object(lifecycle, "datetime") as clock:
        clock.now.return_value = NOW
        assert lifecycle.initialize_license_state().state is LicenseState.WARNING
        with license_environment() as db:
            assert get_last_seen_clock(db).replace(tzinfo=UTC) == NOW
        clock.now.return_value = NOW - timedelta(hours=49)
        assert lifecycle.initialize_license_state().state is LicenseState.CLOCK_ROLLBACK
        with license_environment() as db:
            assert get_last_seen_clock(db).replace(tzinfo=UTC) == NOW


@pytest.mark.asyncio
async def test_hourly_refresh_moves_through_expiry_states(license_environment, monkeypatch):
    app = SimpleNamespace(state=SimpleNamespace())
    times = iter(
        [
            datetime(2026, 10, 25, tzinfo=UTC),
            datetime(2026, 11, 9, tzinfo=UTC),
        ]
    )
    seen = []
    with patch.object(lifecycle, "datetime") as clock:
        clock.now.return_value = NOW
        app.state.license = lifecycle.initialize_license_state()
        assert app.state.license.state is LicenseState.WARNING

        async def advance(seconds):
            assert seconds == 3600
            seen.append(app.state.license.state)
            try:
                clock.now.return_value = next(times)
            except StopIteration:
                raise asyncio.CancelledError from None

        monkeypatch.setattr(lifecycle.asyncio, "sleep", advance)
        with pytest.raises(asyncio.CancelledError):
            await lifecycle.refresh_license_state(app)
        assert seen == [LicenseState.WARNING, LicenseState.GRACE, LicenseState.RESTRICTED]
        assert app.state.license.state is LicenseState.RESTRICTED
        with license_environment() as db:
            assert get_last_seen_clock(db).replace(tzinfo=UTC) == datetime(2026, 11, 9, tzinfo=UTC)


def _broken_session_factory():
    raise RuntimeError("database unavailable")


@pytest.fixture
def empty_database(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'empty.db'}")
    Base.metadata.create_all(engine, tables=[GlobalConfig.__table__, LicenseClockState.__table__])
    sessions = sessionmaker(bind=engine)
    monkeypatch.setattr(lifecycle, "SessionLocal", sessions)
    yield sessions
    engine.dispose()


@pytest.mark.parametrize("mode", [None, "", "development", " Development "])
def test_development_mode_returns_the_development_licence_even_without_a_database(
    monkeypatch, tmp_path, mode
):
    monkeypatch.setattr(lifecycle, "SessionLocal", _broken_session_factory)
    monkeypatch.setattr(
        lifecycle,
        "settings",
        SimpleNamespace(
            license_path=str(tmp_path / "absent.jws"),
            trusted_license_keys={},
            license_mode=mode,
        ),
    )
    check = lifecycle.initialize_license_state()

    assert check.state is LicenseState.VALID
    assert check.claims.customer_name == "Development licence"
    assert check.claims.tier == "dev"
    assert check.claims.user_cap is None


def test_settings_without_a_mode_use_the_development_default(monkeypatch):
    monkeypatch.setattr(lifecycle, "SessionLocal", _broken_session_factory)
    monkeypatch.setattr(lifecycle, "settings", SimpleNamespace())

    assert lifecycle.initialize_license_state().claims.tier == "dev"


def test_development_mode_logs_that_it_is_not_for_production(empty_database, monkeypatch):
    monkeypatch.setattr(lifecycle, "settings", SimpleNamespace(license_mode="development"))
    with patch.object(lifecycle, "logger") as logger:
        lifecycle.initialize_license_state()

    logger.warning.assert_called_once()
    message = logger.warning.call_args.args[0]
    assert "Development licence" in message
    assert "not for production" in message
    assert "HORUS_LICENSE_MODE=production" in message


def test_development_mode_creates_the_site_id_and_leaves_the_clock_alone(
    empty_database, monkeypatch, tmp_path
):
    monkeypatch.setattr(
        lifecycle,
        "settings",
        SimpleNamespace(license_path=str(tmp_path / "absent.jws"), license_mode="development"),
    )

    check = lifecycle.initialize_license_state()

    assert check.state is LicenseState.VALID
    assert check.claims.tier == "dev"
    with empty_database() as db:
        config = db.query(GlobalConfig).filter_by(id=1).one()
        site_id = config.site_id
        assert site_id
        assert get_last_seen_clock(db) is None

    lifecycle.initialize_license_state()
    with empty_database() as db:
        assert db.query(GlobalConfig).filter_by(id=1).one().site_id == site_id


def test_development_mode_keeps_an_existing_site_id(license_environment, monkeypatch):
    monkeypatch.setattr(lifecycle, "settings", SimpleNamespace(license_mode="development"))

    assert lifecycle.initialize_license_state().state is LicenseState.VALID
    with license_environment() as db:
        assert db.query(GlobalConfig).filter_by(id=1).one().site_id == SITE_ID


def test_development_mode_logs_a_site_id_failure_and_stays_valid(monkeypatch):
    monkeypatch.setattr(lifecycle, "SessionLocal", _broken_session_factory)
    monkeypatch.setattr(lifecycle, "settings", SimpleNamespace(license_mode="development"))
    with patch.object(lifecycle, "logger") as logger:
        check = lifecycle.initialize_license_state()

    assert check.state is LicenseState.VALID
    assert "site ID" in logger.warning.call_args.args[0]
    logger.error.assert_not_called()


def test_production_mode_creates_the_site_id_as_before(empty_database, monkeypatch, tmp_path):
    monkeypatch.setattr(
        lifecycle,
        "settings",
        SimpleNamespace(
            license_path=str(tmp_path / "absent.jws"),
            trusted_license_keys={},
            license_mode="production",
        ),
    )

    assert lifecycle.initialize_license_state().state is LicenseState.MISSING
    with empty_database() as db:
        assert db.query(GlobalConfig).filter_by(id=1).one().site_id


def test_explicit_production_mode_without_a_file_is_missing(
    license_environment, monkeypatch, tmp_path
):
    absent = SimpleNamespace(
        license_path=str(tmp_path / "absent.jws"),
        trusted_license_keys={},
        license_mode="production",
    )
    monkeypatch.setattr(lifecycle, "settings", absent)

    assert lifecycle.initialize_license_state().state is LicenseState.MISSING


@pytest.mark.parametrize("mode", ["prodution", "open", "dev"])
def test_unknown_mode_fails_closed(monkeypatch, mode):
    monkeypatch.setattr(lifecycle, "SessionLocal", _broken_session_factory)
    monkeypatch.setattr(lifecycle, "settings", SimpleNamespace(license_mode=mode))

    check = lifecycle.initialize_license_state()

    assert check.state is LicenseState.INVALID
    assert "HORUS_LICENSE_MODE" in check.reason


@pytest.mark.asyncio
async def test_hourly_refresh_keeps_the_development_licence(monkeypatch):
    monkeypatch.setattr(lifecycle, "SessionLocal", _broken_session_factory)
    monkeypatch.setattr(lifecycle, "settings", SimpleNamespace(license_mode="development"))
    app = SimpleNamespace(state=SimpleNamespace(license=lifecycle.initialize_license_state()))
    calls = []

    async def one_hour(seconds):
        calls.append(seconds)
        if len(calls) > 2:
            raise asyncio.CancelledError

    monkeypatch.setattr(lifecycle.asyncio, "sleep", one_hour)
    with pytest.raises(asyncio.CancelledError):
        await lifecycle.refresh_license_state(app)

    assert calls == [3600, 3600, 3600]
    assert app.state.license.state is LicenseState.VALID
    assert app.state.license.claims.tier == "dev"
