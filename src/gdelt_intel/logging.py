"""Structured JSON logging with trace_id correlation and secret redaction."""

from __future__ import annotations

import contextvars
import logging
import sys
from collections.abc import MutableMapping
from typing import Any

import structlog
from opentelemetry import trace

trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="-")

_SENSITIVE_FRAGMENTS = (
    "password",
    "secret",
    "token",
    "authorization",
    "api_key",
    "dsn",
    "prompt",
    "retrieved_text",
)


def trace_id_now() -> str:
    """The number of the question that is being answered, or "-" outside of one."""
    known, span = trace_id_var.get(), trace.get_current_span().get_span_context()
    if known == "-" and span.is_valid:
        return trace.format_trace_id(span.trace_id)
    return known


def _inject_trace_id(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Which question a line belongs to. Google gives every request such a number, and its own line
    about the request carries it too."""
    event_dict.setdefault("trace_id", trace_id_now())
    return event_dict


def _redact_sensitive(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    for key in list(event_dict.keys()):
        lowered = key.lower()
        if any(fragment in lowered for fragment in _SENSITIVE_FRAGMENTS):
            event_dict[key] = "[REDACTED]"
    return event_dict


def _name_severity(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Google Cloud reads how bad a line is from `severity`, and ignores `level`."""
    event_dict["severity"] = str(event_dict["level"]).upper()
    return event_dict


def configure_logging(log_level: str = "INFO") -> None:
    """Configure structured JSON logging once per process."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level, force=True)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            _inject_trace_id,
            _redact_sensitive,
            structlog.processors.add_log_level,
            _name_severity,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )


def get_logger(name: str) -> Any:
    """Return a bound structlog logger."""
    return structlog.get_logger(component=name)
