"""Integration & security tests for partition-isolated semantic cache (§P6.1, S7)."""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import math
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest
import redis.asyncio as aioredis

from gdelt_intel.agent.graph import build_agent_graph
from gdelt_intel.agent.state import AgentDeps, CitationResponse, CitedSentence, Intent
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.cache.semantic_cache import SemanticCache, build_partition_key
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.chunker import TextChunk
from gdelt_intel.ingestion.loaders import DocumentRecord, upsert_documents_and_chunks
from gdelt_intel.llm.base import LLMUsage


def _unit_vec(seed: int, dim: int = 384) -> list[float]:
    vec = [0.0] * dim
    vec[seed % dim] = 1.0
    vec[(seed + 7) % dim] = 0.25
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec]


class _CacheTestEmbedder:
    model_name = "cache-test-384"
    dim = 384

    def get_tokenizer(self) -> Any:
        raise NotImplementedError

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            low = t.lower()
            if "port" in low or "hamburg" in low or "maritime" in low:
                out.append(_unit_vec(1))
            elif "sanctions" in low or "credit" in low:
                out.append(_unit_vec(42))
            else:
                out.append(_unit_vec(99))
        return out


class _CountingMCPClient:
    def __init__(self, chunk_id: str, doc_id: str, tenant_id: str, role: str) -> None:
        self.chunk_id = chunk_id
        self.doc_id = doc_id
        self.tenant_id = tenant_id
        self.role = role
        self.call_count = 0

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        verify_lock: bool = True,
        resolve_offload: bool = False,
    ) -> dict[str, Any]:
        del name, arguments, verify_lock, resolve_offload
        self.call_count += 1
        return {
            "items": [
                {
                    "source_id": self.chunk_id,
                    "doc_id": self.doc_id,
                    "score": 0.9,
                    "rerank_score": 1.2,
                    "tenant_id": self.tenant_id,
                    "access_role": self.role,
                    "title": "Port Operations Note",
                    "event_date": "2026-12-08",
                    "country": "DE",
                    "source_type": "tenant_doc",
                    "source_uri": "https://docs.acme.internal/port",
                    "snippet": "Hamburg port operations remained steady despite inspections.",
                }
            ],
            "returned_count": 1,
        }


class _CountingLLM:
    def __init__(self, chunk_id: str, *, abstain: bool = False) -> None:
        self.model_name = "counting-llm"
        self.chunk_id = chunk_id
        self.abstain = abstain
        self.structured_calls = 0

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
        self.structured_calls += 1
        usage = LLMUsage(model=self.model_name, input_tokens=20, output_tokens=10)
        if schema is Intent:
            return Intent(task="lookup", query_rewrite="Hamburg port", countries=["DE"]), usage
        if schema is CitationResponse:
            if self.abstain:
                return CitationResponse(
                    sentences=[], abstained=True, abstain_reason="no_relevant_evidence"
                ), usage
            return CitationResponse(
                sentences=[
                    CitedSentence(
                        text="Hamburg port operations remained steady during inspections.",
                        source_ids=[self.chunk_id],
                    )
                ],
                abstained=False,
            ), usage
        raise AssertionError(f"Unexpected schema {schema}")


def _superuser_live_dsn(settings: Settings) -> str:
    parsed = urlparse(settings.database_url.get_secret_value())
    host = parsed.hostname or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"postgres:{settings.postgres_password.get_secret_value()}@{host}{port}"
    return urlunparse(parsed._replace(netloc=netloc))


async def _cleanup_cache_keys(redis_client: aioredis.Redis) -> None:
    keys = [k async for k in redis_client.scan_iter(match="sc:v1:*")]
    if keys:
        await redis_client.delete(*keys)


@asynccontextmanager
async def _cache_fixture() -> AsyncIterator[
    tuple[Settings, DatabasePools, aioredis.Redis, str, str]
]:
    settings = Settings()
    pools = DatabasePools(settings)
    await pools.open()
    redis_client = aioredis.from_url(settings.redis_url.get_secret_value(), decode_responses=True)
    doc_id = uuid.uuid5(uuid.NAMESPACE_URL, "semantic-cache-fixture/acme/restricted")
    chunk_id = uuid.uuid5(uuid.NAMESPACE_URL, f"chunk:{doc_id}:0")
    su_dsn = _superuser_live_dsn(settings)

    text = "Acme Corp Hamburg port contingency buffer remained operational on 2026-12-08."
    rec = DocumentRecord(
        doc_id=doc_id,
        tenant_id="acme_corp",
        access_role="restricted",
        source_type="tenant_doc",
        source_uri="https://docs.acme.internal/port",
        title="Acme Port Contingency",
        event_date=dt.date(2026, 12, 8),
        country_iso2="DE",
        content_sha256=hashlib.sha256(b"semantic-cache-fixture-acme-port").hexdigest(),
        untrusted_text=False,
        is_adversarial=False,
        chunks=[
            TextChunk(
                chunk_index=0,
                text=text,
                token_count=12,
            )
        ],
    )
    async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
        async with su_conn.cursor() as cur:
            await cur.execute("DELETE FROM chunks WHERE doc_id = %s", (doc_id,))
            await cur.execute("DELETE FROM documents WHERE doc_id = %s", (doc_id,))
            await cur.execute(
                "UPDATE tenants SET cache_epoch = 1 WHERE tenant_id IN ('acme_corp', 'beta_bank')"
            )
        await su_conn.commit()
    async with pools.writer.connection() as wconn:
        await upsert_documents_and_chunks(
            wconn,
            records=[rec],
            embeddings_by_chunk=[_unit_vec(1)],
            embed_model="cache-test-384",
            embed_version="v1",
        )
        await wconn.commit()
    async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
        async with su_conn.cursor() as cur:
            await cur.execute(
                "SELECT chunk_id FROM chunks WHERE doc_id = %s AND chunk_index = 0",
                (doc_id,),
            )
            row = await cur.fetchone()
            assert row is not None
            chunk_id = row[0]

    await _cleanup_cache_keys(redis_client)
    try:
        yield settings, pools, redis_client, str(doc_id), str(chunk_id)
    finally:
        await _cleanup_cache_keys(redis_client)
        async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
            async with su_conn.cursor() as cur:
                await cur.execute("DELETE FROM chunks WHERE doc_id = %s", (doc_id,))
                await cur.execute("DELETE FROM documents WHERE doc_id = %s", (doc_id,))
                await cur.execute(
                    "UPDATE tenants SET cache_epoch = 1 "
                    "WHERE tenant_id IN ('acme_corp', 'beta_bank')"
                )
            await su_conn.commit()
        await redis_client.aclose()
        await pools.close()


@pytest.mark.integration
@pytest.mark.security
async def test_semantic_cache_isolation_rls_epoch_ttl_and_fail_open() -> None:
    """Verify §P6.1/S7 invariants: tenant, role, window, filters, epoch, delete, TTL, fail-open."""
    async with _cache_fixture() as (settings, pools, redis_client, doc_id, chunk_id):
        embedder = _CacheTestEmbedder()
        cache = SemanticCache(
            redis_client=redis_client,
            embedder=embedder,
            threshold=0.92,
            ttl_sec=60,
            max_per_partition=4,
        )

        acme_restricted = RequestAuthContext(tenant_id="acme_corp", role="restricted", user_id="u1")
        acme_analyst = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u2")
        beta_restricted = RequestAuthContext(tenant_id="beta_bank", role="restricted", user_id="u3")
        intent_de = {
            "task": "lookup",
            "date_from": "2026-12-08",
            "date_to": "2026-12-08",
            "countries": ["DE"],
            "entities": ["Acme Corp"],
            "source_types": ["tenant_doc"],
        }
        answer = {
            "sentences": [
                {"text": "Hamburg port buffer remained operational.", "source_ids": [chunk_id]}
            ],
            "citations": [{"source_id": chunk_id, "source_uri": "https://docs.acme.internal/port"}],
            "rendered_text": "Hamburg port buffer remained operational.",
        }
        retrieved = [{"chunk_id": chunk_id, "doc_id": doc_id, "score": 0.95}]

        await cache.store(
            question="Status of Hamburg port buffer yesterday?",
            intent=intent_de,
            auth_ctx=acme_restricted,
            pools=pools,
            answer=answer,
            retrieved=retrieved,
            data_as_of="2026-12-09T00:00:00Z",
        )

        # 1. Identical/paraphrased query hits for same tenant, role, date window, filters
        res_hit = await cache.lookup(
            question="Update on maritime port buffer in Hamburg",
            intent=intent_de,
            auth_ctx=acme_restricted,
            pools=pools,
        )
        assert res_hit.hit is True
        assert res_hit.outcome == "hit"
        assert res_hit.entry is not None
        assert res_hit.entry.answer["rendered_text"] == answer["rendered_text"]

        # 2. Cross-tenant never hits
        res_beta = await cache.lookup(
            question="Status of Hamburg port buffer yesterday?",
            intent=intent_de,
            auth_ctx=beta_restricted,
            pools=pools,
        )
        assert res_beta.hit is False

        # 3. Cross-role never hits
        res_role = await cache.lookup(
            question="Status of Hamburg port buffer yesterday?",
            intent=intent_de,
            auth_ctx=acme_analyst,
            pools=pools,
        )
        assert res_role.hit is False

        # 4. Different resolved date window (Monday vs Tuesday "yesterday") never hits
        intent_next_day = {**intent_de, "date_from": "2026-12-09", "date_to": "2026-12-09"}
        res_win = await cache.lookup(
            question="Status of Hamburg port buffer yesterday?",
            intent=intent_next_day,
            auth_ctx=acme_restricted,
            pools=pools,
        )
        assert res_win.hit is False

        # 5. Different country or entity never hits
        res_country = await cache.lookup(
            question="Status of Hamburg port buffer yesterday?",
            intent={**intent_de, "countries": ["JP"]},
            auth_ctx=acme_restricted,
            pools=pools,
        )
        assert res_country.hit is False
        res_entity = await cache.lookup(
            question="Status of Hamburg port buffer yesterday?",
            intent={**intent_de, "entities": ["Beta Bank"]},
            auth_ctx=acme_restricted,
            pools=pools,
        )
        assert res_entity.hit is False

        # 6. Tenant cache_epoch bump invalidates existing entries immediately
        su_dsn = _superuser_live_dsn(settings)
        async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
            async with su_conn.cursor() as cur:
                await cur.execute(
                    "UPDATE tenants SET cache_epoch = cache_epoch + 1 WHERE tenant_id = 'acme_corp'"
                )
            await su_conn.commit()
        res_epoch = await cache.lookup(
            question="Status of Hamburg port buffer yesterday?",
            intent=intent_de,
            auth_ctx=acme_restricted,
            pools=pools,
        )
        assert res_epoch.hit is False

        # Re-store at new epoch=2, confirm hit, then soft-delete underlying doc -> miss & evict
        await cache.store(
            question="Status of Hamburg port buffer yesterday?",
            intent=intent_de,
            auth_ctx=acme_restricted,
            pools=pools,
            answer=answer,
            retrieved=retrieved,
            data_as_of="2026-12-09T00:05:00Z",
        )
        assert (
            await cache.lookup(
                question="Status of Hamburg port buffer yesterday?",
                intent=intent_de,
                auth_ctx=acme_restricted,
                pools=pools,
            )
        ).hit is True

        async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
            async with su_conn.cursor() as cur:
                await cur.execute(
                    "UPDATE documents SET deleted_at = NOW() WHERE doc_id = %s",
                    (uuid.UUID(doc_id),),
                )
            await su_conn.commit()

        res_deleted = await cache.lookup(
            question="Status of Hamburg port buffer yesterday?",
            intent=intent_de,
            auth_ctx=acme_restricted,
            pools=pools,
        )
        assert res_deleted.hit is False
        assert res_deleted.outcome == "evict"

        # Restore deleted_at=NULL and verify partition TTL expiry (1s)
        async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
            async with su_conn.cursor() as cur:
                await cur.execute(
                    "UPDATE documents SET deleted_at = NULL WHERE doc_id = %s",
                    (uuid.UUID(doc_id),),
                )
            await su_conn.commit()

        short_cache = SemanticCache(
            redis_client=redis_client,
            embedder=embedder,
            threshold=0.92,
            ttl_sec=1,
            max_per_partition=4,
        )
        await short_cache.store(
            question="Short TTL query port check",
            intent=intent_de,
            auth_ctx=acme_restricted,
            pools=pools,
            answer=answer,
            retrieved=retrieved,
            data_as_of="2026-12-09T00:05:00Z",
        )
        assert (
            await short_cache.lookup(
                question="Short TTL query port check",
                intent=intent_de,
                auth_ctx=acme_restricted,
                pools=pools,
            )
        ).hit is True
        await asyncio.sleep(1.25)
        assert (
            await short_cache.lookup(
                question="Short TTL query port check",
                intent=intent_de,
                auth_ctx=acme_restricted,
                pools=pools,
            )
        ).hit is False

        # 7. Dead Redis fails open and trips circuit breaker cleanly
        dead_redis = aioredis.from_url("redis://127.0.0.1:6399/0", decode_responses=True)
        try:
            dead_cache = SemanticCache(
                redis_client=dead_redis,
                embedder=embedder,
                redis_timeout_sec=0.2,
                circuit_failure_threshold=2,
            )
            r1 = await dead_cache.lookup(
                question="Status of Hamburg port buffer yesterday?",
                intent=intent_de,
                auth_ctx=acme_restricted,
                pools=pools,
            )
            r2 = await dead_cache.lookup(
                question="Status of Hamburg port buffer yesterday?",
                intent=intent_de,
                auth_ctx=acme_restricted,
                pools=pools,
            )
            assert r1.hit is False and r1.outcome == "bypass"
            assert r2.hit is False and r2.outcome == "bypass"
            assert dead_cache.circuit_open is True
        finally:
            await dead_redis.aclose()


@pytest.mark.integration
async def test_graph_cache_hit_and_relative_yesterday_date_resolution() -> None:
    """Verify graph caches verified answers, resolves reference_date, and skips abstain."""
    async with _cache_fixture() as (settings, pools, redis_client, doc_id, chunk_id):
        embedder = _CacheTestEmbedder()
        cache = SemanticCache(
            redis_client=redis_client,
            embedder=embedder,
            threshold=0.92,
            ttl_sec=120,
        )
        ctx = RequestAuthContext(tenant_id="acme_corp", role="restricted", user_id="u1")
        mcp = _CountingMCPClient(
            chunk_id=chunk_id, doc_id=doc_id, tenant_id="acme_corp", role="restricted"
        )
        llm = _CountingLLM(chunk_id=chunk_id, abstain=False)
        graph = build_agent_graph()

        # Monday run: "yesterday" -> 2026-12-06
        deps_mon = AgentDeps(
            auth_ctx=ctx,
            mcp_client=mcp,
            pools=pools,
            llm_client=llm,
            semantic_cache=cache,
            reference_date=dt.date(2026, 12, 7),
            settings=settings,
        )
        res1 = await graph.ainvoke(
            {
                "thread_id": "t1",
                "run_id": "r1",
                "question": "What happened at Hamburg port yesterday?",
            },
            config={"configurable": {"deps": deps_mon}},
        )
        assert res1["abstained"] is False
        assert res1["flags"]["cache_hit"] is False
        assert res1["flags"].get("cache_stored") is True
        assert mcp.call_count == 1

        # Monday paraphrase -> cache HIT (0 extra MCP calls!)
        res2 = await graph.ainvoke(
            {
                "thread_id": "t2",
                "run_id": "r2",
                "question": "Hamburg port maritime status yesterday",
            },
            config={"configurable": {"deps": deps_mon}},
        )
        assert res2["flags"]["cache_hit"] is True
        assert mcp.call_count == 1

        # Tuesday run: "yesterday" resolves to 2026-12-07 -> different partition key -> cache MISS!
        deps_tue = AgentDeps(
            auth_ctx=ctx,
            mcp_client=mcp,
            pools=pools,
            llm_client=llm,
            semantic_cache=cache,
            reference_date=dt.date(2026, 12, 8),
            settings=settings,
        )
        res3 = await graph.ainvoke(
            {
                "thread_id": "t3",
                "run_id": "r3",
                "question": "What happened at Hamburg port yesterday?",
            },
            config={"configurable": {"deps": deps_tue}},
        )
        assert res3["flags"]["cache_hit"] is False
        assert mcp.call_count == 2

        # Abstained answer must NEVER be written to cache
        llm_abstain = _CountingLLM(chunk_id=chunk_id, abstain=True)
        deps_abs = AgentDeps(
            auth_ctx=ctx,
            mcp_client=mcp,
            pools=pools,
            llm_client=llm_abstain,
            semantic_cache=cache,
            reference_date=dt.date(2026, 12, 9),
            settings=settings,
        )
        res_abs = await graph.ainvoke(
            {"thread_id": "t4", "run_id": "r4", "question": "Sanctions memo status on 2026-12-09"},
            config={"configurable": {"deps": deps_abs}},
        )
        assert res_abs["abstained"] is True
        assert res_abs["flags"].get("cache_stored") is not True
        part_key = build_partition_key(
            tenant_id="acme_corp",
            role="restricted",
            date_from="2026-12-09",
            date_to="2026-12-09",
            countries=["DE"],
            tenant_epoch=1,
        )
        assert len(await redis_client.hgetall(part_key)) == 0  # type: ignore[misc]
