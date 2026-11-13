"""Passlib-compatible bcrypt credential hashing helpers."""

from bcrypt import checkpw, gensalt, hashpw


def hash_credential(value: str) -> str:
    """Hash the first 72 UTF-8 bytes, as legacy Passlib bcrypt did."""
    return hashpw(value.encode("utf-8")[:72], gensalt()).decode("ascii")


def verify_credential(value: str, stored_hash: str | bytes) -> bool:
    """Verify a bcrypt hash without changing the stored credential."""
    try:
        hashed = (
            stored_hash.encode("ascii") if isinstance(stored_hash, str) else stored_hash
        )
        return checkpw(value.encode("utf-8")[:72], hashed)
    except (TypeError, UnicodeEncodeError, ValueError):
        return False
