"""Tests for MAS correlation-ID middleware."""

import json
import logging
from io import StringIO
from uuid import UUID

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from fastapi.testclient import TestClient

from core.correlation_middleware import CorrelationIDMiddleware
from core.log_redaction import REDACTED
from core.structured_logging import JSONFormatter, get_correlation_id, get_structured_logger


def _build_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(CorrelationIDMiddleware)

    @app.get("/ping")
    async def ping():
        return PlainTextResponse(get_correlation_id() or "")

    return app


class TestCorrelationIDMiddleware:
    def test_uses_correlation_id_header_in_response_and_request_log(self):
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(JSONFormatter())
        logger = get_structured_logger("http")
        logger.addHandler(handler)
        try:
            response = TestClient(_build_app()).get(
                "/ping", headers={"X-Correlation-ID": "corr-112"}
            )
        finally:
            logger.removeHandler(handler)

        assert response.status_code == 200
        assert response.headers["X-Request-ID"] == "corr-112"
        assert response.headers["X-Correlation-ID"] == "corr-112"
        assert response.text == "corr-112"
        assert json.loads(stream.getvalue())["correlation_id"] == "corr-112"

    def test_generates_an_id_when_no_request_header_is_provided(self):
        response = TestClient(_build_app()).get("/ping")

        assert response.status_code == 200
        request_id = response.headers["X-Request-ID"]
        assert UUID(request_id)
        assert response.headers["X-Correlation-ID"] == request_id
        assert response.text == request_id

    def test_prefers_request_id_when_both_request_headers_are_provided(self):
        response = TestClient(_build_app()).get(
            "/ping",
            headers={
                "X-Request-ID": "request-112",
                "X-Correlation-ID": "correlation-112",
            },
        )

        assert response.headers["X-Request-ID"] == "request-112"
        assert response.headers["X-Correlation-ID"] == "request-112"


FAKE_TOKEN = "test-token-not-real"


def _request_log_for(url: str) -> dict:
    """Send one request through the middleware and return the JSON request log it wrote."""
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JSONFormatter())
    logger = get_structured_logger("http")
    logger.addHandler(handler)
    try:
        response = TestClient(_build_app()).get(url)
    finally:
        logger.removeHandler(handler)
    assert response.status_code == 200
    return json.loads(stream.getvalue())


class TestRequestLogQueryRedaction:
    """The request log must not record the login token from the query string (#91)."""

    def test_token_is_masked_and_other_params_are_kept(self):
        entry = _request_log_for(f"/ping?token={FAKE_TOKEN}&x=1")

        assert entry["extra"]["query_params"] == f"token={REDACTED}&x=1"
        assert FAKE_TOKEN not in json.dumps(entry)

    def test_token_in_the_middle_keeps_the_neighbours(self):
        entry = _request_log_for(f"/ping?a=1&token={FAKE_TOKEN}&b=2")

        assert entry["extra"]["query_params"] == f"a=1&token={REDACTED}&b=2"

    def test_encoded_token_name_and_value_are_masked_whatever_the_form(self):
        entry = _request_log_for("/ping?%74oken=abc%2Bdef%3D&x=1")

        assert entry["extra"]["query_params"] == f"token={REDACTED}&x=1"
        assert "abc" not in json.dumps(entry)

    def test_query_without_secrets_is_unchanged(self):
        entry = _request_log_for("/ping?lang=fr&page=2")

        assert entry["extra"]["query_params"] == "lang=fr&page=2"

    def test_request_without_a_query_logs_no_query(self):
        entry = _request_log_for("/ping")

        assert entry["extra"].get("query_params") is None
