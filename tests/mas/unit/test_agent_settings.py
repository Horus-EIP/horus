from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from db.database import Base
from db.models.agent_settings import AgentSettings
from db.models.users import Users


def test_new_users_agent_settings_default_to_disabled_with_no_sources():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine, tables=[Users.__table__, AgentSettings.__table__])

    try:
        with Session(engine) as session:
            user = Users(username="agent-settings-user", hashed_password="not-a-real-password")
            user.agent_settings = AgentSettings()
            session.add(user)
            session.commit()

            settings = session.get(AgentSettings, user.id)

            assert settings is not None
            assert settings.enabled is False
            assert settings.allowed_sources == []
    finally:
        engine.dispose()
