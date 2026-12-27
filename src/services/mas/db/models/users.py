"""``Users`` ORM model + CRUD audit listeners."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Integer, String, event, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from auth.permissions import Role
from core.logger import log_db_operation
from db.database import Base

if TYPE_CHECKING:
    from db.models.agent_settings import AgentSettings
    from db.models.conversations import Conversations


class Users(Base):
    """Authenticated user (bcrypt password, RBAC role, active status).

    Passwords are always stored hashed. Owns 0..N ``Conversations``.
    """

    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    username: Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, default=Role.USER.value, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )

    conversations: Mapped[list["Conversations"]] = relationship(
        "Conversations",
        back_populates="owner",
        passive_deletes=True,
        cascade="save-update",
    )

    agent_settings: Mapped["AgentSettings"] = relationship(
        "AgentSettings",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


@event.listens_for(Users, "after_insert")
def log_user_insert(mapper, connection, target):
    """Log user creation events for security auditing."""
    log_db_operation("CREATE", "users", f"username: {target.username}, role: {target.role}")


@event.listens_for(Users, "after_update")
def log_user_update(mapper, connection, target):
    """Log user modification events for security auditing."""
    log_db_operation("UPDATE", "users", f"username: {target.username}")


@event.listens_for(Users, "after_delete")
def log_user_delete(mapper, connection, target):
    """Log user deletion events for security auditing."""
    log_db_operation("DELETE", "users", f"username: {target.username}")
