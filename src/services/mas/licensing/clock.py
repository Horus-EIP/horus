from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from licensing.models import ConsumedResetNonce, LicenseClockState


def get_last_seen_clock(db: Session) -> datetime | None:
    """Return the persisted UTC high-water mark, if one has been recorded."""
    clock_entry = db.query(LicenseClockState).filter_by(id=1).first()
    if clock_entry is None:
        return None
    timestamp = clock_entry.last_seen_clock
    return timestamp.replace(tzinfo=UTC) if timestamp.tzinfo is None else timestamp


def advance_last_seen_clock(db: Session, current_time: datetime) -> None:
    """Advance the high-water mark without committing the caller's transaction."""
    clock_entry = db.query(LicenseClockState).filter_by(id=1).with_for_update().first()
    if clock_entry is None:
        clock_entry = LicenseClockState(
            id=1,
            last_seen_clock=current_time,
        )
        db.add(clock_entry)
        return

    last_seen = clock_entry.last_seen_clock
    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=UTC)
    if current_time > last_seen:
        clock_entry.last_seen_clock = current_time


def consume_reset_nonce(db: Session, nonce: str) -> bool:
    """Record a recovery nonce in the current transaction unless it was used."""
    try:
        with db.begin_nested():
            db.add(ConsumedResetNonce(nonce=nonce))
            db.flush()
        return True
    except IntegrityError:
        return False


def force_reset_last_seen_clock(db: Session, current_time: datetime) -> None:
    """Replace the stored high-water mark as part of an authorized recovery."""
    clock_entry = db.query(LicenseClockState).filter_by(id=1).with_for_update().first()
    if clock_entry is not None:
        clock_entry.last_seen_clock = current_time
    else:
        clock_entry = LicenseClockState(
            id=1,
            last_seen_clock=current_time,
        )
        db.add(clock_entry)
