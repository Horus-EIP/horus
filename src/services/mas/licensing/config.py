"""Trusted signing-key configuration helpers for licence verification."""

import binascii

PRODUCTION_LICENSE_KEYS: dict[str, bytes] = {
    "horus-prod-v1": bytes.fromhex(
        "7ce28fadf9a199bb50aaf6095402362bbb23577941f15a4b40379d9b08cd4829"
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
