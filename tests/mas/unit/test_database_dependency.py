import importlib
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

# Import the database module under the package name used in the project
database_module = importlib.import_module("db.database")


def test_get_db_closes_on_success(monkeypatch):
    """Ensure that the dependency yields the session and closes it on normal completion."""
    mock_session = Mock()
    mock_session.close = Mock()

    # Replace SessionLocal with a callable that returns our mock session
    monkeypatch.setattr(database_module, "SessionLocal", lambda: mock_session)

    gen = database_module.get_db()
    session = next(gen)
    assert session is mock_session

    # Advance the generator to completion which should run the finally block
    with pytest.raises(StopIteration):
        next(gen)

    mock_session.close.assert_called_once()


def test_get_db_rolls_back_and_closes_on_exception(monkeypatch):
    """Simulate an exception inside the dependency consumer: rollback then close should be called."""
    mock_session = Mock()
    mock_session.close = Mock()
    mock_session.rollback = Mock()

    monkeypatch.setattr(database_module, "SessionLocal", lambda: mock_session)

    gen = database_module.get_db()
    session = next(gen)
    assert session is mock_session

    # Throw an exception into the generator to simulate an error during usage.
    with pytest.raises(ValueError):
        gen.throw(ValueError("boom"))

    mock_session.rollback.assert_called_once()
    mock_session.close.assert_called_once()


def _run_get_db_with(monkeypatch, error):
    mock_session = Mock()
    monkeypatch.setattr(database_module, "SessionLocal", lambda: mock_session)
    log = Mock()
    monkeypatch.setattr(database_module, "logger", log)
    gen = database_module.get_db()
    next(gen)
    with pytest.raises(type(error)):
        gen.throw(error)
    mock_session.rollback.assert_called_once()
    mock_session.close.assert_called_once()
    return log


def test_a_413_is_a_warning_and_not_a_database_session_error(monkeypatch):
    error = HTTPException(status_code=413, detail="Inline file 'big.txt' exceeds 2097152 bytes.")

    log = _run_get_db_with(monkeypatch, error)

    log.warning.assert_called_once_with(
        "Request rejected: HTTP 413: Inline file 'big.txt' exceeds 2097152 bytes."
    )
    log.error.assert_not_called()


def test_a_real_exception_still_logs_a_database_session_error(monkeypatch):
    log = _run_get_db_with(monkeypatch, ValueError("boom"))

    log.error.assert_called_once_with("Database session error: boom", exc_info=True)
    log.warning.assert_not_called()


def test_a_500_http_exception_still_logs_a_database_session_error(monkeypatch):
    log = _run_get_db_with(monkeypatch, HTTPException(status_code=500, detail="Could not save"))

    assert log.error.call_args.args[0].startswith("Database session error")
    log.warning.assert_not_called()


def test_a_route_that_raises_413_reaches_get_db_as_a_warning(monkeypatch):
    from fastapi import Depends, FastAPI  # noqa: PLC0415
    from fastapi.testclient import TestClient  # noqa: PLC0415

    monkeypatch.setattr(database_module, "SessionLocal", lambda: Mock())
    log = Mock()
    monkeypatch.setattr(database_module, "logger", log)
    app = FastAPI()

    @app.post("/upload")
    def upload(db=Depends(database_module.get_db)):
        raise HTTPException(status_code=413, detail="Too large")

    response = TestClient(app).post("/upload")

    assert response.status_code == 413
    log.warning.assert_called_once_with("Request rejected: HTTP 413: Too large")
    log.error.assert_not_called()
