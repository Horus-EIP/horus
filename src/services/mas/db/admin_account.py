import sys

from auth.passwords import hash_credential, verify_credential
from auth.permissions import Role
from core.config import settings
from core.hybrid_logging import log_user_action
from core.logger import get_logger, log_error, log_success
from db.database import SessionLocal
from db.models import Users

logger = get_logger("admin_account")

SHIPPED_PASSWORD = "admin"
CREATED = "created"
REPLACED = "replaced"
MATCHES = "matches"
DIFFERS = "differs"
SHIPPED = "shipped"
REFUSED = "refused"
OUTCOME_PREFIX = "admin-account: "
SAFE_OUTCOMES = frozenset({CREATED, REPLACED, MATCHES, DIFFERS, SHIPPED, REFUSED})
HOW_TO_SET = (
    "Set SUPER_USER_PASSWORD in src/infra/.env to a password of your own "
    "(openssl rand -hex 16 makes one), then run `docker compose up -d mas agent` in src/infra."
)


def usable_password(password: str | None) -> bool:
    return bool(password and password.strip()) and password.strip() != SHIPPED_PASSWORD


def has_password(user: Users, password: str | None) -> bool:
    if password is None:
        return False
    return verify_credential(password, user.hashed_password)


def create_admin(db, username: str, password: str) -> str:
    if not usable_password(password):
        log_error(
            "init_db",
            f"The admin account was not created: SUPER_USER_PASSWORD is empty or still "
            f"set to the shipped default. {HOW_TO_SET}",
        )
        return REFUSED

    admin = Users(
        username=username,
        hashed_password=hash_credential(password),
        role=Role.ADMIN.value,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    log_success("init_db", "Default admin account created")
    log_user_action("CREATE_ADMIN_USER", user_id=admin.id, details="Initial admin user created")
    return CREATED


def replace_shipped_password(db, admin: Users, password: str) -> str:
    if not usable_password(password):
        log_error(
            "init_db",
            f"The admin account still has the shipped password '{SHIPPED_PASSWORD}'. {HOW_TO_SET}",
        )
        return SHIPPED

    admin.hashed_password = hash_credential(password)
    db.commit()
    log_success(
        "init_db",
        "The shipped admin password was replaced by SUPER_USER_PASSWORD",
    )
    log_user_action(
        "REPLACE_SHIPPED_ADMIN_PASSWORD",
        user_id=admin.id,
        details="The shipped admin password was replaced by SUPER_USER_PASSWORD",
    )
    return REPLACED


def ensure_admin_account(db, username: str, password: str) -> str:
    admin = db.query(Users).filter_by(username=username).first()
    if admin is None:
        return create_admin(db, username, password)
    if has_password(admin, SHIPPED_PASSWORD):
        return replace_shipped_password(db, admin, password)
    if has_password(admin, password):
        logger.info("Admin account already exists")
        return MATCHES
    logger.warning(
        "The stored admin password differs from SUPER_USER_PASSWORD in src/infra/.env; "
        "it was kept. Set SUPER_USER_PASSWORD to the account password, then run "
        "`docker compose up -d agent` in src/infra."
    )
    return DIFFERS


def main() -> int:
    db = SessionLocal()
    try:
        outcome = ensure_admin_account(
            db, settings.super_user_username, settings.super_user_password
        )
    finally:
        db.close()
    safe_outcome = REFUSED
    for known_outcome in SAFE_OUTCOMES:
        if outcome == known_outcome:
            safe_outcome = known_outcome
            break
    print(OUTCOME_PREFIX + safe_outcome, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
