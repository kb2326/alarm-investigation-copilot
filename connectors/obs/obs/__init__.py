"""Shared structured logging: JSON logs with secret redaction and trace context."""

import logging
import sys
from collections.abc import MutableMapping
from typing import Any

import structlog

REDACT_KEYS = ("authorization", "token", "api_key", "secret", "password")
REDACTED = "[REDACTED]"


def redact(event_dict: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    """Replace values of secret-looking keys (case-insensitive substring match)."""
    for key in list(event_dict):
        if any(marker in key.lower() for marker in REDACT_KEYS):
            event_dict[key] = REDACTED
    return event_dict


def _redact_processor(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    return redact(event_dict)


# Libraries whose per-request INFO lines duplicate our own records (and print full URLs).
QUIET_LOGGERS = ("httpx", "httpx2", "httpcore")


def configure_logging(service: str, level: str = "INFO") -> None:
    """Emit one JSON object per line on stdout, for structlog and stdlib loggers alike.

    Standard-library records (uvicorn, the MCP SDK, HTTP clients) go through the same
    processors as structlog events, so every line on stdout is JSON and redacted.
    """
    lvl = level.upper()
    shared: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        _redact_processor,
    ]
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            processor=structlog.processors.JSONRenderer(),
            foreign_pre_chain=[structlog.stdlib.add_logger_name, *shared],
        )
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(lvl)
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        # Let uvicorn's loggers reach the root JSON handler instead of their own text ones.
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True
    structlog.configure(
        processors=[*shared, structlog.processors.JSONRenderer()],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(lvl)),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )
    structlog.contextvars.bind_contextvars(service=service)


def bind_trace(trace_id: str, client_id: str | None, metadata_tag: str | None) -> None:
    """Bind the request's trace fields so every log line carries them."""
    structlog.contextvars.bind_contextvars(
        trace_id=trace_id, client_id=client_id, metadata_tag=metadata_tag
    )
