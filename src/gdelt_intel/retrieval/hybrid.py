"""Hybrid retrieval: ACL-predicated dense search, keyword search, RRF fusion, exact lookup."""

from __future__ import annotations

import datetime as dt
import time
import uuid
from collections.abc import Sequence
from typing import Any

import psycopg

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.clock import Clock, SystemClock
from gdelt_intel.ingestion.embedder import EmbedderProtocol
from gdelt_intel.retrieval.dense import RetrievedChunk, dense_retrieve
from gdelt_intel.retrieval.exact import exact_retrieve, extract_identifiers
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
    reference_date: dt.date | None = None,
    clock: Clock | None = None,
    exact_lookup: bool = True,
) -> tuple[list[RetrievedChunk], dict[str, float]]:
    """Run ACL-filtered dense + FTS retrieval inside `tenant_tx` and fuse with RRF (`k=60`).

    With `exact_lookup`, passages containing a record number named in the question go first.
    """
    resolved_ref = (
        reference_date
        if reference_date is not None
        else (clock.today() if clock is not None else SystemClock().today())
    )
    active_filters = filters
    if active_filters is None and use_query_parser:
        active_filters = parse_query_filters(query, reference_date=resolved_ref)

    embed_input = f"{query_prefix}{query}" if query_prefix else query
    t_emb_0 = time.perf_counter()
    query_vec = (await embedder.embed_texts([embed_input]))[0]
    embed_ms = round((time.perf_counter() - t_emb_0) * 1000.0, 2)

    async def _run_both(
        flt: QueryFilters | None, only: Sequence[str] | None = source_types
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
            source_types=only,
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
            source_types=only,
            tsv_column=tsv_column,
        )
        f_ms = round((time.perf_counter() - t_f0) * 1000.0, 2)
        return d_hits, f_hits, d_ms, f_ms

    dense_hits, fts_hits, dense_ms, fts_ms = await _run_both(active_filters)
    t_rrf_0 = time.perf_counter()
    fused = rrf_fuse([dense_hits, fts_hits], k=rrf_k, top_k=top_k)

    # News belongs to a country, a company's own file only mentions some. "Where did the container
    # stop on its way from Singapore?" must not lose the memo that is filed under Germany.
    own_files_next = (
        active_filters is not None
        and bool(active_filters.countries)
        and not active_filters.date_from
        and (source_types is None or "tenant_doc" in source_types)
    )

    # Relax recent 2026 date bounds if country+date yielded < 3 hits; keep < 2025 dates strict
    # Guard against loosening explicit historical ranges before the active calendar year.
    if (
        len(fused) < 3
        and not own_files_next  # those take the place of what a wider search would find
        and active_filters is not None
        and active_filters.countries
        and (
            active_filters.date_from is None
            or active_filters.date_from >= dt.date(resolved_ref.year, 1, 1)
        )
        and (active_filters.date_from is not None or active_filters.date_to is not None)
    ):
        country_only = QueryFilters(countries=active_filters.countries, notes=active_filters.notes)
        d2, f2, d2_ms, f2_ms = await _run_both(country_only)
        dense_ms = round(dense_ms + d2_ms, 2)
        fts_ms = round(fts_ms + f2_ms, 2)
        fused = rrf_fuse([dense_hits, fts_hits, d2, f2], k=rrf_k, top_k=top_k)

    if own_files_next:
        d3, f3, d3_ms, f3_ms = await _run_both(None, ["tenant_doc"])
        dense_ms, fts_ms = round(dense_ms + d3_ms, 2), round(fts_ms + f3_ms, 2)
        fused = rrf_fuse([dense_hits, fts_hits, d3, f3], k=rrf_k, top_k=top_k)

    rrf_ms = round((time.perf_counter() - t_rrf_0) * 1000.0, 2)

    t_exact_0 = time.perf_counter()
    identifiers = extract_identifiers(query) if exact_lookup else []
    exact_hits = await exact_retrieve(
        conn,
        identifiers=identifiers,
        query_embedding=query_vec,
        auth_ctx=auth_ctx,
        source_types=source_types,
        embed_column=embed_column,
    )
    if exact_hits:
        exact_ids = {c.chunk_id for c in exact_hits}
        # Same score scale as the fused list, so whatever sorts by score keeps them first.
        top_score = max((c.rrf_score or 0.0 for c in fused), default=0.0)
        pinned = [
            c.model_copy(update={"rrf_score": round(top_score + 1.0 / (rrf_k + rank), 8)})
            for rank, c in enumerate(exact_hits, start=1)
        ]
        fused = [*pinned, *(c for c in fused if c.chunk_id not in exact_ids)][:top_k]
    exact_ms = round((time.perf_counter() - t_exact_0) * 1000.0, 2)

    return fused, {
        "embed": embed_ms,
        "dense": dense_ms,
        "fts": fts_ms,
        "rrf": rrf_ms,
        "exact": exact_ms,
    }
