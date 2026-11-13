"""Trusted signing-key configuration helpers for licence verification."""

import binascii
from pathlib import Path

from cryptography.hazmat.primitives import serialization

_KEYS_DIR = Path(__file__).with_name("keys")
PRODUCTION_LICENSE_KEYS: dict[str, bytes] = {
    "horus-prod-v1": serialization.load_pem_public_key(
        (_KEYS_DIR / "horus-prod-v1.pem").read_bytes()
    ).public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    ),
}


def trusted_license_keys(
    key_id: str,
    public_key_hex: str | None,
    mode: str = "production",
) -> dict[str, bytes]:
    """Build the Ed25519 key map used to verify compact licence JWS files."""
    if mode not in {"production", "development", "test"}:
        raise ValueError("HORUS_LICENSE_MODE must be production, development, or test.")
    if mode == "production":
        if public_key_hex and public_key_hex.strip():
            raise ValueError("HORUS_LICENSE_PUBKEY_HEX is only allowed in development or test mode.")
        return PRODUCTION_LICENSE_KEYS.copy()
    if public_key_hex is None or not public_key_hex.strip():
        return PRODUCTION_LICENSE_KEYS.copy()
    if not key_id.strip():
        raise ValueError("HORUS_LICENSE_KID must not be empty.")

    try:
        public_key = binascii.unhexlify(public_key_hex.strip())
    except (binascii.Error, ValueError) as exc:
        raise ValueError(
            "HORUS_LICENSE_PUBKEY_HEX must be a hexadecimal Ed25519 public key."
        ) from exc

    if len(public_key) != 32:
        raise ValueError(
            "HORUS_LICENSE_PUBKEY_HEX must decode to exactly 32 bytes."
        )
    return {**PRODUCTION_LICENSE_KEYS, key_id.strip(): public_key}
