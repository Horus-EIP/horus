from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import db.models  # noqa: F401
from auth.passwords import verify_credential
from db import seed_agents
from db.database import Base
from db.models import Agents


@pytest.mark.parametrize("seed", ["seed_default_agents", "seed_manager_agent"])
def test_seeded_agent_key_is_a_verifiable_string(seed):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        manager = seed_agents.DEFAULT_AGENTS[0]
        with (
            patch.object(seed_agents, "DEFAULT_AGENTS", [manager]),
            patch.object(seed_agents.secrets, "token_urlsafe", return_value="seed-key"),
        ):
            assert getattr(seed_agents, seed)(session) == 1
        session.expire_all()
        stored = session.query(Agents).one().api_key
        assert isinstance(stored, str)
        assert verify_credential("seed-key", stored)
    finally:
        session.close()
        engine.dispose()
