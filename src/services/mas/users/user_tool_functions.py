from fastapi import HTTPException
from sqlalchemy.orm import Session

from core.config import settings
from core.logger import get_logger
from core.structured_logging import get_correlation_id
from db.models import AgentSettings, Users

logger = get_logger("users_tool_functions")


def _get_all_users_internal(db: Session) -> list:
    """
    Internal: Retrieve all users from the database.

    Args:
        db (Session): Database session (explicit)

    Returns:
        list: List of all users objects
    """
    try:
        users = db.query(Users).all()

        for user in users:
            _ = user.username
            _ = user.role
        return users
    except Exception as e:
        logger.error(f"Failed to retrieve available agents: {str(e)}")
        return []


def get_all_users(db: Session) -> list:
    """
    Retrieve all users from the database.

    Args:
        db (Session): Database session (injected by FastAPI)

    Returns:
        list: List of all users objects
    """
    return _get_all_users_internal(db)


def get_user_details(user_id: int, db: Session):
    try:
        user = db.query(Users).filter(Users.id == user_id).first()
        if user is None:
            logger.debug(f"User details not found - User ID: {user_id}")
            return None, None, None

        logger.debug(
            f"User details retrieved - User ID: {user_id}, Name: {user.username}, Role: {user.role}"
        )
        return (
            user_id,
            user.username,
            user.role,
            user.is_active,
        )
    except Exception as e:
        logger.error(f"Failed to retrieve user details - User ID: {user_id}, Error: {str(e)}")
        return None, None, None, None


def delete_user(user_id: int, db: Session):
    target_user = db.query(Users).filter(Users.id == user_id).first()

    if not target_user:
        logger.warning(f"Attempt to delete non-existent user ID: {user_id}")
        raise HTTPException(status_code=404, detail="User not found")

    if target_user.username in {settings.super_user_username, settings.super_agent_username}:
        logger.warning("Attempt to delete main admin account")
        raise HTTPException(status_code=403, detail="Cannot delete the main admin account")

    try:
        username = target_user.username
        db.delete(target_user)
        db.commit()
        logger.info(f"User deleted: {username} (ID: {user_id})")
        return {"message": "User successfully deleted", "username": username}
    except Exception:
        db.rollback()
        logger.exception(
            "Failed to delete user", user_id=user_id, correlation_id=get_correlation_id()
        )
        raise HTTPException(status_code=500, detail="Error deleting user.")


def modify_user_username(user_id: int, new_username: str, db: Session):
    user = db.query(Users).filter(Users.id == user_id).first()

    if not user:
        logger.warning(f"Attempt to modify username for non-existent user ID: {user_id}")
        raise HTTPException(status_code=404, detail="User not found")

    existing_user = db.query(Users).filter(Users.username == new_username).first()
    if existing_user:
        logger.warning(
            f"Attempt to change username to an already existing username: {new_username}"
        )
        raise HTTPException(status_code=409, detail="Username already exists")

    old_username = user.username
    user.username = new_username
    try:
        db.commit()
        logger.info(
            f"Username changed from {old_username} to {new_username} for user ID: {user_id}"
        )
        return True
    except Exception:
        db.rollback()
        logger.exception(
            "Failed to change username", user_id=user_id, correlation_id=get_correlation_id()
        )
        raise HTTPException(status_code=500, detail="Error changing username.")


def get_user_agent_settings(user_id: int, db: Session) -> AgentSettings | None:
    agent_settings = db.get(AgentSettings, user_id)
    if agent_settings is None:
        logger.debug(f"Agent settings not found - User ID: {user_id}")
        return None

    logger.debug(f"Agent settings retrieved - User ID: {user_id}")
    return agent_settings
