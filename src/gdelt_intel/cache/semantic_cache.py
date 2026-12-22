"""Partition-isolated Redis semantic cache with mandatory RLS evidence re-check (S7)."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import redis.asyncio as aioredis
from redis.exceptions import RedisError

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.ingestion.embedder import EmbedderProtocol
from gdelt_intel.logging import get_logger
from gdelt_intel.observability.metrics import record_cache_outcome

_logger = get_logger("gdelt_intel.cache.semantic_cache")


def normalize_query_text(query: str) -> str:
    """Collapse whitespace for stable cache normalization without erasing case cues."""
    return " ".join(query.strip().split())


def compute_filters_hash(
    *,
    countries: Sequence[str] = (),
    entities: Sequence[str] = (),
    source_types: Sequence[str] = (),
    task: str = "lookup",
) -> str:
    """Hash canonicalized parsed filters deterministically into a short partition suffix."""
    payload = {
        "countries": sorted({c.strip().upper() for c in countries if c.strip()}),
        "entities": sorted({e.strip().lower() for e in entities if e.strip()}),
        "source_types": sorted({s.strip().lower() for s in source_types if s.strip()}),
        "task": (task or "lookup").strip().lower(),
    }
    return hashlib.sha256(
        json.dumps(payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode(
            "utf-8"
        )
    ).hexdigest()[:16]


def build_partition_key(
    *,
    tenant_id: str,
    role: str,
    date_from: str | None,
    date_to: str | None,
    countries: Sequence[str] = (),
    entities: Sequence[str] = (),
    source_types: Sequence[str] = (),
    task: str = "lookup",
    tenant_epoch: int = 1,
) -> str:
    """Build strict partition key `sc:v1:{tenant}:{role}:{date_window}:{filters_hash}:{epoch}`."""
    df = date_from.strip() if date_from else "none"
    dt_end = date_to.strip() if date_to else "none"
    date_window = f"{df}..{dt_end}"
    filters_hash = compute_filters_hash(
        countries=countries,
        entities=entities,
        source_types=source_types,
        task=task,
    )
    return f"sc:v1:{tenant_id}:{role}:{date_window}:{filters_hash}:{int(tenant_epoch)}"


async def fetch_tenant_epoch(pools: DatabasePools, *, tenant_id: str) -> int:
    """Fetch `tenants.cache_epoch` from PostgreSQL (`app_reader` has SELECT on tenants)."""
    async with pools.reader.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT cache_epoch FROM tenants WHERE tenant_id = %s",
                (tenant_id,),
            )
            row = await cur.fetchone()
    return int(row[0]) if row is not None else 1


@dataclass(frozen=True)
class SemanticCacheEntry:
    """Cached verified answer payload paired with float16 embedding and evidence chunk UUIDs."""

    entry_id: str
    normalized_query: str
    embedding_f16_b64: str
    answer: dict[str, Any]
    evidence_chunk_ids: list[str]
    retrieved: list[dict[str, Any]]
    data_as_of: str
    created_at: float


@dataclass(frozen=True)
class CacheLookupResult:
    """Result of a partition-scoped semantic cache lookup + RLS re-check."""

    hit: bool
    partition_key: str
    outcome: str
    similarity: float | None = None
    entry: SemanticCacheEntry | None = None


class _RedisCircuitBreaker:
    """Fail-open circuit breaker preventing repeated timeouts against a downed Redis."""

    def __init__(self, *, failure_threshold: int = 3, reset_timeout_sec: float = 30.0) -> None:
        self._failure_threshold = max(1, failure_threshold)
        self._reset_timeout_sec = max(0.1, reset_timeout_sec)
        self._failures = 0
        self._opened_until = 0.0

    @property
    def is_open(self) -> bool:
        return time.monotonic() < self._opened_until

    def allow_request(self) -> bool:
        return time.monotonic() >= self._opened_until

    def record_success(self) -> None:
        self._failures = 0
        self._opened_until = 0.0

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self._failure_threshold:
            self._opened_until = time.monotonic() + self._reset_timeout_sec


def _encode_f16_b64(vec: Sequence[float]) -> str:
    arr = np.asarray(vec, dtype=np.float32)
    norm = float(np.linalg.norm(arr))
    if norm > 0.0:
        arr = arr / norm
    f16 = arr.astype(np.float16)
    return base64.b64encode(f16.tobytes()).decode("ascii")


def _decode_f16(b64_str: str) -> np.ndarray[Any, np.dtype[np.float32]]:
    raw = base64.b64decode(b64_str.encode("ascii"))
    arr = np.frombuffer(raw, dtype=np.float16).astype(np.float32)
    norm = float(np.linalg.norm(arr))
    if norm > 0.0:
        arr = arr / norm
    return arr


async def _verify_evidence_rls(
    pools: DatabasePools,
    *,
    auth_ctx: RequestAuthContext,
    evidence_chunk_ids: Sequence[str],
) -> bool:
    """Re-verify every cached evidence UUID is still visible and non-deleted under RLS (S7)."""
    if not evidence_chunk_ids:
        return False
    uuids: list[uuid.UUID] = []
    for raw_cid in evidence_chunk_ids:
        try:
            uuids.append(uuid.UUID(str(raw_cid)))
        except ValueError:
            return False

    async with pools.reader.connection() as conn:
        async with tenant_tx(conn, auth_ctx):
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COUNT(DISTINCT c.chunk_id)::int
                    FROM chunks c
                    JOIN documents d ON d.doc_id = c.doc_id
                    WHERE c.chunk_id = ANY(%s)
                      AND c.deleted_at IS NULL
                      AND d.deleted_at IS NULL
                    """,
                    (uuids,),
                )
                row = await cur.fetchone()
    visible_count = int(row[0]) if row is not None else 0
    return visible_count == len(set(uuids))


class SemanticCache:
    """Redis-backed partition-isolated semantic cache with numpy cosine and RLS re-check."""

    def __init__(
        self,
        *,
        redis_client: aioredis.Redis,
        embedder: EmbedderProtocol,
        threshold: float = 0.94,
        ttl_sec: int = 900,
        max_per_partition: int = 256,
        redis_timeout_sec: float = 1.0,
        circuit_failure_threshold: int = 3,
        circuit_reset_sec: float = 30.0,
    ) -> None:
        self._redis = redis_client
        self._embedder = embedder
        self._threshold = threshold
        self._ttl_sec = ttl_sec
        self._max_per_partition = max(1, max_per_partition)
        self._redis_timeout_sec = redis_timeout_sec
        self._breaker = _RedisCircuitBreaker(
            failure_threshold=circuit_failure_threshold,
            reset_timeout_sec=circuit_reset_sec,
        )

    @property
    def threshold(self) -> float:
        return self._threshold

    @property
    def circuit_open(self) -> bool:
        return self._breaker.is_open

    async def lookup(
        self,
        *,
        question: str,
        intent: dict[str, Any],
        auth_ctx: RequestAuthContext,
        pools: DatabasePools,
    ) -> CacheLookupResult:
        """Fetch partition entries, score cosine in numpy, and re-verify evidence under RLS."""
        epoch = await fetch_tenant_epoch(pools, tenant_id=auth_ctx.tenant_id)
        partition_key = build_partition_key(
            tenant_id=auth_ctx.tenant_id,
            role=auth_ctx.role,
            date_from=intent.get("date_from"),
            date_to=intent.get("date_to"),
            countries=list(intent.get("countries") or []),
            entities=list(intent.get("entities") or []),
            source_types=list(intent.get("source_types") or []),
            task=str(intent.get("task") or "lookup"),
            tenant_epoch=epoch,
        )

        if not self._breaker.allow_request():
            record_cache_outcome("bypass")
            return CacheLookupResult(hit=False, partition_key=partition_key, outcome="bypass")

        try:
            async with asyncio.timeout(self._redis_timeout_sec):
                raw_entries: dict[Any, Any] = await self._redis.hgetall(partition_key)
            self._breaker.record_success()
        except (RedisError, TimeoutError, OSError) as exc:
            self._breaker.record_failure()
            _logger.warning("semantic_cache_redis_lookup_bypass", error=str(exc))
            record_cache_outcome("bypass")
            return CacheLookupResult(hit=False, partition_key=partition_key, outcome="bypass")

        if not raw_entries:
            record_cache_outcome("miss")
            return CacheLookupResult(hit=False, partition_key=partition_key, outcome="miss")

        norm_q = normalize_query_text(question)
        q_vecs = await self._embedder.embed_texts([norm_q])
        if not q_vecs:
            record_cache_outcome("miss")
            return CacheLookupResult(hit=False, partition_key=partition_key, outcome="miss")
        q_arr = np.asarray(q_vecs[0], dtype=np.float32)
        q_norm = float(np.linalg.norm(q_arr))
        if q_norm > 0.0:
            q_arr = q_arr / q_norm

        best_entry: SemanticCacheEntry | None = None
        best_sim = -1.0
        for raw_id, raw_val in raw_entries.items():
            try:
                blob = (
                    raw_val.decode("utf-8") if isinstance(raw_val, (bytes, bytearray)) else raw_val
                )
                data = json.loads(blob)
                c_arr = _decode_f16(str(data["embedding_f16_b64"]))
                if c_arr.shape != q_arr.shape:
                    continue
                sim = float(np.dot(q_arr, c_arr))
                if sim >= self._threshold and sim > best_sim:
                    best_sim = sim
                    entry_id = (
                        raw_id.decode("utf-8")
                        if isinstance(raw_id, (bytes, bytearray))
                        else str(raw_id)
                    )
                    best_entry = SemanticCacheEntry(
                        entry_id=entry_id,
                        normalized_query=str(data.get("normalized_query", "")),
                        embedding_f16_b64=str(data["embedding_f16_b64"]),
                        answer=dict(data.get("answer") or {}),
                        evidence_chunk_ids=[str(x) for x in (data.get("evidence_chunk_ids") or [])],
                        retrieved=list(data.get("retrieved") or []),
                        data_as_of=str(data.get("data_as_of", "")),
                        created_at=float(data.get("created_at", 0.0)),
                    )
            except (KeyError, TypeError, ValueError) as exc:
                _logger.debug("semantic_cache_corrupt_entry_skipped", error=str(exc))

        if best_entry is None:
            record_cache_outcome("miss")
            return CacheLookupResult(hit=False, partition_key=partition_key, outcome="miss")

        # Mandatory RLS re-authorization before serving any hit (S7).
        still_authorized = await _verify_evidence_rls(
            pools,
            auth_ctx=auth_ctx,
            evidence_chunk_ids=best_entry.evidence_chunk_ids,
        )
        if not still_authorized:
            try:
                async with asyncio.timeout(self._redis_timeout_sec):
                    await self._redis.hdel(partition_key, best_entry.entry_id)
            except (RedisError, TimeoutError, OSError):
                pass
            record_cache_outcome("evict")
            return CacheLookupResult(
                hit=False,
                partition_key=partition_key,
                outcome="evict",
                similarity=round(best_sim, 6),
            )

        record_cache_outcome("hit")
        return CacheLookupResult(
            hit=True,
            partition_key=partition_key,
            outcome="hit",
            similarity=round(best_sim, 6),
            entry=best_entry,
        )

    async def store(
        self,
        *,
        question: str,
        intent: dict[str, Any],
        auth_ctx: RequestAuthContext,
        pools: DatabasePools,
        answer: dict[str, Any],
        retrieved: list[dict[str, Any]],
        data_as_of: str,
    ) -> str | None:
        """Store a verified, cited, non-abstained answer in its tenant/role/filter partition."""
        rendered_text = str(answer.get("rendered_text", "")).strip()
        citations = list(answer.get("citations") or [])
        if not rendered_text or not citations:
            return None

        evidence_ids: list[str] = []
        seen: set[str] = set()
        for cit in citations:
            cid = str(cit.get("chunk_id") or cit.get("source_id") or "").strip()
            if not cid or cid in seen:
                continue
            try:
                uuid.UUID(cid)
            except ValueError:
                return None
            seen.add(cid)
            evidence_ids.append(cid)

        if not evidence_ids:
            return None

        epoch = await fetch_tenant_epoch(pools, tenant_id=auth_ctx.tenant_id)
        partition_key = build_partition_key(
            tenant_id=auth_ctx.tenant_id,
            role=auth_ctx.role,
            date_from=intent.get("date_from"),
            date_to=intent.get("date_to"),
            countries=list(intent.get("countries") or []),
            entities=list(intent.get("entities") or []),
            source_types=list(intent.get("source_types") or []),
            task=str(intent.get("task") or "lookup"),
            tenant_epoch=epoch,
        )

        if not self._breaker.allow_request():
            record_cache_outcome("bypass")
            return None

        norm_q = normalize_query_text(question)
        q_vecs = await self._embedder.embed_texts([norm_q])
        if not q_vecs:
            return None

        entry_id = hashlib.sha256(norm_q.encode("utf-8")).hexdigest()[:24]
        minimal_retrieved = [
            {
                "chunk_id": str(it.get("chunk_id", "")),
                "doc_id": str(it.get("doc_id", "")),
                "score": float(it.get("score", 0.0)),
                "rerank_score": it.get("rerank_score"),
                "rerank_prob": it.get("rerank_prob"),
                "tenant_id": str(it.get("tenant_id", auth_ctx.tenant_id)),
                "access_role": str(it.get("access_role", auth_ctx.role)),
                "title": str(it.get("title", "")),
                "event_date": it.get("event_date"),
                "country": it.get("country"),
                "source_type": str(it.get("source_type", "")),
                "source_uri": str(it.get("source_uri", "")),
            }
            for it in retrieved
            if str(it.get("chunk_id", "")) in seen
        ]
        payload = {
            "normalized_query": norm_q,
            "embedding_f16_b64": _encode_f16_b64(q_vecs[0]),
            "answer": answer,
            "evidence_chunk_ids": evidence_ids,
            "retrieved": minimal_retrieved,
            "data_as_of": data_as_of,
            "created_at": time.time(),
        }

        try:
            async with asyncio.timeout(self._redis_timeout_sec):
                existing: dict[Any, Any] = await self._redis.hgetall(partition_key)
                if entry_id not in existing and len(existing) >= self._max_per_partition:
                    sortable: list[tuple[float, str]] = []
                    for raw_k, raw_v in existing.items():
                        k_str = (
                            raw_k.decode("utf-8")
                            if isinstance(raw_k, (bytes, bytearray))
                            else str(raw_k)
                        )
                        try:
                            v_blob = (
                                raw_v.decode("utf-8")
                                if isinstance(raw_v, (bytes, bytearray))
                                else raw_v
                            )
                            ts = float(json.loads(v_blob).get("created_at", 0.0))
                        except Exception:
                            ts = 0.0
                        sortable.append((ts, k_str))
                    sortable.sort()
                    to_evict = [
                        k for _, k in sortable[: len(existing) - self._max_per_partition + 1]
                    ]
                    if to_evict:
                        await self._redis.hdel(partition_key, *to_evict)

                await self._redis.hset(
                    partition_key,
                    entry_id,
                    json.dumps(payload, separators=(",", ":"), ensure_ascii=False),
                )
                await self._redis.expire(partition_key, self._ttl_sec)
            self._breaker.record_success()
            record_cache_outcome("store")
            return partition_key
        except (RedisError, TimeoutError, OSError) as exc:
            self._breaker.record_failure()
            _logger.warning("semantic_cache_redis_store_bypass", error=str(exc))
            record_cache_outcome("bypass")
            return None
