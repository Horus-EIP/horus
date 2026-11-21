import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from licensing.verification import LicenseState, verify_license

from scripts import issue_license
from unit.test_licensing import KEY_ID, NOW, SITE_ID, payload, public_key_bytes


def encrypted_key_file(path: Path, key: Ed25519PrivateKey, passphrase: bytes = b"test-passphrase"):
    path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.BestAvailableEncryption(passphrase),
        )
    )
    path.chmod(0o600)
    return passphrase


def test_offline_issuer_signs_and_verifies_claims():
    key = Ed25519PrivateKey.generate()
    token = issue_license.sign_license(
        payload(),
        key,
        KEY_ID,
        {KEY_ID: public_key_bytes(key)},
    )

    result = verify_license(
        token,
        {KEY_ID: public_key_bytes(key)},
        SITE_ID,
        now=NOW,
    )
    assert result.state is LicenseState.VALID


def test_signing_requires_private_key_for_trusted_key_id():
    with pytest.raises(ValueError, match="does not match"):
        issue_license.sign_license(
            payload(),
            Ed25519PrivateKey.generate(),
            KEY_ID,
            {KEY_ID: public_key_bytes(Ed25519PrivateKey.generate())},
        )


def test_issuer_rejects_already_expired_claims():
    key = Ed25519PrivateKey.generate()
    with pytest.raises(ValueError, match="claims failed verification"):
        issue_license.sign_license(
            payload(
                issued_at="2020-01-01T00:00:00Z",
                valid_from="2020-01-01",
                valid_until="2020-01-30",
            ),
            key,
            KEY_ID,
            {KEY_ID: public_key_bytes(key)},
        )


def test_rotation_keeps_old_key_until_retired():
    old_key = Ed25519PrivateKey.generate()
    new_key = Ed25519PrivateKey.generate()
    old_id, new_id = "issuer-v1", "issuer-v2"
    overlap = {old_id: public_key_bytes(old_key), new_id: public_key_bytes(new_key)}
    old_token = issue_license.sign_license(payload(), old_key, old_id, overlap)
    new_token = issue_license.sign_license(payload(), new_key, new_id, overlap)

    assert verify_license(old_token, overlap, SITE_ID, now=NOW).state is LicenseState.VALID
    assert verify_license(new_token, overlap, SITE_ID, now=NOW).state is LicenseState.VALID
    assert (
        verify_license(old_token, {new_id: overlap[new_id]}, SITE_ID, now=NOW).state
        is LicenseState.INVALID
    )


def test_issuer_requires_encrypted_owner_only_key_file(tmp_path):
    key_path = tmp_path / "issuer.pem"
    key = Ed25519PrivateKey.generate()
    passphrase = encrypted_key_file(key_path, key)

    loaded = issue_license.load_signing_key(key_path, passphrase)
    assert loaded.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    ) == public_key_bytes(key)

    key_path.chmod(0o644)
    with pytest.raises(ValueError, match="permissions"):
        issue_license.load_signing_key(key_path, passphrase)

    key_path.chmod(0o600)
    with pytest.raises(ValueError, match="passphrase"):
        issue_license.load_signing_key(key_path, b"wrong-passphrase")


def test_issuer_rejects_repository_paths():
    with pytest.raises(ValueError, match="outside the repository"):
        issue_license._outside_repository(Path("README.md"), "Signing key")


def test_issuer_cli_writes_new_verified_license_outside_repository(tmp_path, monkeypatch):
    key = Ed25519PrivateKey.generate()
    key_path = tmp_path / "issuer.pem"
    passphrase = encrypted_key_file(key_path, key)
    claims_path = tmp_path / "claims.json"
    output_path = tmp_path / "issued.jws"
    claims_path.write_text(json.dumps(payload()), encoding="utf-8")
    monkeypatch.setattr(issue_license, "getpass", lambda _prompt: passphrase.decode())
    monkeypatch.setattr(
        "licensing.config.PRODUCTION_LICENSE_KEYS",
        {KEY_ID: public_key_bytes(key)},
    )
    result = issue_license.main(
        [
            "--claims",
            str(claims_path),
            "--key",
            str(key_path),
            "--kid",
            KEY_ID,
            "--out",
            str(output_path),
        ]
    )

    assert result == 0
    assert output_path.stat().st_mode & 0o777 == 0o600
    assert (
        verify_license(
            output_path.read_text(encoding="ascii").strip(),
            {KEY_ID: public_key_bytes(key)},
            SITE_ID,
            now=NOW,
        ).state
        is LicenseState.VALID
    )
