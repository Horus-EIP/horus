"""Initialization and periodic verification of the installation licence."""

import asyncio
from datetime import UTC, datetime
from pathlib import Path

from core.config import settings
from core.logger import get_logger
from db.database import SessionLocal
from licensing.clock import advance_last_seen_clock, get_last_seen_clock
from licensing.config import DEVELOPMENT_MODE, resolve_license_mode
from licensing.development import development_license_check
from licensing.site import get_or_create_site_id
from licensing.verification import LicenseCheck, LicenseState, verify_license

logger = get_logger("licensing_lifecycle")
LICENSE_CHECK_INTERVAL_SECONDS = 3600


def current_license_mode() -> str:
    """Resolve HORUS_LICENSE_MODE; raises ValueError for an unknown value."""
    return resolve_license_mode(getattr(settings, "license_mode", None))


def _ensure_site_id() -> None:
    """Create the installation site ID if needed, without gating on failure."""
    try:
        with SessionLocal() as db:
            get_or_create_site_id(db)
    except Exception as exc:
        logger.warning("Could not create the installation site ID: %s", exc)


def initialize_license_state() -> LicenseCheck:
    """Load and verify the configured licence and persist its clock state.

    In development mode (the default) it returns the built-in development
    licence without reading a licence file, so nothing is gated. It still
    creates the installation site ID, as every mode does; a database error
    there is logged and never changes the development licence.
    """
    try:
        if current_license_mode() == DEVELOPMENT_MODE:
            logger.warning(
                "License mode: development. The built-in Development licence is "
                "active: licensing is NOT enforced (development / demo mode, not "
                "for production). Set HORUS_LICENSE_MODE=production to enforce "
                "a signed licence."
            )
            _ensure_site_id()
            return development_license_check()

        with SessionLocal() as db:
            last_seen_clock = get_last_seen_clock(db)
            site_id = get_or_create_site_id(db)

        trusted_keys = settings.trusted_license_keys
        license_path = Path(settings.license_path)

        try:
            license_bytes = license_path.read_bytes()
        except OSError:
            license_bytes = None
            logger.warning(f"License file is missing or unreadable: {license_path}")

        current_time = datetime.now(UTC)
        license_check = verify_license(
            license_file=license_bytes,
            trusted_keys=trusted_keys,
            site_id=site_id,
            now=current_time,
            last_seen_clock=last_seen_clock,
        )

        if license_check.state not in {
            LicenseState.INVALID,
            LicenseState.MISSING,
            LicenseState.CLOCK_ROLLBACK,
        }:
            with SessionLocal() as db:
                advance_last_seen_clock(db, current_time)
                db.commit()

        logger.info(
            "License state: %s",
            license_check.state.value,
        )
        return license_check
    except Exception as exc:
        logger.error("Critical error while initializing the license: %s", exc)
        return LicenseCheck(
            state=LicenseState.INVALID,
            reason=f"Internal startup error: {exc}",
        )


async def refresh_license_state(app) -> None:
    """Recheck the file and publish its current state once per hour."""
    while True:
        await asyncio.sleep(LICENSE_CHECK_INTERVAL_SECONDS)
        app.state.license = initialize_license_state()
