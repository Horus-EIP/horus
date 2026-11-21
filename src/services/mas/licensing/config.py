"""Trusted signing-key configuration helpers for licence verification."""

import binascii

PRODUCTION_LICENSE_KEYS: dict[str, bytes] = {}

PRODUCTION_MODE = "production"
DEVELOPMENT_MODE = "development"
TEST_MODE = "test"
LICENSE_MODES = frozenset({PRODUCTION_MODE, DEVELOPMENT_MODE, TEST_MODE})
# The 0.1.x builds ship with the built-in development licence. Real
# enforcement needs an explicit HORUS_LICENSE_MODE=production.
DEFAULT_LICENSE_MODE = DEVELOPMENT_MODE


def resolve_license_mode(mode: str | None) -> str:
    """Return the normalised licence mode; unset or blank means the default.

    An unknown value raises ``ValueError``: a typo never falls back to the
    development licence, so the caller fails closed.
    """
    if mode is None or not str(mode).strip():
        return DEFAULT_LICENSE_MODE
    normalised = str(mode).strip().lower()
    if normalised not in LICENSE_MODES:
        raise ValueError("HORUS_LICENSE_MODE must be production, development, or test.")
    return normalised


def trusted_license_keys(
    key_id: str,
    public_key_hex: str | None,
    mode: str | None = PRODUCTION_MODE,
) -> dict[str, bytes]:
    """Build the Ed25519 key map used to verify compact licence JWS files."""
    mode = resolve_license_mode(mode)
    if mode == PRODUCTION_MODE:
        if public_key_hex and public_key_hex.strip():
            raise ValueError(
                "HORUS_LICENSE_PUBKEY_HEX is only allowed in development or test mode."
            )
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
        raise ValueError("HORUS_LICENSE_PUBKEY_HEX must decode to exactly 32 bytes.")
    return {**PRODUCTION_LICENSE_KEYS, key_id.strip(): public_key}
