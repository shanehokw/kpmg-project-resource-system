"""Request IDs and key=value log lines (docs/PLAN.md section 5, Logging).

`RequestIdMiddleware` sets the current request's ID in a context variable.
`RequestIdFilter` copies it onto every log record and `KeyValueFormatter`
writes each record as one line such as:

    time=2026-12-02T10:15:00+0000 level=INFO logger=audit.services
    request_id=4f1c... event=timesheet.approved entity_id=12 actor_id=3

Never pass passwords, tokens, note text or request bodies as fields.
"""

import json
import logging
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

REQUEST_ID_HEADER = "X-Request-ID"
# A caller may send its own ID to trace a call across systems. Anything else
# is replaced, so a header cannot inject text or new lines into the logs.
REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,64}")
NO_REQUEST_ID = "-"
DATE_FORMAT = "%Y-%m-%dT%H:%M:%S%z"

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_request_id() -> str | None:
    """The current request's ID, or None outside a request."""
    return _request_id.get()


@contextmanager
def use_request_id(request_id: str) -> Iterator[None]:
    """Make `request_id` the current ID until the block ends."""
    context_token = _request_id.set(request_id)
    try:
        yield
    finally:
        _request_id.reset(context_token)


def choose_request_id(incoming: str | None) -> str:
    """Keep a well-formed incoming ID; otherwise make a new one."""
    if incoming and REQUEST_ID_PATTERN.fullmatch(incoming):
        return incoming
    return uuid.uuid4().hex


def log_fields(
    logger: logging.Logger, event: str, *, level: int = logging.INFO, **fields: Any
) -> None:
    """Log one line made of `event` plus key=value fields."""
    logger.log(level, event, extra={"fields": {"event": event, **fields}})


def _format_value(value: Any) -> str:
    text = "" if value is None else str(value)
    if not text or any(character in text for character in ' ="\n\r\t'):
        return json.dumps(text)
    return text


def format_fields(fields: dict[str, Any]) -> str:
    return " ".join(f"{key}={_format_value(value)}" for key, value in fields.items())


class RequestIdFilter(logging.Filter):
    """Add `request_id` to every record, so all log lines carry it."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id() or NO_REQUEST_ID
        return True


class KeyValueFormatter(logging.Formatter):
    """One key=value line per record.

    Records logged with `log_fields` keep their fields; any other record,
    such as Django's own, becomes `message="..."`.
    """

    def format(self, record: logging.LogRecord) -> str:
        fields = {
            "time": self.formatTime(record, DATE_FORMAT),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", NO_REQUEST_ID),
        }
        fields.update(
            getattr(record, "fields", None) or {"message": record.getMessage()}
        )
        line = format_fields(fields)
        if record.exc_info:
            line = f"{line}\n{self.formatException(record.exc_info)}"
        return line
