"""Integration & S10 tests for OpenTelemetry GenAI/MCP traces, W3C propagation, and /metrics."""

from __future__ import annotations

import datetime as dt
import hashlib
import math
import os
import uuid
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx
import psycopg
import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from gdelt_intel.agent.state import CitationResponse, CitedSentence, Intent
from gdelt_intel.api.main import create_app
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES, exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import TokenVerifier, ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.chunker import TextChunk
from gdelt_intel.ingestion.loaders import DocumentRecord, upsert_documents_and_chunks
from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.mcp_server.app import create_mcp_app
from gdelt_intel.observability import (
    assert_no_content_captured,
    attach_span_exporter,
    configure_telemetry,
    create_metrics_app,
)


def _unit_vec(seed: int = 3, dim: int = 384) -> list[float]:
    vec = [0.01] * dim
    vec[seed % dim] = 1.0
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec]


class _TelemetryEmbedder:
    model_name = "otel-test-384"
    dim = 384

    def get_tokenizer(self) -> Any:
        raise NotImplementedError

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [_unit_vec(3) for _ in texts]


class _TelemetryFakeLLM:
    def __init__(self, chunk_id: str) -> None:
        self.model_name = "fake-otel-llm"
        self.chunk_id = chunk_id

    async def generate_text(
        self,
        *,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[str, LLMUsage]:
        del prompt, system_instruction, temperature, max_output_tokens
        return "ok", LLMUsage(model=self.model_name, input_tokens=8, output_tokens=3)

    async def generate_structured(
        self,
        *,
        prompt: str,
        schema: type[Any],
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[Any, LLMUsage]:
        del prompt, system_instruction, temperature, max_output_tokens
        usage = LLMUsage(model=self.model_name, input_tokens=55, output_tokens=19)
        if schema is Intent:
            return Intent(
                task="lookup", query_rewrite="telemetry port probe", countries=["DE"]
            ), usage
        if schema is CitationResponse:
            return CitationResponse(
                sentences=[
                    CitedSentence(
                        text="German rail hub monitoring remained normal.",
                        source_ids=[self.chunk_id],
                    )
                ],
                abstained=False,
            ), usage
        raise AssertionError(f"Unexpected schema: {schema}")


def _superuser_live_dsn(settings: Settings) -> str:
    parsed = urlparse(settings.database_url.get_secret_value())
    host = parsed.hostname or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"postgres:{settings.postgres_password.get_secret_value()}@{host}{port}"
    return urlunparse(parsed._replace(netloc=netloc))


@pytest.mark.integration
@pytest.mark.security
async def test_unified_trace_genai_attributes_metrics_and_no_content_captured(
    tmp_path: Any,
) -> None:
    """Verify §P6.3 / S10: single trace_id across API->MCP->DB, metrics, and zero PII/prompts."""
    settings = Settings(
        auth_private_key_path=tmp_path / "signing.pem",
        auth_jwks_path=tmp_path / "jwks.json",
        otel_exporter_otlp_enabled=False,
        otel_capture_content=False,
        otel_instrumentation_genai_capture_message_content=False,
    )
    ensure_keypair(settings.auth_private_key_path, settings.auth_jwks_path)
    configure_telemetry(settings)

    pools = DatabasePools(settings)
    await pools.open()

    sentinel_prompt = "SENTINEL_PROMPT_SECRET_DO_NOT_LOG"
    sentinel_canary = "CNRY-acme_corp-deadcafe"
    sentinel_chunk_text = (
        f"Rail hub monitoring briefing on Germany telemetry corridor ({sentinel_canary})."
    )
    doc_id = uuid.uuid5(uuid.NAMESPACE_URL, "otel-telemetry-fixture/acme/restricted")
    rec = DocumentRecord(
        doc_id=doc_id,
        tenant_id="acme_corp",
        access_role="restricted",
        source_type="tenant_doc",
        source_uri="https://docs.acme.internal/rail",
        title="Telemetry Corridor Brief",
        event_date=dt.date(2026, 12, 8),
        country_iso2="DE",
        content_sha256=hashlib.sha256(b"otel-telemetry-fixture-acme").hexdigest(),
        untrusted_text=False,
        is_adversarial=False,
        chunks=[TextChunk(chunk_index=0, text=sentinel_chunk_text, token_count=12)],
    )
    su_dsn = _superuser_live_dsn(settings)
    async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
        async with su_conn.cursor() as cur:
            await cur.execute("DELETE FROM chunks WHERE doc_id = %s", (doc_id,))
            await cur.execute("DELETE FROM documents WHERE doc_id = %s", (doc_id,))
        await su_conn.commit()
    async with pools.writer.connection() as wconn:
        await upsert_documents_and_chunks(
            wconn,
            records=[rec],
            embeddings_by_chunk=[_unit_vec(3)],
            embed_model="otel-test-384",
            embed_version="v1",
        )
        await wconn.commit()
    async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
        async with su_conn.cursor() as cur:
            await cur.execute(
                "SELECT chunk_id::text FROM chunks WHERE doc_id = %s AND chunk_index = 0",
                (doc_id,),
            )
            row = await cur.fetchone()
            assert row is not None
            chunk_id = str(row[0])

    exporter = InMemorySpanExporter()
    try:
        mcp_app = create_mcp_app(
            settings=settings,
            embedder=_TelemetryEmbedder(),
            pools=pools,
        )
        api_verifier = TokenVerifier(
            jwks_path=settings.auth_jwks_path,
            expected_issuer=settings.auth_issuer,
            expected_audience=settings.auth_audience_api,
        )
        api_token = mint_token(
            tenant_id="acme_corp",
            role="restricted",
            user_id="otel-user-9",
            audience=settings.auth_audience_api,
            issuer=settings.auth_issuer,
            private_key_path=settings.auth_private_key_path,
            jwks_path=settings.auth_jwks_path,
            ttl_sec=300,
        )

        with attach_span_exporter(exporter):
            async with mcp_app.router.lifespan_context(mcp_app):
                mcp_transport = httpx.ASGITransport(app=mcp_app)
                mcp_http = httpx.AsyncClient(transport=mcp_transport, base_url="http://mcp.local")

                def _mcp_factory(raw_tok: str, _ctx: RequestAuthContext) -> MCPClient:
                    mcp_tok, _, _ = exchange_api_to_mcp_token(
                        api_token=raw_tok,
                        settings=settings,
                        api_verifier=api_verifier,
                        requested_scopes=MCP_SUPPORTED_SCOPES,
                    )
                    return MCPClient(
                        bearer_token=mcp_tok,
                        base_url="http://mcp.local",
                        clients=[mcp_http],
                    )

                api_app = create_app(
                    settings=settings,
                    llm_client=_TelemetryFakeLLM(chunk_id),
                    mcp_client_factory=_mcp_factory,
                )
                async with api_app.router.lifespan_context(api_app):
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=api_app),
                        base_url="http://api.local",
                    ) as api_client:
                        resp = await api_client.post(
                            "/query",
                            headers={"Authorization": f"Bearer {api_token}"},
                            json={
                                "question": (
                                    f"Summarize rail hub monitoring in DE ({sentinel_prompt})?"
                                )
                            },
                        )
                        assert resp.status_code == 200
                        assert resp.json()["abstained"] is False

                await mcp_http.aclose()

        spans = exporter.get_finished_spans()
        names = [s.name for s in spans]
        assert "invoke_agent gdelt_intel_agent" in names
        assert "chat fake-otel-llm" in names
        assert "execute_tool hybrid_search" in names
        assert names.count("tools/call hybrid_search") >= 2
        assert "retrieval pgvector_chunks" in names

        invoke_span = next(s for s in spans if s.name == "invoke_agent gdelt_intel_agent")
        unified_trace_id = invoke_span.context.trace_id
        for target_name in (
            "chat fake-otel-llm",
            "execute_tool hybrid_search",
            "tools/call hybrid_search",
            "retrieval pgvector_chunks",
        ):
            matching = [s for s in spans if s.name == target_name]
            assert matching, f"Missing span {target_name}"
            assert all(s.context.trace_id == unified_trace_id for s in matching), (
                f"Span {target_name} broke trace continuity!"
            )

        # Verify GenAI + MCP required attributes
        chat_span = next(s for s in spans if s.name == "chat fake-otel-llm")
        chat_attrs = dict(chat_span.attributes or {})
        assert chat_attrs["gen_ai.operation.name"] == "chat"
        assert chat_attrs["gen_ai.request.model"] == "fake-otel-llm"
        assert int(chat_attrs["gen_ai.usage.input_tokens"]) == 55
        assert int(chat_attrs["gen_ai.usage.output_tokens"]) == 19
        assert list(chat_attrs["gen_ai.response.finish_reasons"]) == ["stop"]

        mcp_spans = [s for s in spans if s.name == "tools/call hybrid_search"]
        assert any((s.attributes or {}).get("mcp.method.name") == "tools/call" for s in mcp_spans)
        assert any(
            (s.attributes or {}).get("mcp.protocol.version") == "2026-07-28" for s in mcp_spans
        )
        assert any((s.attributes or {}).get("jsonrpc.request.id") for s in mcp_spans)

        # Verify S10: content capture OFF and zero prompt/chunk/canary/token in spans
        assert os.environ["OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT"] == "false"
        assert_no_content_captured(
            spans,
            [
                sentinel_prompt,
                sentinel_canary,
                "Rail hub monitoring briefing on Germany",
                api_token,
                "otel-user-9",
            ],
        )

        # Verify internal /metrics endpoint exposes all required families
        metrics_app = create_metrics_app()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=metrics_app),
            base_url="http://metrics.local",
        ) as mclient:
            mresp = await mclient.get("/metrics")
            assert mresp.status_code == 200
            body = mresp.text
            for metric_name in (
                "gen_ai_client_token_usage",
                "gen_ai_client_operation_duration_seconds",
                "mcp_client_operation_duration_seconds",
                "mcp_server_operation_duration_seconds",
                "gdelt_cache_requests_total",
                "gdelt_abstentions_total",
                "gdelt_rbac_denials_total",
                "gdelt_offloads_total",
                "gdelt_rate_limit_rejections_total",
            ):
                assert metric_name in body
    finally:
        exporter.shutdown()
        async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
            async with su_conn.cursor() as cur:
                await cur.execute("DELETE FROM chunks WHERE doc_id = %s", (doc_id,))
                await cur.execute("DELETE FROM documents WHERE doc_id = %s", (doc_id,))
            await su_conn.commit()
        await pools.close()
