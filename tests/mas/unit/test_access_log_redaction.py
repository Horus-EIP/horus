"""The MAS access log must never contain the login token from a WebSocket URL (#91).

The token below is a fake value. Nothing here reads or needs a real credential.
"""

from __future__ import annotations

import asyncio
import logging
import socket
import threading
import time

import pytest

from core.log_redaction import (
    REDACTED,
    RedactQueryTokenFilter,
    install_access_log_redaction,
    redact_query_secrets,
)

FAKE_TOKEN = "test-token-not-real"
ACCESS_FORMAT = '%s - "%s %s HTTP/%s" %d'


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record):
        self.lines.append(self.format(record))


def _log_through_filter(msg, *args) -> str:
    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, msg, args, None)
    RedactQueryTokenFilter().filter(record)
    return record.getMessage()


class TestRedactQuerySecrets:
    def test_masks_token_value(self):
        out = redact_query_secrets(f"/chat/1/?token={FAKE_TOKEN}")
        assert FAKE_TOKEN not in out
        assert out == f"/chat/1/?token={REDACTED}"

    def test_keeps_other_parameters(self):
        out = redact_query_secrets(f"/chat/1/?lang=fr&token={FAKE_TOKEN}&page=2")
        assert out == f"/chat/1/?lang=fr&token={REDACTED}&page=2"

    def test_token_not_first_parameter(self):
        out = redact_query_secrets(f"/x?a=1&token={FAKE_TOKEN}")
        assert FAKE_TOKEN not in out
        assert "a=1" in out

    def test_multiple_sensitive_parameters(self):
        out = redact_query_secrets(f"/x?token={FAKE_TOKEN}&api_key=fake-key-1&q=ok")
        assert "fake-key-1" not in out
        assert FAKE_TOKEN not in out
        assert out.endswith("q=ok")

    def test_repeated_token_parameter(self):
        out = redact_query_secrets(f"/x?token={FAKE_TOKEN}&token=second-fake")
        assert FAKE_TOKEN not in out
        assert "second-fake" not in out

    def test_url_encoded_value(self):
        encoded = "test%2Dtoken%2Dnot%2Dreal%3D%3D"
        out = redact_query_secrets(f"/x?token={encoded}&keep=1")
        assert encoded not in out
        assert out == f"/x?token={REDACTED}&keep=1"

    def test_url_encoded_name_and_case(self):
        out = redact_query_secrets(f"/x?%74oken={FAKE_TOKEN}&TOKEN={FAKE_TOKEN}")
        assert FAKE_TOKEN not in out

    def test_similar_names_are_not_masked(self):
        text = "/x?tokens=1&mytoken=2&token_count=3"
        assert redact_query_secrets(text) == text

    def test_no_query_is_unchanged(self):
        assert redact_query_secrets("/chat/1/") == "/chat/1/"

    def test_empty_token_value(self):
        assert redact_query_secrets("/x?token=&a=1") == f"/x?token={REDACTED}&a=1"


class TestFilter:
    def test_uvicorn_http_access_line(self):
        line = _log_through_filter(
            ACCESS_FORMAT, "127.0.0.1:5000", "GET", f"/x?token={FAKE_TOKEN}&a=1", "1.1", 200
        )
        assert FAKE_TOKEN not in line
        assert line == f'127.0.0.1:5000 - "GET /x?token={REDACTED}&a=1 HTTP/1.1" 200'

    def test_uvicorn_websocket_access_lines(self):
        path = f"/chat/7/?token={FAKE_TOKEN}"
        for msg in ('%s - "WebSocket %s" [accepted]', '%s - "WebSocket %s" 403'):
            line = _log_through_filter(msg, "127.0.0.1:5000", path)
            assert FAKE_TOKEN not in line
            assert "/chat/7/?token=" + REDACTED in line

    def test_preformatted_message(self):
        line = _log_through_filter(f'"WebSocket /chat/1/?token={FAKE_TOKEN}" [accepted]')
        assert FAKE_TOKEN not in line

    def test_dict_args_and_non_string_args(self):
        record = logging.LogRecord(
            "uvicorn.access", logging.INFO, __file__, 1, "%(url)s %(status)d", None, None
        )
        record.args = {"url": f"/x?token={FAKE_TOKEN}", "status": 101}
        RedactQueryTokenFilter().filter(record)
        assert record.getMessage() == f"/x?token={REDACTED} 101"

    def test_filter_never_drops_the_record(self):
        record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, "m", (), None)
        assert RedactQueryTokenFilter().filter(record) is True


class TestInstall:
    @pytest.mark.parametrize("name", ["uvicorn.access", "uvicorn.error"])
    def test_installed_once_on_each_uvicorn_logger(self, name):
        install_access_log_redaction()
        install_access_log_redaction()
        filters = logging.getLogger(name).filters
        assert sum(isinstance(f, RedactQueryTokenFilter) for f in filters) == 1

    @pytest.mark.parametrize("name", ["uvicorn.access", "uvicorn.error"])
    def test_importing_the_mas_logger_installs_it(self, name):
        import core.logger  # noqa: F401, PLC0415

        filters = logging.getLogger(name).filters
        assert any(isinstance(f, RedactQueryTokenFilter) for f in filters)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class TestRealUvicornServer:
    """Run Uvicorn itself with the real chat route and read what it logs.

    The capture handler sits on both Uvicorn loggers, so a line that skips the
    filter on either one fails the test."""

    @pytest.mark.parametrize("ws_impl", ["websockets", "wsproto"])
    def test_websocket_url_in_access_log_has_no_token(self, ws_impl):
        import uvicorn  # noqa: PLC0415
        from fastapi import FastAPI  # noqa: PLC0415
        from websockets.asyncio.client import connect  # noqa: PLC0415

        from chat.routes import router  # noqa: PLC0415

        app = FastAPI()
        app.include_router(router)
        port = _free_port()
        config = uvicorn.Config(
            app, host="127.0.0.1", port=port, ws=ws_impl, log_level="info", lifespan="off"
        )
        install_access_log_redaction()
        server = uvicorn.Server(config)
        capture = _Capture()
        capture.setFormatter(logging.Formatter("%(message)s"))
        # WebSocket handshakes are logged on uvicorn.error, HTTP requests on uvicorn.access.
        watched = [logging.getLogger("uvicorn.access"), logging.getLogger("uvicorn.error")]
        for watched_logger in watched:
            watched_logger.addHandler(capture)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            deadline = time.time() + 15
            while not server.started and time.time() < deadline:
                time.sleep(0.05)
            assert server.started, "uvicorn did not start"

            async def attempt():
                try:
                    async with connect(f"ws://127.0.0.1:{port}/chat/1/?lang=fr&token={FAKE_TOKEN}"):
                        pass
                except Exception:  # the fake token is refused; only the log matters
                    pass

            asyncio.run(attempt())
            deadline = time.time() + 5
            while not capture.lines and time.time() < deadline:
                time.sleep(0.05)
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            for watched_logger in watched:
                watched_logger.removeHandler(capture)

        joined = "\n".join(capture.lines)
        assert "/chat/1/" in joined, f"no access line was captured: {capture.lines}"
        assert FAKE_TOKEN not in joined
        assert f"token={REDACTED}" in joined
        assert "lang=fr" in joined
