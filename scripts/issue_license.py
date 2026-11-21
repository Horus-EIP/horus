#!/usr/bin/env python3
"""Issue a production Horus licence with an offline encrypted Ed25519 key."""

from __future__ import annotations

import argparse
import base64
import json
import os
import stat
import sys
from collections.abc import Mapping, Sequence
from getpass import getpass
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "src" / "services" / "mas"))


def _outside_repository(path: Path, label: str) -> Path:
    resolved = path.resolve()
    if resolved.is_relative_to(REPOSITORY_ROOT):
        raise ValueError(f"{label} must be stored outside the repository.")
    return resolved


def load_signing_key(path: Path, passphrase: bytes) -> Ed25519PrivateKey:
    """Load an encrypted, owner-only Ed25519 private key."""
    if os.name != "posix":
        raise ValueError("The offline issuer requires POSIX file-permission checks.")
    directory_mode = stat.S_IMODE(path.parent.stat().st_mode)
    if directory_mode & 0o077:
        raise ValueError(
            f"Signing-key directory permissions must be 0700 or stricter; "
            f"found {directory_mode:04o}."
        )
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        raise ValueError(f"Signing key permissions must be 0600 or stricter; found {mode:04o}.")
    key_data = path.read_bytes()
    if not key_data.startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----"):
        raise ValueError("Signing key must be an encrypted PKCS#8 PEM file.")
    try:
        key = serialization.load_pem_private_key(key_data, password=passphrase)
    except (TypeError, ValueError) as exc:
        raise ValueError("Could not decrypt the signing key; check its passphrase.") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Signing key must use Ed25519.")
    return key


def _base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def sign_license(
    claims: dict[str, object],
    private_key: Ed25519PrivateKey,
    key_id: str,
    trusted_keys: Mapping[str, bytes],
) -> str:
    """Sign valid claims only when the private key matches the trusted key ID."""
    if not key_id or key_id != key_id.strip():
        raise ValueError("key_id must be non-empty and contain no surrounding whitespace.")
    trusted_key = trusted_keys.get(key_id)
    if trusted_key is None:
        raise ValueError(f"Key ID {key_id!r} is not in the production trusted-key set.")
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    if public_key != trusted_key:
        raise ValueError(f"Signing key does not match trusted key ID {key_id!r}.")

    header = {"alg": "EdDSA", "kid": key_id, "typ": "HORUS-LICENSE"}
    header_segment = _base64url(
        json.dumps(header, separators=(",", ":"), allow_nan=False).encode("utf-8")
    )
    payload_segment = _base64url(
        json.dumps(claims, separators=(",", ":"), allow_nan=False).encode("utf-8")
    )
    signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
    token = f"{header_segment}.{payload_segment}.{_base64url(private_key.sign(signing_input))}"

    from licensing.verification import LicenseState, verify_license

    site_ids = claims.get("site_ids")
    if not isinstance(site_ids, list) or not site_ids:
        raise ValueError("claims.site_ids must contain at least one installation UUID.")
    check = verify_license(token, trusted_keys, site_ids[0])
    if check.claims is None or check.state not in {
        LicenseState.VALID,
        LicenseState.WARNING,
        LicenseState.NOT_YET_VALID,
    }:
        raise ValueError(f"Licence claims failed verification: {check.reason}")
    return token


def _load_claims(path: Path) -> dict[str, object]:
    def reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Claims JSON contains duplicate key {key!r}.")
            result[key] = value
        return result

    claims = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=reject_duplicate_keys)
    if not isinstance(claims, dict):
        raise ValueError("Claims JSON must be an object.")
    return claims


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Issue a production licence using an encrypted offline Ed25519 key."
    )
    parser.add_argument(
        "--claims", required=True, type=Path, help="Claims JSON stored outside the repository."
    )
    parser.add_argument(
        "--key",
        required=True,
        type=Path,
        help="Encrypted PKCS#8 PEM key stored outside the repository.",
    )
    parser.add_argument("--kid", required=True, help="Key ID from the production trust set.")
    parser.add_argument(
        "--out", required=True, type=Path, help="New JWS output path outside the repository."
    )
    args = parser.parse_args(argv)

    try:
        claims_path = _outside_repository(args.claims, "Claims file")
        key_path = _outside_repository(args.key, "Signing key")
        output_path = _outside_repository(args.out, "Licence output")
        from licensing.config import PRODUCTION_LICENSE_KEYS

        private_key = load_signing_key(key_path, getpass("Issuer key passphrase: ").encode("utf-8"))
        token = sign_license(
            _load_claims(claims_path),
            private_key,
            args.kid,
            PRODUCTION_LICENSE_KEYS,
        )
        descriptor = os.open(
            output_path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
        with os.fdopen(descriptor, "w", encoding="ascii") as output:
            output.write(token)
            output.write("\n")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    print(f"Signed licence written to {output_path}")
    print(f"Key ID: {args.kid}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
