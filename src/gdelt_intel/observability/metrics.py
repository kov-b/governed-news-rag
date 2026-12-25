"""Prometheus and OpenTelemetry metrics with strict low-cardinality labels."""

from __future__ import annotations

import threading
import wsgiref.simple_server
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Response
from opentelemetry import metrics as otel_metrics
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

from gdelt_intel.logging import get_logger

_logger = get_logger("gdelt_intel.observability")

METRICS_REGISTRY = CollectorRegistry(auto_describe=True)

# ---------- Prometheus metrics (strictly low-cardinality labels) ----------
PROM_GENAI_TOKENS = Histogram(
    "gen_ai_client_token_usage",
    "Token usage per GenAI call by operation, provider, model, and token type.",
    ["gen_ai_operation_name", "gen_ai_provider_name", "gen_ai_request_model", "gen_ai_token_type"],
    buckets=(10, 50, 150, 400, 800, 1500, 3000, 6000, 12000),
    registry=METRICS_REGISTRY,
)

PROM_GENAI_DURATION = Histogram(
    "gen_ai_client_operation_duration_seconds",
    "Latency of GenAI operations in seconds.",
    ["gen_ai_operation_name", "gen_ai_provider_name", "gen_ai_request_model"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0),
    registry=METRICS_REGISTRY,
)

PROM_MCP_CLIENT_DURATION = Histogram(
    "mcp_client_operation_duration_seconds",
    "MCP client RPC latency in seconds.",
    ["mcp_method_name", "gen_ai_tool_name", "outcome"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
    registry=METRICS_REGISTRY,
)

PROM_MCP_SERVER_DURATION = Histogram(
    "mcp_server_operation_duration_seconds",
    "MCP server RPC handling latency in seconds.",
    ["mcp_method_name", "gen_ai_tool_name", "decision"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
    registry=METRICS_REGISTRY,
)

PROM_CACHE_REQUESTS = Counter(
    "gdelt_cache_requests_total",
    "Semantic cache outcomes (hit, miss, evict, bypass, store).",
    ["outcome"],
    registry=METRICS_REGISTRY,
)

PROM_ABSTENTIONS = Counter(
    "gdelt_abstentions_total",
    "Agent abstentions grouped by low-cardinality reason category.",
    ["reason_category"],
    registry=METRICS_REGISTRY,
)

PROM_RBAC_DENIALS = Counter(
    "gdelt_rbac_denials_total",
    "Authorization / ACL denials by enforcement source.",
    ["source"],
    registry=METRICS_REGISTRY,
)

PROM_OFFLOADS = Counter(
    "gdelt_offloads_total",
    "MCP payloads offloaded to artifacts by tool name.",
    ["tool"],
    registry=METRICS_REGISTRY,
)

PROM_RATE_LIMIT_REJECTIONS = Counter(
    "gdelt_rate_limit_rejections_total",
    "Requests rejected due to rate limits or concurrency backpressure.",
    ["scope"],
    registry=METRICS_REGISTRY,
)

PROM_FEEDBACK_EVENTS = Counter(
    "gdelt_feedback_events_total",
    "Tenant user feedback submissions grouped by rating and reason category.",
    ["rating", "reason_category"],
    registry=METRICS_REGISTRY,
)


def _meter(meter_provider: otel_metrics.MeterProvider | None = None) -> otel_metrics.Meter:
    if meter_provider is not None:
        return meter_provider.get_meter("gdelt_intel.observability", version="0.4.0")
    return otel_metrics.get_meter("gdelt_intel.observability", version="0.4.0")


_OTEL_TOKEN_HIST = _meter().create_histogram(
    name="gen_ai.client.token.usage",
    unit="{token}",
    description="Measures number of input and output tokens used",
)
_OTEL_GENAI_DURATION_HIST = _meter().create_histogram(
    name="gen_ai.client.operation.duration",
    unit="s",
    description="GenAI operation duration",
)
_OTEL_MCP_CLIENT_DURATION_HIST = _meter().create_histogram(
    name="mcp.client.operation.duration",
    unit="s",
    description="MCP client operation duration",
)
_OTEL_MCP_SERVER_DURATION_HIST = _meter().create_histogram(
    name="mcp.server.operation.duration",
    unit="s",
    description="MCP server operation duration",
)
_OTEL_CACHE_COUNTER = _meter().create_counter(
    name="gdelt.cache.requests",
    unit="{request}",
    description="Semantic cache outcomes",
)
_OTEL_ABSTAIN_COUNTER = _meter().create_counter(
    name="gdelt.abstentions",
    unit="{request}",
    description="Agent abstentions by reason category",
)
_OTEL_RBAC_COUNTER = _meter().create_counter(
    name="gdelt.rbac.denials",
    unit="{request}",
    description="RBAC and policy denials",
)
_OTEL_OFFLOAD_COUNTER = _meter().create_counter(
    name="gdelt.offloads",
    unit="{payload}",
    description="MCP payload offloads",
)
_OTEL_RATELIMIT_COUNTER = _meter().create_counter(
    name="gdelt.rate_limit.rejections",
    unit="{request}",
    description="Rate-limit and concurrency rejections",
)


def rebind_otel_instruments(meter_provider: otel_metrics.MeterProvider | None = None) -> None:
    """Bind OTel counters/histograms to the active or supplied `MeterProvider`."""
    global _OTEL_TOKEN_HIST
    global _OTEL_GENAI_DURATION_HIST
    global _OTEL_MCP_CLIENT_DURATION_HIST
    global _OTEL_MCP_SERVER_DURATION_HIST
    global _OTEL_CACHE_COUNTER
    global _OTEL_ABSTAIN_COUNTER
    global _OTEL_RBAC_COUNTER
    global _OTEL_OFFLOAD_COUNTER
    global _OTEL_RATELIMIT_COUNTER

    m = _meter(meter_provider)
    _OTEL_TOKEN_HIST = m.create_histogram(
        name="gen_ai.client.token.usage",
        unit="{token}",
        description="Measures number of input and output tokens used",
    )
    _OTEL_GENAI_DURATION_HIST = m.create_histogram(
        name="gen_ai.client.operation.duration",
        unit="s",
        description="GenAI operation duration",
    )
    _OTEL_MCP_CLIENT_DURATION_HIST = m.create_histogram(
        name="mcp.client.operation.duration",
        unit="s",
        description="MCP client operation duration",
    )
    _OTEL_MCP_SERVER_DURATION_HIST = m.create_histogram(
        name="mcp.server.operation.duration",
        unit="s",
        description="MCP server operation duration",
    )
    _OTEL_CACHE_COUNTER = m.create_counter(
        name="gdelt.cache.requests",
        unit="{request}",
        description="Semantic cache outcomes",
    )
    _OTEL_ABSTAIN_COUNTER = m.create_counter(
        name="gdelt.abstentions",
        unit="{request}",
        description="Agent abstentions by reason category",
    )
    _OTEL_RBAC_COUNTER = m.create_counter(
        name="gdelt.rbac.denials",
        unit="{request}",
        description="RBAC and policy denials",
    )
    _OTEL_OFFLOAD_COUNTER = m.create_counter(
        name="gdelt.offloads",
        unit="{payload}",
        description="MCP payload offloads",
    )
    _OTEL_RATELIMIT_COUNTER = m.create_counter(
        name="gdelt.rate_limit.rejections",
        unit="{request}",
        description="Rate-limit and concurrency rejections",
    )


def _normalize_abstain_category(reason: str) -> str:
    low = reason.lower().strip()
    if low in {
        "no_evidence",
        "below_threshold",
        "citation_drop",
        "llm_declined",
        "budget",
        "tool_error",
        "out_of_scope",
    }:
        return low
    if "out_of_scope" in low or low.startswith("invalid_"):
        return "out_of_scope"
    if any(
        tok in low
        for tok in (
            "no_relevant_evidence",
            "empty_document_context",
            "empty_window",
            "no_authorized",
            "no_docs",
            "no_results",
        )
    ):
        return "no_evidence"
    if "below_threshold" in low:
        return "below_threshold"
    if "citation" in low:
        return "citation_drop"
    if any(tok in low for tok in ("budget", "timeout", "max_rounds", "repeated")):
        return "budget"
    if any(
        tok in low
        for tok in (
            "tool_server",
            "tool_error",
            "provider_unavailable",
            "generation_error",
            "no_llm_client",
        )
    ):
        return "tool_error"
    return "llm_declined"


def record_cache_outcome(outcome: str) -> None:
    """Record a semantic cache hit, miss, evict, bypass, or store."""
    safe = outcome if outcome in {"hit", "miss", "evict", "bypass", "store"} else "other"
    PROM_CACHE_REQUESTS.labels(outcome=safe).inc()
    _OTEL_CACHE_COUNTER.add(1, {"outcome": safe})


def record_abstention(reason: str) -> None:
    """Record an abstention event under a bounded reason category."""
    cat = _normalize_abstain_category(reason)
    PROM_ABSTENTIONS.labels(reason_category=cat).inc()
    _OTEL_ABSTAIN_COUNTER.add(1, {"reason_category": cat})


def record_rbac_denial(source: str) -> None:
    """Record an RBAC or authorization denial (`api`, `mcp`, `thread`, `artifact`)."""
    safe = source if source in {"api", "mcp", "thread", "artifact"} else "other"
    PROM_RBAC_DENIALS.labels(source=safe).inc()
    _OTEL_RBAC_COUNTER.add(1, {"source": safe})


def record_offload(tool: str) -> None:
    """Record an MCP artifact offload."""
    safe = tool if tool in {"hybrid_search", "query_event_metrics"} else "other"
    PROM_OFFLOADS.labels(tool=safe).inc()
    _OTEL_OFFLOAD_COUNTER.add(1, {"tool": safe})


def record_rate_limit_rejection(scope: str) -> None:
    """Record a rate-limit or backpressure rejection: which limit it was, never who ran into it.

    Nobody collects this container's own counters, so the log line is what the alerts in `infra/`
    see.
    """
    _logger.info("turned_away", scope=scope)
    safe = scope if scope in {"api_concurrency", "api_tenant", "mcp_tenant"} else "other"
    PROM_RATE_LIMIT_REJECTIONS.labels(scope=safe).inc()
    _OTEL_RATELIMIT_COUNTER.add(1, {"scope": safe})


def record_llm_usage(
    *,
    operation: str,
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    duration_sec: float,
) -> None:
    """Record GenAI client token usage and operation duration."""
    safe_op = operation or "chat"
    safe_prov = provider or "unknown"
    safe_model = model or "unknown"

    if input_tokens > 0:
        PROM_GENAI_TOKENS.labels(safe_op, safe_prov, safe_model, "input").observe(input_tokens)
        _OTEL_TOKEN_HIST.record(
            input_tokens,
            {
                "gen_ai.operation.name": safe_op,
                "gen_ai.provider.name": safe_prov,
                "gen_ai.request.model": safe_model,
                "gen_ai.token.type": "input",
            },
        )
    if output_tokens > 0:
        PROM_GENAI_TOKENS.labels(safe_op, safe_prov, safe_model, "output").observe(output_tokens)
        _OTEL_TOKEN_HIST.record(
            output_tokens,
            {
                "gen_ai.operation.name": safe_op,
                "gen_ai.provider.name": safe_prov,
                "gen_ai.request.model": safe_model,
                "gen_ai.token.type": "output",
            },
        )
    PROM_GENAI_DURATION.labels(safe_op, safe_prov, safe_model).observe(max(0.0, duration_sec))
    _OTEL_GENAI_DURATION_HIST.record(
        max(0.0, duration_sec),
        {
            "gen_ai.operation.name": safe_op,
            "gen_ai.provider.name": safe_prov,
            "gen_ai.request.model": safe_model,
        },
    )


def record_mcp_client_duration(
    *, method: str, tool_name: str, outcome: str, duration_sec: float
) -> None:
    """Record MCP client RPC latency."""
    tname = tool_name or "none"
    PROM_MCP_CLIENT_DURATION.labels(method, tname, outcome).observe(max(0.0, duration_sec))
    _OTEL_MCP_CLIENT_DURATION_HIST.record(
        max(0.0, duration_sec),
        {"mcp.method.name": method, "gen_ai.tool.name": tname, "outcome": outcome},
    )


def record_mcp_server_duration(
    *, method: str, tool_name: str, decision: str, duration_sec: float
) -> None:
    """Record MCP server RPC latency."""
    tname = tool_name or "none"
    PROM_MCP_SERVER_DURATION.labels(method, tname, decision).observe(max(0.0, duration_sec))
    _OTEL_MCP_SERVER_DURATION_HIST.record(
        max(0.0, duration_sec),
        {"mcp.method.name": method, "gen_ai.tool.name": tname, "decision": decision},
    )


def record_feedback_event(rating: str, reason_category: str) -> None:
    """Record a low-cardinality Prometheus counter for submitted user feedback."""
    PROM_FEEDBACK_EVENTS.labels(rating, reason_category).inc()


def render_prometheus_metrics() -> bytes:
    """Render Prometheus exposition bytes from the isolated metrics registry."""
    return generate_latest(METRICS_REGISTRY)


def create_metrics_app() -> FastAPI:
    """Internal FastAPI app serving `/metrics` on dedicated internal metrics port (9090)."""
    metrics_app = FastAPI(title="gdelt-intel-metrics", docs_url=None, redoc_url=None)

    @metrics_app.get("/metrics")
    async def metrics_endpoint() -> Response:
        return Response(content=render_prometheus_metrics(), media_type=CONTENT_TYPE_LATEST)

    return metrics_app


def start_metrics_wsgi_server(
    *, host: str = "127.0.0.1", port: int = 9090
) -> Callable[[], Awaitable[None]] | wsgiref.simple_server.WSGIServer:
    """Start a lightweight daemon Prometheus HTTP server on the configured internal port."""

    def _app(_environ: dict[str, Any], start_response: Any) -> list[bytes]:
        payload = render_prometheus_metrics()
        start_response("200 OK", [("Content-Type", CONTENT_TYPE_LATEST)])
        return [payload]

    httpd = wsgiref.simple_server.make_server(host, port, _app)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd
