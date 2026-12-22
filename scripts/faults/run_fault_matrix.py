"""Automated 6-scenario fault-injection matrix emitting JSON evidence (§P6.7)."""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import io
import json
import re
import subprocess
import time
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx
import psycopg
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel, SecretStr

from gdelt_intel.agent.state import CitationResponse, CitedSentence, Intent
from gdelt_intel.api.main import create_app
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES, exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import TokenVerifier, ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.gdelt_fetcher import FetchMetrics, GdeltFetcher
from gdelt_intel.ingestion.slots import PostgresSlotLedger
from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.llm.resilience import ResilientLLMClient
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.mcp_server.app import create_mcp_app

_FAULT_DIR = Path("reports/faults")
_DOC_ID_RE = re.compile(r'<untrusted_document\s+id="([^"]+)"')


def _extract_cited_id(prompt: str, fallback: str) -> str:
    ids = _DOC_ID_RE.findall(prompt)
    return ids[0] if ids else fallback


class _StubEmbedder:
    model_name = "fault-stub-384"
    dim = 384

    def get_tokenizer(self) -> Any:
        raise NotImplementedError

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vec = [0.0] * 384
        vec[0] = 1.0
        return [vec for _ in texts]


class _FaultStubLLM:
    model_name = "fault-stub-llm"

    def __init__(self, chunk_id: str) -> None:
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
        return "ok", LLMUsage(model=self.model_name, input_tokens=5, output_tokens=2)

    async def generate_structured[T: BaseModel](
        self,
        *,
        prompt: str,
        schema: type[T],
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[T, LLMUsage]:
        del system_instruction, temperature, max_output_tokens
        usage = LLMUsage(model=self.model_name, input_tokens=15, output_tokens=8)
        if schema is Intent:
            return (
                Intent(task="lookup", query_rewrite="Germany port status", countries=["DE"]),
                usage,
            )  # type: ignore[return-value]
        if schema is CitationResponse:
            cited_id = _extract_cited_id(prompt, self.chunk_id)
            return (
                CitationResponse(
                    sentences=[
                        CitedSentence(
                            text="Port status in Hamburg remained operational.",
                            source_ids=[cited_id],
                        )
                    ],
                    abstained=False,
                ),
                usage,
            )  # type: ignore[return-value]
        raise AssertionError(f"Unexpected schema: {schema}")


class _FlakyTimeoutInnerLLM:
    model_name = "flaky-timeout-llm"

    def __init__(self, *, healthy: bool, chunk_id: str) -> None:
        self.healthy = healthy
        self.chunk_id = chunk_id
        self.calls = 0

    async def generate_text(
        self,
        *,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[str, LLMUsage]:
        del prompt, system_instruction, temperature, max_output_tokens
        self.calls += 1
        if not self.healthy:
            raise TimeoutError("HTTP 429 provider rate limit timeout")
        return "recovered", LLMUsage(model=self.model_name, input_tokens=5, output_tokens=2)

    async def generate_structured[T: BaseModel](
        self,
        *,
        prompt: str,
        schema: type[T],
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[T, LLMUsage]:
        del system_instruction, temperature, max_output_tokens
        self.calls += 1
        if not self.healthy:
            raise TimeoutError("HTTP 429 provider rate limit timeout")
        usage = LLMUsage(model=self.model_name, input_tokens=15, output_tokens=8)
        if schema is Intent:
            return (
                Intent(task="lookup", query_rewrite="Germany port", countries=["DE"]),
                usage,
            )  # type: ignore[return-value]
        if schema is CitationResponse:
            cited_id = _extract_cited_id(prompt, self.chunk_id)
            return (
                CitationResponse(
                    sentences=[
                        CitedSentence(
                            text="Recovered provider response from verified corpus.",
                            source_ids=[cited_id],
                        )
                    ],
                    abstained=False,
                ),
                usage,
            )  # type: ignore[return-value]
        raise AssertionError(f"Unexpected schema: {schema}")


def _rewrite_dsn(dsn: str, target_db: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path=f"/{target_db}"))


def _superuser_eval_dsn(base: Settings) -> str:
    parsed = urlparse(base.eval_database_url.get_secret_value())
    host = parsed.hostname or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"postgres:{base.postgres_password.get_secret_value()}@{host}{port}"
    return urlunparse(parsed._replace(netloc=netloc))


def _eval_settings(base: Settings) -> Settings:
    eval_db = urlparse(base.eval_database_url.get_secret_value()).path.lstrip("/")
    return base.model_copy(
        update={
            "database_url": SecretStr(_rewrite_dsn(base.database_url.get_secret_value(), eval_db)),
            "database_url_writer": SecretStr(
                _rewrite_dsn(base.database_url_writer.get_secret_value(), eval_db)
            ),
            "checkpoint_database_url": SecretStr(
                _rewrite_dsn(base.checkpoint_database_url.get_secret_value(), eval_db)
            ),
            "otel_exporter_otlp_enabled": False,
            "semantic_cache_enabled": True,
        }
    )


async def _fetch_sample_chunk_id(settings: Settings) -> str:
    async with await psycopg.AsyncConnection.connect(
        settings.eval_database_url.get_secret_value()
    ) as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT chunk_id::text FROM chunks WHERE tenant_id = 'global_public' LIMIT 1"
            )
            row = await cur.fetchone()
    if row is None:
        raise RuntimeError("No global_public chunk found in eval DB")
    return str(row[0])


async def _docker_cmd_async(*args: str) -> None:
    await asyncio.to_thread(
        subprocess.run, ["docker", *args], check=True, capture_output=True, text=True
    )


async def _wait_container_healthy_async(name: str, timeout_sec: float = 30.0) -> None:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        res = await asyncio.to_thread(
            subprocess.run,
            ["docker", "inspect", "-f", "{{.State.Health.Status}}", name],
            check=False,
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and res.stdout.strip() == "healthy":
            return
        await asyncio.sleep(0.3)
    raise RuntimeError(f"Container {name} did not become healthy in {timeout_sec}s")


def _write_fault_report(name: str, payload: dict[str, Any]) -> None:
    _FAULT_DIR.mkdir(parents=True, exist_ok=True)
    out = _FAULT_DIR / f"{name}.json"
    full = {
        "schema_version": "1.0",
        "kind": "fault_test",
        "phase": "P6",
        "scenario": name,
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        **payload,
    }
    out.write_text(json.dumps(full, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out}: passed={full['passed']} recovery_ms={full['recovery_time_ms']}")


async def _drill_redis_down(settings: Settings, token: str, chunk_id: str) -> None:
    pools = DatabasePools(settings)
    await pools.open()
    verifier = TokenVerifier(
        jwks_path=settings.auth_jwks_path,
        expected_issuer=settings.auth_issuer,
        expected_audience=settings.auth_audience_api,
    )
    mcp_app = create_mcp_app(settings=settings, embedder=_StubEmbedder(), pools=pools)

    class _SyncFactory:
        def __init__(self) -> None:
            self.http = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=mcp_app), base_url="http://mcp.local"
            )

        def __call__(self, raw_tok: str, _ctx: RequestAuthContext) -> MCPClient:
            mcp_tok, _, _ = exchange_api_to_mcp_token(
                api_token=raw_tok,
                settings=settings,
                api_verifier=verifier,
                requested_scopes=MCP_SUPPORTED_SCOPES,
            )
            return MCPClient(bearer_token=mcp_tok, base_url="http://mcp.local", clients=[self.http])

    factory = _SyncFactory()
    api_app = create_app(
        settings=settings,
        llm_client=_FaultStubLLM(chunk_id),
        mcp_client_factory=factory,
        embedder=_StubEmbedder(),
        checkpointer=MemorySaver(),
    )
    try:
        async with mcp_app.router.lifespan_context(mcp_app):
            async with api_app.router.lifespan_context(api_app):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=api_app), base_url="http://api.local"
                ) as client:
                    await _docker_cmd_async("stop", "gdelt-intel-redis")
                    try:
                        h_down = await client.get("/health")
                        q_down = await client.post(
                            "/query",
                            headers={"Authorization": f"Bearer {token}"},
                            json={"question": "Germany port maritime status"},
                        )
                    finally:
                        t_rec_start = time.perf_counter()
                        await _docker_cmd_async("start", "gdelt-intel-redis")
                        await _wait_container_healthy_async("gdelt-intel-redis")

                    h_up = await client.get("/health")
                    recovery_ms = round((time.perf_counter() - t_rec_start) * 1000.0, 2)

        q_json = q_down.json()
        passed = (
            h_down.status_code == 503
            and h_down.json()["dependencies"]["redis"] == "unavailable"
            and q_down.status_code == 200
            and q_json["abstained"] is False
            and q_json["flags"]["cache_outcome"] == "bypass"
            and h_up.status_code == 200
        )
        _write_fault_report(
            "redis_down",
            {
                "expected_behavior": (
                    "/health returns 503 (redis: unavailable); /query succeeds via fail-open "
                    "semantic cache and stricter in-memory rate-limit fallback."
                ),
                "observed_behavior": (
                    f"/health={h_down.status_code} "
                    f"(redis={h_down.json()['dependencies']['redis']}), "
                    f"/query={q_down.status_code} "
                    f"(cache_outcome={q_json['flags']['cache_outcome']}, "
                    f"abstained={q_json['abstained']}), recovered /health={h_up.status_code}."
                ),
                "user_visible_message": q_json["answer"].get("rendered_text", ""),
                "recovery_time_ms": recovery_ms,
                "passed": passed,
            },
        )
        await factory.http.aclose()
    finally:
        await asyncio.to_thread(
            subprocess.run,
            ["docker", "start", "gdelt-intel-redis"],
            check=False,
            capture_output=True,
        )
        await pools.close()


async def _drill_postgres_down(settings: Settings, token: str, chunk_id: str) -> None:
    api_app = create_app(
        settings=settings.model_copy(update={"db_pool_min": 1, "db_pool_max": 2}),
        llm_client=_FaultStubLLM(chunk_id),
        embedder=_StubEmbedder(),
        checkpointer=MemorySaver(),
    )
    async with api_app.router.lifespan_context(api_app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api_app), base_url="http://api.local"
        ) as client:
            await _docker_cmd_async("stop", "gdelt-intel-postgres")
            try:
                h_down = await client.get("/health")
                q_down = await client.post(
                    "/query",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"question": "Germany port maritime status"},
                )
            finally:
                t_rec_start = time.perf_counter()
                await _docker_cmd_async("start", "gdelt-intel-postgres")
                await _wait_container_healthy_async("gdelt-intel-postgres")

            # Wait briefly for pool reconnection check
            for _ in range(15):
                h_up = await client.get("/health")
                if h_up.status_code == 200:
                    break
                await asyncio.sleep(0.2)
            recovery_ms = round((time.perf_counter() - t_rec_start) * 1000.0, 2)

    q_detail = str(q_down.json().get("detail", ""))
    no_leak = "postgresql://" not in q_detail.lower() and "select " not in q_detail.lower()
    passed = (
        h_down.status_code == 503
        and h_down.json()["dependencies"]["postgres"] == "unavailable"
        and q_down.status_code == 503
        and no_leak
        and h_up.status_code == 200
    )
    _write_fault_report(
        "postgres_down",
        {
            "expected_behavior": (
                "/health turns red (503, postgres: unavailable); /query fails safely with 503 and "
                "sanitized user message without exposing DSN or SQL."
            ),
            "observed_behavior": (
                f"/health={h_down.status_code} "
                f"(postgres={h_down.json()['dependencies']['postgres']}), "
                f"/query={q_down.status_code}, recovered /health={h_up.status_code}."
            ),
            "user_visible_message": q_detail,
            "recovery_time_ms": recovery_ms,
            "passed": passed,
        },
    )


async def _drill_mcp_down(settings: Settings, token: str, chunk_id: str) -> None:
    mcp_cfg = settings.model_copy(
        update={
            "mcp_server_url": "http://127.0.0.1:18999/mcp",
            "mcp_tool_timeout_sec": 0.5,
            "semantic_cache_enabled": False,
        }
    )
    pools = DatabasePools(mcp_cfg)
    await pools.open()
    mcp_app = create_mcp_app(settings=mcp_cfg, embedder=_StubEmbedder(), pools=pools)
    verifier = TokenVerifier(
        jwks_path=mcp_cfg.auth_jwks_path,
        expected_issuer=mcp_cfg.auth_issuer,
        expected_audience=mcp_cfg.auth_audience_api,
    )

    api_app = create_app(
        settings=mcp_cfg,
        llm_client=_FaultStubLLM(chunk_id),
        checkpointer=MemorySaver(),
    )
    try:
        async with api_app.router.lifespan_context(api_app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=api_app), base_url="http://api.local"
            ) as client:
                q_down = await client.post(
                    "/query",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"question": "Germany port status"},
                )
                # Restore working MCP transport cleanly
                t_rec_start = time.perf_counter()
                async with mcp_app.router.lifespan_context(mcp_app):
                    mcp_http = httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=mcp_app), base_url="http://mcp.local"
                    )
                    api_app.state.mcp_client_factory = lambda raw_tok, _ctx: MCPClient(
                        bearer_token=exchange_api_to_mcp_token(
                            api_token=raw_tok,
                            settings=mcp_cfg,
                            api_verifier=verifier,
                            requested_scopes=MCP_SUPPORTED_SCOPES,
                        )[0],
                        base_url="http://mcp.local",
                        clients=[mcp_http],
                    )
                    q_up = await client.post(
                        "/query",
                        headers={"Authorization": f"Bearer {token}"},
                        json={"question": "Germany port status"},
                    )
                    recovery_ms = round((time.perf_counter() - t_rec_start) * 1000.0, 2)
                    await mcp_http.aclose()

        qd = q_down.json()
        passed = (
            q_down.status_code == 200
            and qd["abstained"] is True
            and qd["abstain_reason"] == "tool_server_unavailable"
            and q_up.status_code == 200
            and q_up.json()["abstained"] is False
        )
        _write_fault_report(
            "mcp_down",
            {
                "expected_behavior": (
                    "Agent catches MCP transport failure and abstains cleanly with HTTP 200 and "
                    "abstain_reason='tool_server_unavailable'."
                ),
                "observed_behavior": (
                    f"/query={q_down.status_code}, abstained={qd['abstained']}, "
                    f"reason={qd['abstain_reason']}; "
                    f"restored /query abstained={q_up.json()['abstained']}."
                ),
                "user_visible_message": qd["answer"].get("rendered_text", ""),
                "recovery_time_ms": recovery_ms,
                "passed": passed,
            },
        )
    finally:
        await pools.close()


async def _drill_llm_429_timeout(settings: Settings, token: str, chunk_id: str) -> None:
    cfg = settings.model_copy(update={"semantic_cache_enabled": False})
    pools = DatabasePools(cfg)
    await pools.open()
    mcp_app = create_mcp_app(settings=cfg, embedder=_StubEmbedder(), pools=pools)
    verifier = TokenVerifier(
        jwks_path=cfg.auth_jwks_path,
        expected_issuer=cfg.auth_issuer,
        expected_audience=cfg.auth_audience_api,
    )
    inner = _FlakyTimeoutInnerLLM(healthy=False, chunk_id=chunk_id)
    resilient = ResilientLLMClient(
        inner,
        max_retries=1,
        base_delay_sec=0.02,
        failure_threshold=2,
        reset_timeout_sec=1.0,
    )
    mcp_http = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mcp_app), base_url="http://mcp.local"
    )
    api_app = create_app(
        settings=cfg,
        llm_client=resilient,
        mcp_client_factory=lambda raw_tok, _ctx: MCPClient(
            bearer_token=exchange_api_to_mcp_token(
                api_token=raw_tok,
                settings=cfg,
                api_verifier=verifier,
                requested_scopes=MCP_SUPPORTED_SCOPES,
            )[0],
            base_url="http://mcp.local",
            clients=[mcp_http],
        ),
        checkpointer=MemorySaver(),
    )
    try:
        async with mcp_app.router.lifespan_context(mcp_app):
            async with api_app.router.lifespan_context(api_app):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=api_app), base_url="http://api.local"
                ) as client:
                    # 2 failed requests trip the circuit breaker (failure_threshold=2)
                    q1 = await client.post(
                        "/query",
                        headers={"Authorization": f"Bearer {token}"},
                        json={"question": "Germany port status"},
                    )
                    q2 = await client.post(
                        "/query",
                        headers={"Authorization": f"Bearer {token}"},
                        json={"question": "Germany port status"},
                    )
                    breaker_tripped = resilient.circuit_open
                    # Wait for cooldown and recover upstream
                    t_rec = time.perf_counter()
                    inner.healthy = True
                    await asyncio.sleep(1.1)
                    q_up = await client.post(
                        "/query",
                        headers={"Authorization": f"Bearer {token}"},
                        json={"question": "Germany port status"},
                    )
                    recovery_ms = round((time.perf_counter() - t_rec) * 1000.0, 2)

        qd = q2.json()
        passed = (
            q1.status_code == 200
            and qd["abstained"] is True
            and qd["abstain_reason"] == "provider_unavailable"
            and breaker_tripped is True
            and resilient.circuit_open is False
            and q_up.json()["abstained"] is False
        )
        _write_fault_report(
            "llm_429_timeout",
            {
                "expected_behavior": (
                    "429/timeout triggers backoff retries, opens LLM circuit breaker, "
                    "and returns 200 abstained='provider_unavailable'; recovers after cooldown."
                ),
                "observed_behavior": (
                    f"breaker_tripped={breaker_tripped}, abstained={qd['abstained']}, "
                    f"reason={qd['abstain_reason']}, "
                    f"recovered_abstained={q_up.json()['abstained']}."
                ),
                "user_visible_message": qd["answer"].get("rendered_text", ""),
                "recovery_time_ms": recovery_ms,
                "passed": passed,
            },
        )
    finally:
        await mcp_http.aclose()
        await pools.close()


async def _drill_slow_db_timeout(settings: Settings, token: str) -> None:
    cfg = settings.model_copy(
        update={
            "db_statement_timeout_ms": 200,
            "mcp_tool_timeout_sec": 0.4,
            "semantic_cache_enabled": False,
        }
    )
    pools = DatabasePools(cfg)
    await pools.open()
    verifier = TokenVerifier(
        jwks_path=cfg.auth_jwks_path,
        expected_issuer=cfg.auth_issuer,
        expected_audience=cfg.auth_audience_mcp,
    )
    mcp_tok = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="fault-slowdb",
        audience=cfg.auth_audience_mcp,
        issuer=cfg.auth_issuer,
        private_key_path=cfg.auth_private_key_path,
        jwks_path=cfg.auth_jwks_path,
        ttl_sec=120,
        scopes=list(MCP_SUPPORTED_SCOPES),
    )

    async def _slow_exec(
        conn: psycopg.AsyncConnection[Any], _tool_name: str, _parsed: Any, _claims: Any
    ) -> dict[str, Any]:
        async with conn.cursor() as cur:
            await cur.execute("SET LOCAL statement_timeout = 200")
            await cur.execute("SELECT pg_sleep(1.0)")
        return {"items": [], "returned_count": 0}

    mcp_app = create_mcp_app(
        settings=cfg,
        embedder=_StubEmbedder(),
        pools=pools,
        tool_executor_override=_slow_exec,
    )
    async with mcp_app.router.lifespan_context(mcp_app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=mcp_app), base_url="http://mcp.local"
        ) as mclient:
            slow_resp = await mclient.post(
                "/mcp",
                headers={
                    "Authorization": f"Bearer {mcp_tok}",
                    "MCP-Protocol-Version": "2026-07-28",
                    "Mcp-Method": "tools/call",
                    "Mcp-Name": "query_event_metrics",
                },
                json={
                    "jsonrpc": "2.0",
                    "id": "slow-1",
                    "method": "tools/call",
                    "params": {
                        "name": "query_event_metrics",
                        "arguments": {
                            "date_from": "2026-12-08",
                            "date_to": "2026-12-09",
                            "group_by": "day",
                        },
                    },
                },
            )

    # Normal DB query recovers cleanly right afterward
    t_rec = time.perf_counter()
    async with pools.reader.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT 1")
            ok_row = await cur.fetchone()
    recovery_ms = round((time.perf_counter() - t_rec) * 1000.0, 2)
    await pools.close()
    del verifier, token

    err_msg = str(slow_resp.json().get("error", {}).get("message", ""))
    no_sql_leak = "pg_sleep" not in err_msg.lower() and "select " not in err_msg.lower()
    passed = slow_resp.status_code in (500, 504) and no_sql_leak and ok_row == (1,)
    _write_fault_report(
        "slow_db_timeout",
        {
            "expected_behavior": (
                "Postgres statement_timeout cancels runaway query; MCP returns sanitized timeout/"
                "internal error without leaking SQL; next DB query succeeds immediately."
            ),
            "observed_behavior": (
                f"slow_mcp_status={slow_resp.status_code}, no_sql_leak={no_sql_leak}, "
                f"next_query_ok={ok_row == (1,)}."
            ),
            "user_visible_message": err_msg,
            "recovery_time_ms": recovery_ms,
            "passed": passed,
        },
    )


async def _drill_gdelt_404_storm(settings: Settings) -> None:
    anchor = dt.datetime(2099, 1, 1, 0, 0, tzinfo=dt.UTC)
    test_slots = [anchor + dt.timedelta(minutes=15 * i) for i in range(5)]
    mode_fail = True

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("20990101000000.export.CSV", "1\t20990101\n")
    zip_bytes = buf.getvalue()
    zip_md5 = hashlib.md5(zip_bytes).hexdigest()  # noqa: S324

    def _handler(request: httpx.Request) -> httpx.Response:
        if mode_fail:
            return httpx.Response(404, request=request)
        return httpx.Response(200, content=zip_bytes, request=request)

    pools = DatabasePools(settings)
    await pools.open()
    try:
        async with pools.writer.connection() as wconn:
            ledger = PostgresSlotLedger(wconn)
            transport = httpx.MockTransport(_handler)
            async with httpx.AsyncClient(transport=transport) as http_client:
                fetcher = GdeltFetcher(
                    base_url="http://data.gdeltproject.org/gdeltv2/",
                    lastupdate_url="http://data.gdeltproject.org/gdeltv2/lastupdate.txt",
                    client=http_client,
                    max_retries=1,
                    base_delay_sec=0.01,
                )
                metrics = FetchMetrics()
                for slot in test_slots:
                    await fetcher.fetch_slot_export(
                        slot_ts=slot,
                        ledger=ledger,
                        metrics=metrics,
                        walk_back_on_miss=False,
                    )

                storm_statuses = []
                for slot in test_slots:
                    e = await ledger.get(slot)
                    if e is not None:
                        storm_statuses.append((e.status, e.attempts))

                # Switch CDN mock back to 200 OK and verify recovery
                t_rec = time.perf_counter()
                mode_fail = False
                recovered = await fetcher.fetch_slot_export(
                    slot_ts=test_slots[0],
                    ledger=ledger,
                    metrics=metrics,
                    expected_size=len(zip_bytes),
                    expected_md5=zip_md5,
                    walk_back_on_miss=False,
                )
                after_entry = await ledger.get(test_slots[0])
                recovery_ms = round((time.perf_counter() - t_rec) * 1000.0, 2)

            async with await psycopg.AsyncConnection.connect(
                _superuser_eval_dsn(settings)
            ) as su_conn:
                async with su_conn.transaction():
                    async with su_conn.cursor() as cur:
                        await cur.execute(
                            "DELETE FROM ingestion_slots WHERE slot_ts = ANY(%s)",
                            (test_slots,),
                        )
    finally:
        await pools.close()

    passed = (
        len(storm_statuses) == 5
        and all(st == "missing_retry" and att >= 1 for st, att in storm_statuses)
        and recovered is not None
        and after_entry is not None
        and after_entry.status == "ok"
    )
    _write_fault_report(
        "gdelt_404_storm",
        {
            "expected_behavior": (
                "Consecutive GDELT 404 responses record missing_retry slots in ingestion_slots "
                "without raising; gap recovery flips status back to 'ok' once CDN serves 200."
            ),
            "observed_behavior": (
                f"5 storm slots logged missing_retry ({storm_statuses}); recovery returned "
                f"md5_ok={recovered.md5_ok if recovered else False}, "
                f"status={after_entry.status if after_entry else 'none'}."
            ),
            "user_visible_message": "Upstream GDELT slot delayed; gap ledger scheduled retry.",
            "recovery_time_ms": recovery_ms,
            "passed": passed,
        },
    )


async def _run_all() -> int:
    base = Settings()
    ensure_keypair(base.auth_private_key_path, base.auth_jwks_path)
    settings = _eval_settings(base)
    token = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="fault-matrix-user",
        audience=settings.auth_audience_api,
        issuer=settings.auth_issuer,
        private_key_path=settings.auth_private_key_path,
        jwks_path=settings.auth_jwks_path,
        ttl_sec=600,
    )
    chunk_id = await _fetch_sample_chunk_id(settings)

    await _drill_redis_down(settings, token, chunk_id)
    await _drill_postgres_down(settings, token, chunk_id)
    await _drill_mcp_down(settings, token, chunk_id)
    await _drill_llm_429_timeout(settings, token, chunk_id)
    await _drill_slow_db_timeout(settings, token)
    await _drill_gdelt_404_storm(settings)
    return 0


def main() -> int:
    return asyncio.run(_run_all())


if __name__ == "__main__":
    raise SystemExit(main())
