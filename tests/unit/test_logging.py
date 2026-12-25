"""Unit tests for structured logging redaction and trace correlation."""

from __future__ import annotations

import pytest
from opentelemetry import trace
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags

from gdelt_intel.logging import _inject_trace_id, _redact_sensitive, configure_logging, trace_id_var


@pytest.mark.unit
def test_logging_injects_trace_id_and_redacts_secrets() -> None:
    configure_logging("INFO")
    token = trace_id_var.set("trace-abc-123")
    try:
        event = {
            "event": "test_event",
            "api_key": "secret-123",
            "db_password": "pw",
            "prompt": "do not log",
            "safe_field": "ok",
        }
        enriched = _inject_trace_id(None, "info", dict(event))
        redacted = _redact_sensitive(None, "info", enriched)
        assert redacted["trace_id"] == "trace-abc-123"
        assert redacted["api_key"] == "[REDACTED]"
        assert redacted["db_password"] == "[REDACTED]"
        assert redacted["prompt"] == "[REDACTED]"
        assert redacted["safe_field"] == "ok"
    finally:
        trace_id_var.reset(token)


@pytest.mark.unit
def test_the_lines_of_one_question_can_be_put_together() -> None:
    """Online every line had the number "-", because only the tests ever set one."""
    request = NonRecordingSpan(SpanContext(0xABC, 1, is_remote=True, trace_flags=TraceFlags(1)))
    with trace.use_span(request):
        assert _inject_trace_id(None, "info", {})["trace_id"] == f"{0xABC:032x}"
    assert _inject_trace_id(None, "info", {})["trace_id"] == "-"
