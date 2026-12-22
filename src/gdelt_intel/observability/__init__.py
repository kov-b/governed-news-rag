"""OpenTelemetry GenAI/MCP instrumentation and Prometheus metrics (§P6.3, S10)."""

from __future__ import annotations

from gdelt_intel.observability.metrics import (
    METRICS_REGISTRY,
    create_metrics_app,
    record_abstention,
    record_cache_outcome,
    record_llm_usage,
    record_mcp_client_duration,
    record_mcp_server_duration,
    record_offload,
    record_rate_limit_rejection,
    record_rbac_denial,
    render_prometheus_metrics,
)
from gdelt_intel.observability.telemetry import (
    assert_no_content_captured,
    attach_span_exporter,
    configure_telemetry,
    enforce_content_capture_off,
    extract_w3c_context,
    get_tracer,
    inject_w3c_traceparent,
    instrument_fastapi_app,
)

__all__ = [
    "METRICS_REGISTRY",
    "assert_no_content_captured",
    "attach_span_exporter",
    "configure_telemetry",
    "create_metrics_app",
    "enforce_content_capture_off",
    "extract_w3c_context",
    "get_tracer",
    "inject_w3c_traceparent",
    "instrument_fastapi_app",
    "record_abstention",
    "record_cache_outcome",
    "record_llm_usage",
    "record_mcp_client_duration",
    "record_mcp_server_duration",
    "record_offload",
    "record_rate_limit_rejection",
    "record_rbac_denial",
    "render_prometheus_metrics",
]
