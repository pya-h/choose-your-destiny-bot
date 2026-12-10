"""Logging configuration with structured output and secret redaction."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from enum import StrEnum


class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class LogFormat(StrEnum):
    CONSOLE = "console"
    JSON = "json"


_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # telegram bot tokens, possibly "bot"-prefixed or in API URLs
    (re.compile(r"\b(?:bot)?\d{5,}:[A-Za-z0-9_-]{30,}"), "[redacted]"),
    # bearer headers and key=value / "api_key": "..." in error bodies
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 [redacted]"),
    (
        re.compile(
            r"(?i)\b(api[_-]?key|access[_-]?token|bot[_-]?token)\b"
            r"(\s*[\"']?\s*[:=]\s*[\"']?)[^\s\"',}]{6,}"
        ),
        r"\1\2[redacted]",
    ),
)

_RESERVED_RECORD_KEYS = frozenset(logging.LogRecord("", 0, "", 0, "", (), None).__dict__)
_STANDARD_KEYS = _RESERVED_RECORD_KEYS | {"message", "asctime", "taskName"}


def redact(text: str, secrets: Iterable[str] = ()) -> str:
    redacted = text
    for secret in secrets:
        if len(secret) >= 8:
            redacted = redacted.replace(secret, "[redacted]")
    for pattern, replacement in _SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def _extra_fields(record: logging.LogRecord) -> dict[str, object]:
    return {
        key: value
        for key, value in record.__dict__.items()
        if key not in _STANDARD_KEYS and not key.startswith("_")
    }


def _timestamp(record: logging.LogRecord) -> str:
    return datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds")


class JsonFormatter(logging.Formatter):
    def __init__(self, secrets: Sequence[str] = ()) -> None:
        super().__init__()
        self._secrets = tuple(secrets)

    def format(self, record: logging.LogRecord) -> str:
        extras = _extra_fields(record)
        event = extras.pop("event", None)
        payload: dict[str, object] = {
            "time": _timestamp(record),
            "level": record.levelname,
            "logger": record.name,
            "event": event if event is not None else record.getMessage(),
            **extras,
        }
        if event is not None:
            payload["message"] = record.getMessage()
        if record.exc_info is not None:
            payload["exception"] = self.formatException(record.exc_info)
        rendered = json.dumps(payload, ensure_ascii=False, default=str)
        return redact(rendered, self._secrets)


class ConsoleFormatter(logging.Formatter):
    def __init__(self, secrets: Sequence[str] = ()) -> None:
        super().__init__()
        self._secrets = tuple(secrets)

    def format(self, record: logging.LogRecord) -> str:
        line = f"{_timestamp(record)} {record.levelname:<8} {record.name}: {record.getMessage()}"
        extras = _extra_fields(record)
        if extras:
            rendered = " ".join(f"{key}={value}" for key, value in extras.items())
            line = f"{line} {rendered}"
        if record.exc_info is not None:
            line = f"{line}\n{self.formatException(record.exc_info)}"
        return redact(line, self._secrets)


def setup_logging(level: LogLevel, log_format: LogFormat, secrets: Sequence[str] = ()) -> None:
    handler = logging.StreamHandler()
    match log_format:
        case LogFormat.JSON:
            handler.setFormatter(JsonFormatter(secrets))
        case LogFormat.CONSOLE:
            handler.setFormatter(ConsoleFormatter(secrets))

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.value)

    for noisy in ("httpx", "httpcore", "aiogram.event"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
