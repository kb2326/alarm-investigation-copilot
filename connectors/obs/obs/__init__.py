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


def configure_logging(service: str, level: str = "INFO") -> None:
    """Configure structlog to emit one JSON object per line on stdout."""
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level.upper())
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _redact_processor,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level.upper())),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )
    structlog.contextvars.bind_contextvars(service=service)


def bind_trace(trace_id: str, client_id: str | None, metadata_tag: str | None) -> None:
    """Bind the request's trace fields so every log line carries them."""
    structlog.contextvars.bind_contextvars(
        trace_id=trace_id, client_id=client_id, metadata_tag=metadata_tag
    )
