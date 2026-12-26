"""ACL-predicated lexical PostgreSQL FTS retriever (`ts_rank_cd`, NOT BM25)."""

from __future__ import annotations

import math
import re
import uuid
from collections.abc import Sequence
from typing import Any

import psycopg

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.retrieval.access import OWN, PUBLIC, may_read
from gdelt_intel.retrieval.dense import RetrievedChunk
from gdelt_intel.retrieval.query_parser import QueryFilters

_ALLOWED_TSV_COLUMNS = frozenset({"tsv", "tsv_ctx"})

_FTS_STOPWORDS = frozenset(
    {
        "about",
        "across",
        "after",
        "against",
        "among",
        "around",
        "between",
        "compare",
        "could",
        "during",
        "event",
        "events",
        "following",
        "from",
        "how",
        "into",
        "involved",
        "recorded",
        "regarding",
        "related",
        "reported",
        "specific",
        "that",
        "their",
        "these",
        "those",
        "through",
        "under",
        "what",
        "when",
        "where",
        "which",
        "while",
        "with",
        "within",
        "would",
    }
)


#: Words of the form that every news item is written in (`ingestion/cards.py`). To look for one of
#: them among the news is to read all the news, and to learn nothing.
IN_EVERY_NEWS_ITEM = frozenset(
    "aggregated article articles average cameo category class cluster coverage first gdelt "
    "goldstein lead mention mentions quad seen size source sources tone".split()
)
_YEAR = re.compile(r"(?:19\d|20[0-3])\d")


def _for_the_news(or_query: str) -> str:
    """The same words without those. The year goes too: it stands in every date, and the date of a
    question is a filter of its own."""
    words = or_query.split(" OR ")
    return " OR ".join(w for w in words if w not in IN_EVERY_NEWS_ITEM and not _YEAR.fullmatch(w))


def _salient_or_websearch(query: str) -> str:
    """Build an `OR`-joined websearch string from non-stopword query terms for FTS fallback."""
    seen: list[str] = []
    for tok in re.findall(r"[A-Za-z0-9]{2,}", query):
        low = tok.lower()
        if low in _FTS_STOPWORDS:
            continue
        if low not in seen:
            seen.append(low)
        if len(seen) >= 12:
            break
    return " OR ".join(seen)


# Two shelves, as in dense.py: one's own files, and the news. Each has its half of the access rule
# and its own words to look for, because a word that stands in every news item finds nothing
# there.
_ONE_SHELF = """
        SELECT c.chunk_id, ts_rank_cd(c.__TSV_COL__, q, 32)::double precision AS fts_score
        FROM chunks c,
             websearch_to_tsquery('english', %s) AS q
        WHERE c.deleted_at IS NULL
          AND c.__TSV_COL__ @@ q
          AND __WHOSE__
          AND (%s::date IS NULL OR c.event_date >= %s::date)
          AND (%s::date IS NULL OR c.event_date <= %s::date)
          AND (%s::text[] IS NULL OR TRIM(c.country_iso2) = ANY(%s::text[]))
          AND (%s::text[] IS NULL OR c.source_type = ANY(%s::text[]))
        ORDER BY fts_score DESC, c.chunk_id ASC
        LIMIT %s"""

_FTS_SQL_TEMPLATE = """
    WITH own_files AS (__OWN_FILES__
    ),
    news AS (__NEWS__
    ),
    best AS (
        SELECT chunk_id, fts_score FROM own_files
        UNION ALL
        SELECT chunk_id, fts_score FROM news
        ORDER BY fts_score DESC, chunk_id ASC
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
        b.fts_score,
        d.untrusted_text,
        d.is_adversarial
    FROM best b
    JOIN chunks c ON c.chunk_id = b.chunk_id
    JOIN documents d ON d.doc_id = c.doc_id AND d.deleted_at IS NULL
    ORDER BY b.fts_score DESC, c.chunk_id ASC
"""

_FTS_SQL_MAP: dict[str, str] = {
    col: _FTS_SQL_TEMPLATE.replace("__OWN_FILES__", _ONE_SHELF.replace("__WHOSE__", OWN))
    .replace("__NEWS__", _ONE_SHELF.replace("__WHOSE__", PUBLIC))
    .replace("__TSV_COL__", col)
    for col in _ALLOWED_TSV_COLUMNS
}


async def _run_fts_query(
    conn: psycopg.AsyncConnection[Any],
    *,
    own_words: str,
    news_words: str,
    auth_ctx: RequestAuthContext,
    top_k: int,
    filters: QueryFilters | None,
    source_types: Sequence[str] | None,
    tsv_column: str,
) -> list[RetrievedChunk]:
    date_from = filters.date_from if filters is not None else None
    date_to = filters.date_to if filters is not None else None
    countries = (
        [c.strip().upper() for c in filters.countries]
        if filters is not None and filters.countries
        else None
    )
    src_types = list(source_types) if source_types else None

    sql = _FTS_SQL_MAP[tsv_column]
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
    own_files = (own_words, *may_read(auth_ctx), *narrowed, top_k)
    news = (news_words, *narrowed, top_k)
    params: tuple[Any, ...] = (*own_files, *news, top_k)
    async with tenant_tx(conn, auth_ctx):
        async with conn.cursor() as cur:
            await cur.execute(sql, params)
            rows = await cur.fetchall()

    out: list[RetrievedChunk] = []
    for row in rows:
        raw_score = (
            float(row[12]) if row[12] is not None and not math.isnan(float(row[12])) else 0.0
        )
        out.append(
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
                cosine_similarity=0.0,
                fts_score=round(raw_score, 6),
                untrusted_text=bool(row[13]),
                is_adversarial=bool(row[14]),
            )
        )
    return out


async def fts_retrieve(
    conn: psycopg.AsyncConnection[Any],
    *,
    query: str,
    auth_ctx: RequestAuthContext,
    top_k: int = 20,
    filters: QueryFilters | None = None,
    source_types: Sequence[str] | None = None,
    tsv_column: str = "tsv",
) -> list[RetrievedChunk]:
    """Retrieve top-k chunks using PostgreSQL FTS (`ts_rank_cd`) with ACL & metadata SQL filters."""
    if top_k <= 0:
        raise ValueError("top_k must be >= 1")
    if tsv_column not in _ALLOWED_TSV_COLUMNS:
        raise ValueError(f"Unsupported tsvector column: {tsv_column!r}")
    clean_q = query.strip()
    if not clean_q:
        return []

    strict_hits = await _run_fts_query(
        conn,
        own_words=clean_q,
        news_words=clean_q,
        auth_ctx=auth_ctx,
        top_k=top_k,
        filters=filters,
        source_types=source_types,
        tsv_column=tsv_column,
    )
    if len(strict_hits) >= top_k:
        return strict_hits[:top_k]

    or_q = _salient_or_websearch(clean_q)
    if not or_q:
        return strict_hits

    broad_hits = await _run_fts_query(
        conn,
        own_words=or_q,
        news_words=_for_the_news(or_q),
        auth_ctx=auth_ctx,
        top_k=top_k,
        filters=filters,
        source_types=source_types,
        tsv_column=tsv_column,
    )
    seen_ids: set[uuid.UUID] = {c.chunk_id for c in strict_hits}
    merged = list(strict_hits)
    for item in broad_hits:
        if item.chunk_id not in seen_ids:
            seen_ids.add(item.chunk_id)
            merged.append(item)
        if len(merged) >= top_k:
            break
    return merged[:top_k]
