from datetime import time
from enum import Enum

from sqlalchemy import JSON, Boolean, ForeignKey, String, Time, text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.ext.mutable import MutableDict, MutableList
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.database import Base
from db.models.users import Users


class ToneEnum(str, Enum):
    SHORT = "short"
    DETAILED = "detailed"


class AgentSettings(Base):
    __tablename__ = "agent_settings"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )

    user: Mapped["Users"] = relationship(back_populates="agent_settings")

    enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    allowed_sources: Mapped[list[str]] = mapped_column(
        MutableList.as_mutable(JSON),
        default=list,
        server_default=text("'[]'"),
        nullable=False,
    )
    schedule_time: Mapped[time] = mapped_column(
        Time,
        default=time(9, 0),
        server_default=text("'09:00:00'"),
        nullable=False,
    )

    timezone: Mapped[str] = mapped_column(
        String(64),
        default="UTC",
        server_default=text("'UTC'"),
        nullable=False,
    )

    quiet_hours: Mapped[dict[str, str] | None] = mapped_column(
        MutableDict.as_mutable(JSON),
        default=None,
        nullable=True,
    )

    tone: Mapped[ToneEnum] = mapped_column(
        SQLEnum(
            ToneEnum,
            name="tone_enum",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
            length=32,
        ),
        default=ToneEnum.DETAILED,
        nullable=False,
    )
