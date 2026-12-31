"""The main limit of every company record, as far as somebody may read them.

A search brings the few files that fit best, so it can never say that something is the only one.
This reads all of them, by the same access rule as any search. Two things use it: the step that
compares limits by code (`agent/limits.py`), and the tool `list_limits`, for Claude.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from itertools import groupby
from typing import Any

import psycopg

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.retrieval.access import MAY_READ, may_read

#: As the last page of each memo has it.
_SENTENCE = re.compile(
    r"control record ([A-Z]{3}-\d{4}) for (.{3,80}?) \([A-Z]{2}\)[^.]*? ceiling of "
    r"(\d[\d,]*(?:\.\d+)?) ([^\s.]+) effective"
)
_SQL = f"""
    SELECT c.chunk_id, c.doc_id, c.chunk_index, c.title, c.text, c.event_date, c.country_iso2,
           c.access_role, c.tenant_id, d.source_uri
    FROM chunks c JOIN documents d ON d.doc_id = c.doc_id AND d.deleted_at IS NULL
    WHERE c.deleted_at IS NULL AND c.source_type = 'tenant_doc'
      AND c.text ~ '(control record|ceiling of)'
      AND {MAY_READ}
    ORDER BY c.doc_id, c.chunk_index
"""  # noqa: S608 - fixed text, the values are parameters


@dataclass(frozen=True)
class Limit:
    record: str
    site: str
    value: float
    unit: str
    row: dict[str, Any]


async def limits_open_to(
    conn: psycopg.AsyncConnection[Any], auth_ctx: RequestAuthContext
) -> list[Limit]:
    """Every limit that this person may read. The rule is in the SQL and in the row security."""
    async with tenant_tx(conn, auth_ctx), conn.cursor() as cur:
        await cur.execute("SET LOCAL statement_timeout = 2000")
        await cur.execute(_SQL, may_read(auth_ctx))
        names = [str(c.name) for c in cur.description or []]
        rows = [dict(zip(names, r, strict=True)) for r in await cur.fetchall()]
    found: dict[str, Limit] = {}
    for _, pages in groupby(rows, key=lambda row: row["doc_id"]):
        text, last = "", {}
        for row in pages:
            text, last = _joined(text, " ".join(str(row["text"]).split())), row
            # a file sets the limit of its own record, and of no other
            if (m := _SENTENCE.search(text)) and m.group(1) in str(row["title"]):
                value = float(m.group(3).replace(",", ""))
                found.setdefault(m.group(1), Limit(m.group(1), m.group(2), value, m.group(4), last))
    return sorted(found.values(), key=lambda x: (x.value, x.record))


def _joined(one: str, other: str) -> str:
    """Pages overlap by a line or so, and the sentence with the limit may stand across two."""
    for n in range(min(len(one), len(other), 400), 11, -1):
        if one.endswith(other[:n]):
            return one + other[n:]
    return f"{one} | {other}"


def folded(text: str) -> str:
    """São Paulo is Sao Paulo."""
    plain = unicodedata.normalize("NFKD", text.lower())
    return " ".join("".join(c for c in plain if not unicodedata.combining(c)).split())
