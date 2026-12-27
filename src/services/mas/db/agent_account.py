import sys

from auth.passwords import hash_credential
from auth.permissions import Role
from core.config import settings
from core.hybrid_logging import log_user_action
from core.logger import get_logger, log_error, log_success
from db.admin_account import has_password
from db.database import SessionLocal
from db.models import Users

logger = get_logger("agent_account")

SHIPPED_PASSWORD = "agent"
CREATED = "created"
REPLACED = "replaced"
MATCHES = "matches"
DIFFERS = "differs"
SHIPPED = "shipped"
REFUSED = "refused"
OUTCOME_PREFIX = "agent-account: "
SAFE_OUTCOMES = frozenset({CREATED, REPLACED, MATCHES, DIFFERS, SHIPPED, REFUSED})
HOW_TO_SET = (
    "Set SUPER_AGENT_PASSWORD in src/infra/.env to a password of your own "
    "(openssl rand -hex 16 makes one), then run `docker compose up -d mas agent` in src/infra."
)


def usable_agent_password(password: str | None) -> bool:
    return bool(password and password.strip()) and password.strip() != SHIPPED_PASSWORD


def create_agent(db, username: str, password: str) -> str:
    if not usable_agent_password(password):
        log_error(
            "init_db",
            f"The agent account was not created: SUPER_AGENT_PASSWORD is empty or still "
            f"set to the shipped default. {HOW_TO_SET}",
        )
        return REFUSED
    agent = Users(
        username=username,
        hashed_password=hash_credential(password),
        role=Role.AGENT.value,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    log_success("init_db", "Default agent account created")
    log_user_action("CREATE_AGENT_USER", user_id=agent.id, details="Initial agent user created")
    return CREATED


def replace_shipped_agent_password(db, agent: Users, password: str) -> str:
    if not usable_agent_password(password):
        log_error(
            "init_db",
            f"The agent account still has the shipped default password. {HOW_TO_SET}",
        )
        return SHIPPED
    agent.hashed_password = hash_credential(password)
    db.commit()
    log_success("init_db", "The shipped agent password was replaced")
    log_user_action(
        "REPLACE_SHIPPED_AGENT_PASSWORD",
        user_id=agent.id,
        details="The shipped agent password was replaced",
    )
    return REPLACED


def ensure_agent_account(db, username: str, password: str) -> str:
    agent = db.query(Users).filter_by(username=username).first()
    if agent is None:
        return create_agent(db, username, password)
    if agent.role != Role.AGENT.value:
        agent.role = Role.AGENT.value
        db.commit()
    if has_password(agent, SHIPPED_PASSWORD):
        return replace_shipped_agent_password(db, agent, password)
    if has_password(agent, password):
        logger.info("Agent account already exists")
        return MATCHES
    logger.warning(
        "The stored agent password differs from SUPER_AGENT_PASSWORD in src/infra/.env; "
        "it was kept. Set SUPER_AGENT_PASSWORD to the account password, then run "
        "`docker compose up -d agent` in src/infra."
    )
    return DIFFERS


def main() -> int:
    db = SessionLocal()
    try:
        outcome = ensure_agent_account(
            db, settings.super_agent_username, settings.super_agent_password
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
