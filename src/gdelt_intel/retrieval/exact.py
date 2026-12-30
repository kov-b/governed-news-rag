"""Look up record numbers exactly, instead of hoping that similar words lead to them.

People ask for things by number: "What limit does control record ACM-2048 set?" To vector search a
number is noise, and keyword search ranks it below the ordinary words around it, so a question that
names one exact document could come back without it. Reading the failures on the practice questions
showed that this, not a cautious model, was the main reason answers were missing. So numbers named
in the question are now looked up as written, and those passages go first.

Two rules keep this safe and predictable:

- The access rule is inside the SQL, before anything is ordered or cut off, exactly as in the other
  searches (S2). Naming a document you may not read returns the same nothing as naming one that
  doesn't exist.
- Date and country filters don't apply. A number names one thing, and a date elsewhere in the
  question can only wrongly exclude it.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

import psycopg
from pgvector.psycopg import register_vector_async

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.retrieval.access import MAY_READ, may_read
from gdelt_intel.retrieval.dense import ALLOWED_EMBED_COLUMNS, RetrievedChunk

#: "ACM-2048" style record numbers, and the cluster IDs this system gives to news events.
_IDENTIFIER_RE = re.compile(r"\b(?:[A-Z]{2,6}-\d{3,8}|cls_[0-9a-f]{16})\b")
MAX_IDENTIFIERS = 4
#: Pages of each. The memos here have three.
PAGES_OF_EACH = 3

# Every page of a memo has the number in its title. The page with it in the text goes first.
#
# MATERIALIZED makes PostgreSQL find the matches first and only then order them by similarity.
# Without it the planner may walk the vector index instead and miss the row.
_EXACT_SQL_TEMPLATE = """
    WITH matches AS MATERIALIZED (
        SELECT
            c.chunk_id,
            c.doc_id,
            c.tenant_id,
            c.access_role,
            c.source_type,
            c.title,
            c.chunk_index,
            c.text,
            c.token_count,
            c.event_date,
            c.country_iso2,
            c.__EMBED_COL__ AS embedding
        FROM chunks c
        WHERE c.deleted_at IS NULL
          AND c.tsv @@ phraseto_tsquery('english', %s)
          AND strpos(c.title || ' ' || c.text, %s) > 0
          AND __MAY_READ__
          AND (%s::text[] IS NULL OR c.source_type = ANY(%s::text[]))
    )
    SELECT
        m.chunk_id,
        m.doc_id,
        m.tenant_id,
        m.access_role,
        m.source_type,
        d.source_uri,
        m.title,
        m.chunk_index,
        m.text,
        m.token_count,
        m.event_date,
        m.country_iso2,
        COALESCE(1 - (m.embedding <=> %s::vector), 0)::double precision AS cosine_similarity,
        d.untrusted_text,
        d.is_adversarial
    FROM matches m
    JOIN documents d ON d.doc_id = m.doc_id AND d.deleted_at IS NULL
    ORDER BY strpos(m.text, %s) = 0, cosine_similarity DESC, m.chunk_id ASC
    LIMIT %s
"""
_EXACT_SQL = {
    col: _EXACT_SQL_TEMPLATE.replace("__EMBED_COL__", col).replace("__MAY_READ__", MAY_READ)
    for col in ALLOWED_EMBED_COLUMNS
}


#: The two companies' own letters count in any form. Of others only what can't be a year:
#: "mid-2026", "end-2026" and "okt-2026" are no records.
_LOOSELY_WRITTEN = re.compile(
    r"\b(?:(acm|btb)[\s_#\u2010-\u2015\u2212-]{0,3}(\d{4})"
    r"|([a-z]{3})[\u2010-\u2015\u2212-]((?!19|20)\d{4}))\b",
    re.IGNORECASE,
)


def written_out(question: str) -> str:
    """ "acm-2066" and "ACM 2066" are ACM-2066. The search and every check know only that form."""

    def in_full(m: re.Match[str]) -> str:
        return f"{(m[1] or m[3]).upper()}-{m[2] or m[4]}"

    return _LOOSELY_WRITTEN.sub(in_full, question)


def all_identifiers(text: str) -> list[str]:
    """The record numbers and cluster IDs of a text, in order, without repeats."""
    return list(dict.fromkeys(_IDENTIFIER_RE.findall(text)))


def extract_identifiers(question: str) -> list[str]:
    """The same for a question. Only the first few are looked up."""
    return all_identifiers(question)[:MAX_IDENTIFIERS]


def left_out(question: str) -> list[str]:
    """The records of a question that aren't looked up. The reply says so."""
    return all_identifiers(question)[MAX_IDENTIFIERS:]


async def exact_retrieve(
    conn: psycopg.AsyncConnection[Any],
    *,
    identifiers: Sequence[str],
    query_embedding: Sequence[float],
    auth_ctx: RequestAuthContext,
    per_identifier: int = PAGES_OF_EACH,
    source_types: Sequence[str] | None = None,
    embed_column: str = "embedding",
) -> list[RetrievedChunk]:
    """Return the passages that contain each identifier, taking turns so none crowds out another."""
    if not identifiers:
        return []
    sql = _EXACT_SQL[embed_column]
    await register_vector_async(conn)
    kinds = list(source_types) if source_types else None
    vec = [float(v) for v in query_embedding]

    found: list[list[RetrievedChunk]] = []
    async with tenant_tx(conn, auth_ctx):
        async with conn.cursor() as cur:
            for identifier in identifiers:
                await cur.execute(
                    sql,
                    (
                        identifier,
                        identifier,
                        *may_read(auth_ctx),
                        kinds,
                        kinds,
                        vec,
                        identifier,
                        per_identifier,
                    ),
                )
                found.append([_to_chunk(row) for row in await cur.fetchall()])

    ordered: dict[Any, RetrievedChunk] = {}
    for turn in range(per_identifier):
        for hits in found:
            if turn < len(hits):
                ordered.setdefault(hits[turn].chunk_id, hits[turn])
    return list(ordered.values())


def _to_chunk(row: Any) -> RetrievedChunk:
    return RetrievedChunk(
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
        cosine_similarity=round(float(row[12]), 6),
        untrusted_text=bool(row[13]),
        is_adversarial=bool(row[14]),
        exact_match=True,
    )
