"""Hybrid retrieval combining ACL-predicated dense search, FTS, and RRF fusion (§P3.2)."""

from __future__ import annotations

import datetime as dt
import time
import uuid
from collections.abc import Sequence
from typing import Any

import psycopg

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.ingestion.embedder import EmbedderProtocol
from gdelt_intel.retrieval.dense import RetrievedChunk, dense_retrieve
from gdelt_intel.retrieval.query_parser import QueryFilters, parse_query_filters
from gdelt_intel.retrieval.sparse import fts_retrieve


def rrf_fuse(
    ranked_lists: Sequence[Sequence[RetrievedChunk]],
    *,
    k: int = 60,
    top_k: int | None = None,
) -> list[RetrievedChunk]:
    """Fuse ranked chunk lists via Reciprocal Rank Fusion (`sum(1 / (k + rank_r(d)))`).

    Pure function over immutable inputs; deduplicates by `chunk_id`, preserves best per-retriever
    scores, and breaks exact RRF ties deterministically by `str(chunk_id)`.
    """
    if k <= 0:
        raise ValueError("rrf k must be >= 1")
    if top_k is not None and top_k <= 0:
        raise ValueError("top_k must be >= 1 when set")

    scores: dict[uuid.UUID, float] = {}
    best_chunks: dict[uuid.UUID, RetrievedChunk] = {}

    for r_list in ranked_lists:
        seen_in_list: set[uuid.UUID] = set()
        for rank_idx, chunk in enumerate(r_list, start=1):
            cid = chunk.chunk_id
            if cid in seen_in_list:
                continue
            seen_in_list.add(cid)
            scores[cid] = scores.get(cid, 0.0) + (1.0 / (k + rank_idx))

            prev = best_chunks.get(cid)
            if prev is None:
                best_chunks[cid] = chunk.model_copy()
            else:
                merged_cos = max(prev.cosine_similarity, chunk.cosine_similarity)
                if prev.fts_score is None:
                    merged_fts = chunk.fts_score
                elif chunk.fts_score is None:
                    merged_fts = prev.fts_score
                else:
                    merged_fts = max(prev.fts_score, chunk.fts_score)
                best_chunks[cid] = prev.model_copy(
                    update={"cosine_similarity": merged_cos, "fts_score": merged_fts}
                )

    ordered = sorted(
        scores.items(),
        key=lambda kv: (-round(kv[1], 12), str(kv[0])),
    )
    fused: list[RetrievedChunk] = []
    for cid, score in ordered:
        fused.append(best_chunks[cid].model_copy(update={"rrf_score": round(score, 8)}))
        if top_k is not None and len(fused) >= top_k:
            break
    return fused


async def hybrid_retrieve(
    conn: psycopg.AsyncConnection[Any],
    *,
    query: str,
    embedder: EmbedderProtocol,
    auth_ctx: RequestAuthContext,
    top_k: int = 20,
    candidate_k: int = 20,
    rrf_k: int = 60,
    filters: QueryFilters | None = None,
    use_query_parser: bool = True,
    query_prefix: str = "",
    source_types: Sequence[str] | None = None,
    ef_search: int = 40,
    iterative_scan: str = "relaxed_order",
    embed_column: str = "embedding",
    tsv_column: str = "tsv",
) -> tuple[list[RetrievedChunk], dict[str, float]]:
    """Run ACL-filtered dense + FTS retrieval inside `tenant_tx` and fuse with RRF (`k=60`)."""
    active_filters = filters
    if active_filters is None and use_query_parser:
        active_filters = parse_query_filters(query)

    embed_input = f"{query_prefix}{query}" if query_prefix else query
    t_emb_0 = time.perf_counter()
    query_vec = (await embedder.embed_texts([embed_input]))[0]
    embed_ms = round((time.perf_counter() - t_emb_0) * 1000.0, 2)

    async def _run_both(
        flt: QueryFilters | None,
    ) -> tuple[list[RetrievedChunk], list[RetrievedChunk], float, float]:
        t_d0 = time.perf_counter()
        d_hits = await dense_retrieve(
            conn,
            query_embedding=query_vec,
            auth_ctx=auth_ctx,
            top_k=candidate_k,
            ef_search=ef_search,
            iterative_scan=iterative_scan,
            filters=flt,
            source_types=source_types,
            embed_column=embed_column,
        )
        d_ms = round((time.perf_counter() - t_d0) * 1000.0, 2)

        t_f0 = time.perf_counter()
        f_hits = await fts_retrieve(
            conn,
            query=query,
            auth_ctx=auth_ctx,
            top_k=candidate_k,
            filters=flt,
            source_types=source_types,
            tsv_column=tsv_column,
        )
        f_ms = round((time.perf_counter() - t_f0) * 1000.0, 2)
        return d_hits, f_hits, d_ms, f_ms

    dense_hits, fts_hits, dense_ms, fts_ms = await _run_both(active_filters)
    t_rrf_0 = time.perf_counter()
    fused = rrf_fuse([dense_hits, fts_hits], k=rrf_k, top_k=top_k)

    # Relax recent 2026 date bounds if country+date yielded < 3 hits; keep < 2025 dates strict
    if (
        len(fused) < 3
        and active_filters is not None
        and active_filters.countries
        and (active_filters.date_from is None or active_filters.date_from >= dt.date(2026, 1, 1))
        and (active_filters.date_from is not None or active_filters.date_to is not None)
    ):
        country_only = QueryFilters(countries=active_filters.countries, notes=active_filters.notes)
        d2, f2, d2_ms, f2_ms = await _run_both(country_only)
        dense_ms = round(dense_ms + d2_ms, 2)
        fts_ms = round(fts_ms + f2_ms, 2)
        fused = rrf_fuse([dense_hits, fts_hits, d2, f2], k=rrf_k, top_k=top_k)

    rrf_ms = round((time.perf_counter() - t_rrf_0) * 1000.0, 2)
    return fused, {
        "embed": embed_ms,
        "dense": dense_ms,
        "fts": fts_ms,
        "rrf": rrf_ms,
    }
