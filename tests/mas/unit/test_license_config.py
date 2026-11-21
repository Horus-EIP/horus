import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from licensing.config import (
    DEFAULT_LICENSE_MODE,
    PRODUCTION_LICENSE_KEYS,
    resolve_license_mode,
    trusted_license_keys,
)
from licensing.models import GlobalConfig
from licensing.site import get_or_create_site_id
from licensing.verification import LicenseState, verify_license
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from core.config import Settings
from db.database import Base
from unit.test_licensing import KEY_ID, NOW, SITE_ID, public_key_bytes, sign


def make_settings(**overrides):
    values = {
        "postgres_user": "horus",
        "postgres_password": "db-password",
        "postgres_db": "horus",
        "jwt_secret_key": "test-secret",
        "super_user_username": "admin",
        "super_user_password": "admin-password",
        "redis_password": "redis-password",
        "_env_file": None,
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[GlobalConfig.__table__])
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_site_id_is_generated_once_and_persisted(db_session):
    first = get_or_create_site_id(db_session)
    db_session.expire_all()
    second = get_or_create_site_id(db_session)

    assert uuid.UUID(first)
    assert second == first
    assert db_session.query(GlobalConfig).count() == 1


def test_configured_license_public_key_is_returned_as_raw_bytes():
    settings = make_settings(
        HORUS_LICENSE_KID="deployment-key",
        HORUS_LICENSE_PUBKEY_HEX="ab" * 32,
        HORUS_LICENSE_MODE="test",
    )

    assert settings.trusted_license_keys == {
        **PRODUCTION_LICENSE_KEYS,
        "deployment-key": bytes.fromhex("ab" * 32),
    }


def test_production_has_no_unapproved_issuer_keys():
    keys = make_settings(HORUS_LICENSE_MODE="production").trusted_license_keys
    assert keys == {}
    assert keys == PRODUCTION_LICENSE_KEYS
    assert keys is not PRODUCTION_LICENSE_KEYS


@pytest.mark.parametrize("public_key", ["not-hex", "ab" * 31, "ab" * 33])
def test_invalid_public_key_configuration_is_rejected(public_key):
    settings = make_settings(HORUS_LICENSE_PUBKEY_HEX=public_key, HORUS_LICENSE_MODE="test")

    with pytest.raises(ValueError, match="HORUS_LICENSE_PUBKEY_HEX"):
        _ = settings.trusted_license_keys


def test_license_path_reads_horus_environment_alias():
    settings = make_settings(HORUS_LICENSE_PATH="/run/horus/licence.jws")

    assert settings.license_path == "/run/horus/licence.jws"


def test_production_rejects_environment_key():
    settings = make_settings(HORUS_LICENSE_PUBKEY_HEX="ab" * 32, HORUS_LICENSE_MODE="production")
    with pytest.raises(ValueError, match="only allowed"):
        _ = settings.trusted_license_keys


def test_generated_test_license_is_not_trusted_in_production():
    private_key = Ed25519PrivateKey.generate()
    token = sign(private_key)
    test_key = public_key_bytes(private_key)
    assert (
        verify_license(token, make_settings().trusted_license_keys, SITE_ID, now=NOW).state
        is LicenseState.INVALID
    )
    settings = make_settings(
        HORUS_LICENSE_MODE="test",
        HORUS_LICENSE_KID=KEY_ID,
        HORUS_LICENSE_PUBKEY_HEX=test_key.hex(),
    )
    assert (
        verify_license(token, settings.trusted_license_keys, SITE_ID, now=NOW).state
        is LicenseState.VALID
    )


def test_untrusted_signature_with_production_key_id_is_rejected():
    private_key = Ed25519PrivateKey.generate()
    token = sign(
        private_key,
        header={"alg": "EdDSA", "kid": "horus-prod-v1", "typ": "HORUS-LICENSE"},
    )
    assert (
        verify_license(token, make_settings().trusted_license_keys, SITE_ID, now=NOW).state
        is LicenseState.INVALID
    )


def test_unknown_mode_is_rejected():
    settings = make_settings(HORUS_LICENSE_MODE="prodution")
    with pytest.raises(ValueError, match="HORUS_LICENSE_MODE"):
        _ = settings.trusted_license_keys


def test_default_license_path_matches_compose():
    assert make_settings().license_path == "/run/horus/license/licence.jws"


def test_default_license_mode_is_development(monkeypatch):
    monkeypatch.delenv("HORUS_LICENSE_MODE", raising=False)
    assert DEFAULT_LICENSE_MODE == "development"
    assert make_settings().license_mode == "development"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "development"),
        ("", "development"),
        ("   ", "development"),
        ("development", "development"),
        ("production", "production"),
        (" Production ", "production"),
        ("TEST", "test"),
    ],
)
def test_license_mode_parsing(value, expected):
    assert resolve_license_mode(value) == expected


@pytest.mark.parametrize("value", ["prodution", "dev", "open", "off", "prod"])
def test_unknown_license_mode_never_falls_back_to_development(value):
    with pytest.raises(ValueError, match="HORUS_LICENSE_MODE"):
        resolve_license_mode(value)


def test_explicit_production_mode_is_kept():
    settings = make_settings(HORUS_LICENSE_MODE="production")
    assert resolve_license_mode(settings.license_mode) == "production"


def test_development_mode_trusts_no_issuer_key_by_default():
    assert trusted_license_keys("horus-prod-v1", None, "development") == {}


def test_trusted_keys_without_a_mode_argument_stay_production():
    with pytest.raises(ValueError, match="only allowed"):
        trusted_license_keys("kid", "ab" * 32)
