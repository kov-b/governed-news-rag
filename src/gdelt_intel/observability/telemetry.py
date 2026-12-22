"""OpenTelemetry TracerProvider, W3C trace propagation, auto-instrumentation, and S10 guards."""

from __future__ import annotations

import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from opentelemetry import metrics as otel_metrics
from opentelemetry import propagate, trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SimpleSpanProcessor,
    SpanExporter,
)

from gdelt_intel.config import Settings
from gdelt_intel.observability.metrics import rebind_otel_instruments

_PROVIDER: TracerProvider | None = None
_METER_PROVIDER: MeterProvider | None = None
_OTLP_ATTACHED = False
_METRICS_OTLP_ATTACHED = False
_AUTO_INSTRUMENTED = False


def get_tracer(name: str = "gdelt_intel") -> trace.Tracer:
    """Return an OpenTelemetry tracer bound to the active global TracerProvider."""
    return trace.get_tracer(name, "0.4.0")


def enforce_content_capture_off(settings: Settings) -> None:
    """Enforce Invariant S10: disable prompt/content capture env flags unless opted in."""
    if (
        not settings.otel_capture_content
        or not settings.otel_instrumentation_genai_capture_message_content
    ):
        os.environ["OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT"] = "false"
        os.environ["OTEL_CAPTURE_CONTENT"] = "false"


def configure_telemetry(
    settings: Settings,
    *,
    service_name: str | None = None,
    auto_instrument_libs: bool = True,
    metric_readers: Sequence[MetricReader] | None = None,
) -> TracerProvider:
    """Configure global OTel TracerProvider & MeterProvider once and auto-instrument libs."""
    global _PROVIDER, _METER_PROVIDER, _OTLP_ATTACHED, _METRICS_OTLP_ATTACHED, _AUTO_INSTRUMENTED

    enforce_content_capture_off(settings)

    resource = Resource.create(
        {
            "service.name": service_name or settings.otel_service_name,
            "service.version": "0.4.0",
            "deployment.environment": settings.app_env,
        }
    )

    if _PROVIDER is None:
        _PROVIDER = TracerProvider(resource=resource)
        trace.set_tracer_provider(_PROVIDER)

    if _METER_PROVIDER is None:
        readers: list[MetricReader] = list(metric_readers or [])
        if settings.otel_exporter_otlp_enabled and not _METRICS_OTLP_ATTACHED:
            metrics_ep = str(settings.otel_exporter_otlp_endpoint).rstrip("/") + "/v1/metrics"
            readers.append(PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=metrics_ep)))
            _METRICS_OTLP_ATTACHED = True
        _METER_PROVIDER = MeterProvider(resource=resource, metric_readers=readers)
        otel_metrics.set_meter_provider(_METER_PROVIDER)
        rebind_otel_instruments(_METER_PROVIDER)

    if settings.otel_exporter_otlp_enabled and not _OTLP_ATTACHED:
        endpoint = str(settings.otel_exporter_otlp_endpoint).rstrip("/") + "/v1/traces"
        _PROVIDER.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
        _OTLP_ATTACHED = True

    if auto_instrument_libs and not _AUTO_INSTRUMENTED:
        for cls_obj in (HTTPXClientInstrumentor, PsycopgInstrumentor, RedisInstrumentor):
            factory: Any = cls_obj
            factory().instrument()
        _AUTO_INSTRUMENTED = True

    return _PROVIDER


def instrument_fastapi_app(app: Any) -> None:
    """Idempotently instrument a FastAPI application when telemetry is configured."""
    if getattr(app.state, "_otel_instrumented", False):
        return
    FastAPIInstrumentor.instrument_app(app)
    app.state._otel_instrumented = True


@contextmanager
def attach_span_exporter(exporter: SpanExporter) -> Iterator[SpanExporter]:
    """Temporarily attach a `SimpleSpanProcessor` (e.g. `InMemorySpanExporter`) for tests."""
    provider = _PROVIDER
    if provider is None:
        existing = trace.get_tracer_provider()
        if isinstance(existing, TracerProvider):
            provider = existing
        else:
            provider = TracerProvider(
                resource=Resource.create({"service.name": "gdelt-intel-test"})
            )
            trace.set_tracer_provider(provider)
    processor = SimpleSpanProcessor(exporter)
    provider.add_span_processor(processor)
    try:
        yield exporter
    finally:
        processor.shutdown()


def inject_w3c_traceparent(carrier: dict[str, Any]) -> dict[str, Any]:
    """Inject active OTel W3C `traceparent` (and `tracestate`) into an MCP `_meta` dict."""
    tmp_carrier: dict[str, str] = {}
    propagate.inject(tmp_carrier)
    if "traceparent" in tmp_carrier:
        carrier["traceparent"] = tmp_carrier["traceparent"]
    if "tracestate" in tmp_carrier:
        carrier["tracestate"] = tmp_carrier["tracestate"]
    return carrier


def extract_w3c_context(meta: Any) -> Context | None:
    """Extract parent W3C trace context from incoming MCP `params._meta`."""
    if not isinstance(meta, dict):
        return None
    carrier: dict[str, str] = {}
    tp = meta.get("traceparent")
    if isinstance(tp, str) and tp.strip():
        carrier["traceparent"] = tp.strip()
    ts = meta.get("tracestate")
    if isinstance(ts, str) and ts.strip():
        carrier["tracestate"] = ts.strip()
    if not carrier:
        return None
    return propagate.extract(carrier)


def assert_no_content_captured(
    spans: Sequence[ReadableSpan],
    forbidden_substrings: Sequence[str],
) -> None:
    """Assert S10: no span name, attribute, or event leaks any forbidden sensitive text."""
    needles = [s for s in forbidden_substrings if s]
    for span in spans:
        chunks_to_scan: list[str] = [span.name]
        for k, v in (span.attributes or {}).items():
            chunks_to_scan.append(str(k))
            chunks_to_scan.append(str(v))
        for evt in span.events:
            chunks_to_scan.append(evt.name)
            for ek, ev in (evt.attributes or {}).items():
                chunks_to_scan.append(str(ek))
                chunks_to_scan.append(str(ev))
        blob = "\n".join(chunks_to_scan)
        for needle in needles:
            if needle in blob:
                raise AssertionError(
                    f"S10 violation: forbidden content '{needle[:24]}' found in span '{span.name}'"
                )
