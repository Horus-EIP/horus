"""Keep credentials that travel in a URL query string out of Uvicorn's logs.

The chat WebSocket accepts the login token as a ``token`` query parameter, and
Uvicorn writes the request path with its query string: HTTP requests go to the
``uvicorn.access`` logger, WebSocket handshakes to ``uvicorn.error`` (both of its
WebSocket protocol implementations). The filter here masks the value of every
sensitive query parameter in the records of those two loggers. Other parameters
are left as they are.
"""

import logging
import re
from urllib.parse import unquote_plus

REDACTED = "[REDACTED]"

SENSITIVE_QUERY_PARAMS = frozenset(
    {
        "token",
        "access_token",
        "id_token",
        "refresh_token",
        "jwt",
        "api_key",
        "apikey",
        "authorization",
        "password",
        "secret",
    }
)

# A "?name=value" or "&name=value" pair. Quotes and whitespace end a value
# because the access log wraps the request line in quotes.
_QUERY_PAIR = re.compile(r"([?&;])([^=&;\s\"'#]*)=([^&;\s\"'#]*)")


def _mask_pair(match: re.Match) -> str:
    separator, name, value = match.groups()
    if unquote_plus(name).strip().lower() in SENSITIVE_QUERY_PARAMS:
        return f"{separator}{name}={REDACTED}"
    return match.group(0)


def redact_query_secrets(text: str) -> str:
    """Return ``text`` with the value of each sensitive query parameter masked."""
    if "=" not in text:
        return text
    return _QUERY_PAIR.sub(_mask_pair, text)


def _redact_arg(value):
    return redact_query_secrets(value) if isinstance(value, str) else value


class RedactQueryTokenFilter(logging.Filter):
    """Mask sensitive query parameters in a log record's message and arguments."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_query_secrets(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_redact_arg(arg) for arg in record.args)
        elif isinstance(record.args, dict):
            record.args = {key: _redact_arg(arg) for key, arg in record.args.items()}
        return True


UVICORN_LOGGERS = ("uvicorn.access", "uvicorn.error")


def install_access_log_redaction() -> None:
    """Attach the filter to Uvicorn's loggers once. Safe to call repeatedly."""
    for name in UVICORN_LOGGERS:
        target = logging.getLogger(name)
        if not any(isinstance(f, RedactQueryTokenFilter) for f in target.filters):
            target.addFilter(RedactQueryTokenFilter())
