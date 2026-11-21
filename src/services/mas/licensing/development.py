"""Built-in development licence used when HORUS_LICENSE_MODE is development.

The 0.1.x builds run with this licence by default so that testers, the team
and the jury never need a licence file. It reports itself like a real licence
(state valid, no user cap, no practical expiry) and is clearly named
"Development licence". Real enforcement needs HORUS_LICENSE_MODE=production.
"""

import uuid
from datetime import UTC, date, datetime

from licensing.verification import LicenseCheck, LicenseClaims, LicenseState

DEVELOPMENT_LICENSE_NAME = "Development licence"
DEVELOPMENT_LICENSE_TYPE = "development"
DEVELOPMENT_LICENSE_TIER = "dev"
DEVELOPMENT_LICENSE_REASON = (
    "Development / demo mode, not for production: licensing is not enforced. "
    "Set HORUS_LICENSE_MODE=production to enforce a signed licence."
)

# Fixed identifiers so every installation reports the same development licence.
DEVELOPMENT_LICENSE_ID = uuid.UUID("00000000-0000-4000-8000-00000000de01")
DEVELOPMENT_CUSTOMER_ID = uuid.UUID("00000000-0000-4000-8000-00000000de02")

DEVELOPMENT_LICENSE_CLAIMS = LicenseClaims(
    format_version=1,
    license_id=DEVELOPMENT_LICENSE_ID,
    license_type=DEVELOPMENT_LICENSE_TYPE,
    customer_id=DEVELOPMENT_CUSTOMER_ID,
    customer_name=DEVELOPMENT_LICENSE_NAME,
    site_ids=(),
    tier=DEVELOPMENT_LICENSE_TIER,
    user_cap=None,
    issued_at=datetime(2026, 1, 1, tzinfo=UTC),
    valid_from=date(2026, 1, 1),
    valid_until=date(9999, 12, 31),
    grace_days=0,
    features=("core",),
)


def development_license_check() -> LicenseCheck:
    """Return the always-valid development licence; it reads no file or database."""
    return LicenseCheck(
        state=LicenseState.VALID,
        claims=DEVELOPMENT_LICENSE_CLAIMS,
        reason=DEVELOPMENT_LICENSE_REASON,
        is_capped=False,
    )


def is_development_license(license_check: LicenseCheck | None) -> bool:
    """True when the check is the built-in development licence."""
    return (
        license_check is not None
        and license_check.claims is not None
        and license_check.claims.license_type == DEVELOPMENT_LICENSE_TYPE
    )
