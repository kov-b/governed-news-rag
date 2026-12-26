"""ACL-predicated dense retrieval via pgvector HNSW iterative scan (S2, S3)."""

from __future__ import annotations

import datetime as dt
import math
import uuid
from collections.abc import Sequence
from typing import Any

import psycopg
from pgvector.psycopg import register_vector_async
from pydantic import BaseModel, Field

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.retrieval.access import OWN, PUBLIC, may_read
from gdelt_intel.retrieval.query_parser import QueryFilters

ALLOWED_EMBED_COLUMNS = frozenset({"embedding", "embedding_ctx", "embedding_v2"})


class RetrievedChunk(BaseModel):
    """Single retrieved text chunk with ACL metadata and optional stage scores."""

    chunk_id: uuid.UUID
    doc_id: uuid.UUID
    tenant_id: str
    access_role: str
    source_type: str
    source_uri: str = ""
    title: str = ""
    chunk_index: int = 0
    text: str
    token_count: int = Field(default=0, ge=0)
    event_date: dt.date | None = None
    country_iso2: str | None = None
    cosine_similarity: float = 0.0
    fts_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None
    exact_match: bool = False
    untrusted_text: bool = False
    is_adversarial: bool = False


_FILTERS = """(%s::date IS NULL OR c.event_date >= %s::date)
          AND (%s::date IS NULL OR c.event_date <= %s::date)
          AND (%s::text[] IS NULL OR TRIM(c.country_iso2) = ANY(%s::text[]))
          AND (%s::text[] IS NULL OR c.source_type = ANY(%s::text[]))"""

# Two shelves, and one search for each.
#
# A vector index looks at the nearest neighbours of a question and only then at whose they are.
# With many companies in one table nearly all of them belong to others, and the search gave up
# before it had found one's own. Nobody was told: a passage was just missing (docs/SCALING.md has
# the numbers). So one's own files are compared one by one. They are few, and nothing can be
# missed; the "+ 0" keeps the planner from using a vector index there. Only the news, the same for
# everybody, has an index.
_DENSE_SQL_TEMPLATE = """
    WITH own_files AS (
        SELECT c.chunk_id, (c.__EMBED_COL__ <=> %s::vector) + 0 AS distance
        FROM chunks c
        WHERE c.deleted_at IS NULL
          AND __OWN__
          AND __FILTERS__
        ORDER BY distance
        LIMIT %s
    ),
    news AS (
        SELECT c.chunk_id, c.__EMBED_COL__ <=> %s::vector AS distance
        FROM chunks c
        WHERE c.deleted_at IS NULL
          AND __PUBLIC__
          AND __FILTERS__
        ORDER BY c.__EMBED_COL__ <=> %s::vector
        LIMIT %s
    ),
    nearest AS (
        SELECT chunk_id, distance FROM own_files
        UNION ALL
        SELECT chunk_id, distance FROM news
        ORDER BY distance, chunk_id
        LIMIT %s
    )
    SELECT
        c.chunk_id,
        c.doc_id,
        c.tenant_id,
        c.access_role,
        c.source_type,
        d.source_uri,
        c.title,
        c.chunk_index,
        c.text,
        c.token_count,
        c.event_date,
        c.country_iso2,
        1.0 - n.distance AS cosine_similarity,
        d.untrusted_text,
        d.is_adversarial
    FROM nearest n
    JOIN chunks c ON c.chunk_id = n.chunk_id
    JOIN documents d ON d.doc_id = c.doc_id AND d.deleted_at IS NULL
    ORDER BY n.distance ASC, c.chunk_id ASC
"""

_DENSE_SQL_MAP: dict[str, str] = {
    col: _DENSE_SQL_TEMPLATE.replace("__EMBED_COL__", col)
    .replace("__FILTERS__", _FILTERS)
    .replace("__OWN__", OWN)
    .replace("__PUBLIC__", PUBLIC)
    for col in ALLOWED_EMBED_COLUMNS
}


async def dense_retrieve(
    conn: psycopg.AsyncConnection[Any],
    *,
    query_embedding: Sequence[float],
    auth_ctx: RequestAuthContext,
    top_k: int = 5,
    ef_search: int = 40,
    iterative_scan: str = "relaxed_order",
    filters: QueryFilters | None = None,
    source_types: Sequence[str] | None = None,
    embed_column: str = "embedding",
) -> list[RetrievedChunk]:
    """Retrieve top-k chunks by cosine similarity with SQL ACL & filters in `tenant_tx`."""
    if top_k <= 0:
        raise ValueError("top_k must be >= 1")
    if embed_column not in _DENSE_SQL_MAP:
        raise ValueError(f"Unsupported embedding column: {embed_column!r}")
    norm_sq = sum(float(v) * float(v) for v in query_embedding)
    if norm_sq <= 0.0 or math.isnan(norm_sq):
        raise ValueError("query_embedding must have positive finite L2 norm")

    vec = [float(v) for v in query_embedding]
    await register_vector_async(conn)

    date_from = filters.date_from if filters is not None else None
    date_to = filters.date_to if filters is not None else None
    countries = (
        [c.strip().upper() for c in filters.countries]
        if filters is not None and filters.countries
        else None
    )
    src_types = list(source_types) if source_types else None

    sql = _DENSE_SQL_MAP[embed_column]
    narrowed = (
        date_from,
        date_from,
        date_to,
        date_to,
        countries,
        countries,
        src_types,
        src_types,
    )
    own_files = (vec, *may_read(auth_ctx), *narrowed, top_k)
    news = (vec, *narrowed, vec, top_k)
    params: tuple[Any, ...] = (*own_files, *news, top_k)
    async with tenant_tx(conn, auth_ctx):
        async with conn.cursor() as cur:
            await cur.execute(f"SET LOCAL hnsw.ef_search = {int(ef_search)}")
            if iterative_scan in ("off", "relaxed_order", "strict_order"):
                await cur.execute(f"SET LOCAL hnsw.iterative_scan = {iterative_scan}")
            await cur.execute(sql, params)
            rows = await cur.fetchall()

    results: list[RetrievedChunk] = []
    for row in rows:
        sim = float(row[12]) if row[12] is not None and not math.isnan(float(row[12])) else 0.0
        results.append(
            RetrievedChunk(
                chunk_id=row[0],
                doc_id=row[1],
                tenant_id=str(row[2]),
                access_role=str(row[3]),
                source_type=str(row[4]),
                source_uri=str(row[5] or ""),
                title=str(row[6] or ""),
                chunk_index=int(row[7]),
                text=str(row[8]),
                token_count=int(row[9]),
                event_date=row[10],
                country_iso2=str(row[11]) if row[11] is not None else None,
                cosine_similarity=round(sim, 6),
                untrusted_text=bool(row[13]),
                is_adversarial=bool(row[14]),
            )
        )
    return results
