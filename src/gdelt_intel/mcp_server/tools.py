"""Stateless read-only MCP tool schemas, SQL/hybrid executors, and canonical manifest."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from collections.abc import Sequence
from typing import Any, Literal

import psycopg
from pydantic import BaseModel, ConfigDict, Field, field_validator

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import default_mcp_protocol_version
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.ingestion.embedder import EmbedderProtocol
from gdelt_intel.ingestion.reference import load_reference_tables
from gdelt_intel.observability.telemetry import get_tracer
from gdelt_intel.retrieval.access import PUBLIC
from gdelt_intel.retrieval.excerpt import best_excerpt
from gdelt_intel.retrieval.hybrid import hybrid_retrieve
from gdelt_intel.retrieval.limits import folded, limits_open_to
from gdelt_intel.retrieval.query_parser import QueryFilters

MCP_PROTOCOL_VERSION = default_mcp_protocol_version()
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
_SNIPPET_MAX_CHARS = 900
#: Up to this many matching events are listed one by one next to their count.
_LISTED_EVENTS_MAX = 20
#: When there are more, the most reported ones are named instead.
_MOST_REPORTED_MAX = 10


class HybridSearchInput(BaseModel):
    """Input schema for `hybrid_search` (zero identity fields allowed; extra forbidden)."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=512, description="Natural-language search query.")
    date_from: dt.date | None = Field(
        default=None, description="Inclusive start date (YYYY-MM-DD)."
    )
    date_to: dt.date | None = Field(default=None, description="Inclusive end date (YYYY-MM-DD).")
    countries: list[str] | None = Field(
        default=None,
        max_length=5,
        description="Optional ISO-3166-1 alpha-2 country codes (at most 5).",
    )
    source_types: list[Literal["gdelt_event", "tenant_doc"]] | None = Field(
        default=None,
        max_length=2,
        description="Optional corpus source type filter.",
    )
    top_k: int = Field(default=10, ge=1, le=20, description="Maximum items to return.")

    @field_validator("query")
    @classmethod
    def _strip_query(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("query must not be blank")
        return stripped

    @field_validator("countries")
    @classmethod
    def _validate_countries(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned: list[str] = []
        for code in value:
            norm = code.strip().upper()
            if len(norm) != 2 or not norm.isalpha():
                raise ValueError(f"Invalid ISO2 country code: {code!r}")
            cleaned.append(norm)
        return cleaned


class HybridSearchItem(BaseModel):
    """Single authorized snippet item returned by `hybrid_search`."""

    model_config = ConfigDict(extra="forbid")

    source_id: str
    doc_id: str
    tenant_id: str
    access_role: str
    source_uri: str = ""
    title: str
    event_date: str | None = None
    country: str | None = None
    source_type: str
    score: float
    rerank_score: float | None = None
    exact_match: bool = Field(
        default=False, description="True if this passage contains a record number from the query."
    )
    snippet: str = Field(max_length=_SNIPPET_MAX_CHARS)


class HybridSearchOutput(BaseModel):
    """Structured output returned by `hybrid_search`."""

    model_config = ConfigDict(extra="forbid")

    items: list[HybridSearchItem]
    returned_count: int
    more_items: bool = Field(
        default=False, description="True if the list was shortened to fit. A link has the rest."
    )


class QueryEventMetricsInput(BaseModel):
    """Input schema for `query_event_metrics` (zero identity fields allowed; extra forbidden)."""

    model_config = ConfigDict(extra="forbid")

    date_from: dt.date = Field(description="Inclusive event start date (YYYY-MM-DD).")
    date_to: dt.date = Field(description="Inclusive event end date (YYYY-MM-DD).")
    country: str | None = Field(
        default=None,
        pattern=r"^[A-Za-z]{2}$",
        description="Optional ISO-3166-1 alpha-2 action country code.",
    )
    actor: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        description="Optional actor name prefix/substring match.",
    )
    root_code: str | None = Field(
        default=None,
        pattern=r"^[0-9]{2}$",
        description="Optional 2-digit CAMEO root event code.",
    )
    group_by: Literal["day", "month", "root_code", "country"] = Field(
        default="day",
        description="Aggregation dimension.",
    )
    limit: int = Field(default=20, ge=1, le=50, description="Maximum grouped buckets.")

    @field_validator("country")
    @classmethod
    def _upper_country(cls, value: str | None) -> str | None:
        return value.strip().upper() if value is not None else None

    @field_validator("actor")
    @classmethod
    def _strip_actor(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ListLimitsInput(BaseModel):
    """Input schema for `list_limits` (zero identity fields allowed; extra forbidden)."""

    model_config = ConfigDict(extra="forbid")

    place: str | None = Field(
        default=None,
        min_length=2,
        max_length=80,
        description="Optional: a site or desk, or part of its name, such as 'Antwerp'.",
    )
    above: float | None = Field(
        default=None, ge=0, description="Optional: only limits higher than this figure."
    )
    below: float | None = Field(
        default=None, ge=0, description="Optional: only limits lower than this figure."
    )

    @field_validator("place")
    @classmethod
    def _strip_place(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


class ListedLimit(BaseModel):
    """One limit, with the `source_id` of the page of the file that sets it."""

    model_config = ConfigDict(extra="forbid")

    source_id: str
    doc_id: str
    tenant_id: str
    access_role: str
    title: str
    event_date: str | None = None
    country: str | None = None
    record: str
    place: str
    limit: float
    unit: str = Field(description="Limits in different units can't be compared.")


class ListLimitsOutput(BaseModel):
    """Structured output returned by `list_limits`."""

    model_config = ConfigDict(extra="forbid")

    items: list[ListedLimit] = Field(
        description="Every main limit that fits, lowest first. All of them, unless `more_items`."
    )
    returned_count: int
    more_items: bool = Field(
        default=False, description="True if the list was shortened to fit. A link has the rest."
    )
    places: list[str] = Field(
        default_factory=list,
        description="When nothing fits: the places that do have limits which the caller may read.",
    )


class EventMetricBucket(BaseModel):
    """Single aggregated GDELT event metric bucket."""

    model_config = ConfigDict(extra="forbid")

    bucket: str
    event_count: int
    total_articles: int
    total_mentions: int
    mean_goldstein: float | None = None
    mean_tone: float | None = None


class CountedEvents(BaseModel):
    """What was counted. Without it a model can't tell a filtered number from an unfiltered one:
    Claude had the right count and rightly refused to vouch for it (5 of 10 practice questions)."""

    model_config = ConfigDict(extra="forbid")

    date_from: dt.date
    date_to: dt.date
    country: str = Field(description="Its name and two-letter code, or 'all countries'.")
    event_type: str = Field(description="CAMEO root code and its meaning, or 'all types'.")
    # The text itself is not repeated: it is the caller's, and nothing free-form goes back out.
    actor: Literal["all actors", "only actors matching your `actor` text"]


class ListedEvent(BaseModel):
    """One matching event, with the `source_id` of its card."""

    model_config = ConfigDict(extra="forbid")

    source_id: str
    doc_id: str
    tenant_id: str
    access_role: str
    cluster_id: str
    event_date: str
    title: str
    num_sources: int = Field(description="News sites that carried it.")
    num_articles: int = Field(description="Articles about it, on all of those sites.")


class QueryEventMetricsOutput(BaseModel):
    """Structured output returned by `query_event_metrics`."""

    model_config = ConfigDict(extra="forbid")

    counted: CountedEvents = Field(description="The filters behind every number here.")
    group_by: Literal["day", "month", "root_code", "country"]
    buckets: list[EventMetricBucket]
    total_events: int = Field(description="All matching events, including buckets not listed.")
    total_mentions: int = Field(description="Media mentions of all matching events.")
    more_buckets: bool = Field(description="True if `limit` left out some buckets.")
    events: list[ListedEvent] = Field(
        description=(
            f"Every matching event in order of date, when there are at most {_LISTED_EVENTS_MAX}. "
            "Empty when there are more."
        )
    )
    most_reported: list[ListedEvent] = Field(
        default_factory=list,
        description=(
            f"When there are more, and they are grouped by day or month: the {_MOST_REPORTED_MAX} "
            "that most news sites reported, each story once. Never the complete list."
        ),
    )
    most_articles: ListedEvent | None = Field(
        default=None,
        description=(
            "Beside `most_reported`: the story with the most articles. It may be another one, all "
            "of them from a single site."
        ),
    )


# Static parameterized SQL templates keyed by Literal group_by (zero SQL string formatting).
_METRICS_SQL_BY_GROUP: dict[str, str] = {
    "day": """
        SELECT
            event_date::text AS bucket,
            COUNT(*)::int AS event_count,
            COALESCE(SUM(num_articles), 0)::int AS total_articles,
            AVG(goldstein)::double precision AS mean_goldstein,
            AVG(avg_tone)::double precision AS mean_tone,
            COALESCE(SUM(num_mentions), 0)::int AS total_mentions,
            (SUM(COUNT(*)) OVER ())::int AS all_events,
            (SUM(COALESCE(SUM(num_mentions), 0)) OVER ())::int AS all_mentions,
            (COUNT(*) OVER ())::int AS all_buckets
        FROM events
        WHERE event_date >= %s::date
          AND event_date <= %s::date
          AND (%s::text IS NULL OR TRIM(action_country_iso2) = %s::text)
          AND (%s::text IS NULL OR actor1_name ILIKE %s OR actor2_name ILIKE %s)
          AND (%s::text IS NULL OR root_code = %s::text)
        GROUP BY event_date
        ORDER BY event_date ASC
        LIMIT %s
    """,
    "month": """
        SELECT
            TO_CHAR(event_date, 'YYYY-MM') AS bucket,
            COUNT(*)::int AS event_count,
            COALESCE(SUM(num_articles), 0)::int AS total_articles,
            AVG(goldstein)::double precision AS mean_goldstein,
            AVG(avg_tone)::double precision AS mean_tone,
            COALESCE(SUM(num_mentions), 0)::int AS total_mentions,
            (SUM(COUNT(*)) OVER ())::int AS all_events,
            (SUM(COALESCE(SUM(num_mentions), 0)) OVER ())::int AS all_mentions,
            (COUNT(*) OVER ())::int AS all_buckets
        FROM events
        WHERE event_date >= %s::date
          AND event_date <= %s::date
          AND (%s::text IS NULL OR TRIM(action_country_iso2) = %s::text)
          AND (%s::text IS NULL OR actor1_name ILIKE %s OR actor2_name ILIKE %s)
          AND (%s::text IS NULL OR root_code = %s::text)
        GROUP BY TO_CHAR(event_date, 'YYYY-MM')
        ORDER BY bucket ASC
        LIMIT %s
    """,
    "root_code": """
        SELECT
            root_code AS bucket,
            COUNT(*)::int AS event_count,
            COALESCE(SUM(num_articles), 0)::int AS total_articles,
            AVG(goldstein)::double precision AS mean_goldstein,
            AVG(avg_tone)::double precision AS mean_tone,
            COALESCE(SUM(num_mentions), 0)::int AS total_mentions,
            (SUM(COUNT(*)) OVER ())::int AS all_events,
            (SUM(COALESCE(SUM(num_mentions), 0)) OVER ())::int AS all_mentions,
            (COUNT(*) OVER ())::int AS all_buckets
        FROM events
        WHERE event_date >= %s::date
          AND event_date <= %s::date
          AND (%s::text IS NULL OR TRIM(action_country_iso2) = %s::text)
          AND (%s::text IS NULL OR actor1_name ILIKE %s OR actor2_name ILIKE %s)
          AND (%s::text IS NULL OR root_code = %s::text)
        GROUP BY root_code
        ORDER BY event_count DESC, root_code ASC
        LIMIT %s
    """,
    "country": """
        SELECT
            COALESCE(NULLIF(TRIM(action_country_iso2), ''), 'XX') AS bucket,
            COUNT(*)::int AS event_count,
            COALESCE(SUM(num_articles), 0)::int AS total_articles,
            AVG(goldstein)::double precision AS mean_goldstein,
            AVG(avg_tone)::double precision AS mean_tone,
            COALESCE(SUM(num_mentions), 0)::int AS total_mentions,
            (SUM(COUNT(*)) OVER ())::int AS all_events,
            (SUM(COALESCE(SUM(num_mentions), 0)) OVER ())::int AS all_mentions,
            (COUNT(*) OVER ())::int AS all_buckets
        FROM events
        WHERE event_date >= %s::date
          AND event_date <= %s::date
          AND (%s::text IS NULL OR TRIM(action_country_iso2) = %s::text)
          AND (%s::text IS NULL OR actor1_name ILIKE %s OR actor2_name ILIKE %s)
          AND (%s::text IS NULL OR root_code = %s::text)
        GROUP BY COALESCE(NULLIF(TRIM(action_country_iso2), ''), 'XX')
        ORDER BY event_count DESC, bucket ASC
        LIMIT %s
    """,
}


# Event cards are public. The rule is in the queries all the same, as in every other one (S2).
_MOST_REPORTED_SQL = """
    SELECT source_id, doc_id, tenant_id, access_role, cluster_id, event_date, title,
           num_sources, num_articles
    FROM (
        SELECT DISTINCT ON (COALESCE(e.source_url, e.cluster_id))
               c.chunk_id::text AS source_id, c.doc_id::text, c.tenant_id, c.access_role,
               e.cluster_id, e.event_date::text, c.title, e.num_sources, e.num_articles,
               e.num_mentions
        FROM events e
        JOIN documents d ON d.cluster_id = e.cluster_id AND d.deleted_at IS NULL
        JOIN chunks c ON c.doc_id = d.doc_id AND c.chunk_index = 0 AND c.deleted_at IS NULL
        WHERE __PUBLIC__
          AND e.event_date >= %s::date
          AND e.event_date <= %s::date
          AND (%s::text IS NULL OR TRIM(e.action_country_iso2) = %s::text)
          AND (%s::text IS NULL OR e.actor1_name ILIKE %s OR e.actor2_name ILIKE %s)
          AND (%s::text IS NULL OR e.root_code = %s::text)
        ORDER BY COALESCE(e.source_url, e.cluster_id), e.num_mentions DESC, e.cluster_id
    ) AS stories
    ORDER BY num_sources DESC, num_mentions DESC, cluster_id
    LIMIT %s
""".replace("__PUBLIC__", PUBLIC)
_BY_SITES = "ORDER BY num_sources DESC, num_mentions DESC, cluster_id"
_MOST_ARTICLES_SQL = _MOST_REPORTED_SQL.replace(
    _BY_SITES, "ORDER BY num_articles DESC, num_sources DESC, cluster_id"
)
_LISTED_EVENTS_SQL = """
    SELECT c.chunk_id::text AS source_id, c.doc_id::text, c.tenant_id, c.access_role,
           e.cluster_id, e.event_date::text, c.title, e.num_sources, e.num_articles
    FROM events e
    JOIN documents d ON d.cluster_id = e.cluster_id AND d.deleted_at IS NULL
    JOIN chunks c ON c.doc_id = d.doc_id AND c.chunk_index = 0 AND c.deleted_at IS NULL
    WHERE __PUBLIC__
      AND e.event_date >= %s::date
      AND e.event_date <= %s::date
      AND (%s::text IS NULL OR TRIM(e.action_country_iso2) = %s::text)
      AND (%s::text IS NULL OR e.actor1_name ILIKE %s OR e.actor2_name ILIKE %s)
      AND (%s::text IS NULL OR e.root_code = %s::text)
    ORDER BY e.event_date ASC, e.cluster_id ASC
    LIMIT %s
""".replace("__PUBLIC__", PUBLIC)


async def execute_hybrid_search(
    conn: psycopg.AsyncConnection[Any],
    *,
    params: HybridSearchInput,
    auth_ctx: RequestAuthContext,
    embedder: EmbedderProtocol,
    embed_column: str = "embedding",
    exact_lookup: bool = True,
) -> dict[str, Any]:
    """Search what the caller may read and return short snippets, best first."""
    explicit_filters = (
        QueryFilters(
            date_from=params.date_from,
            date_to=params.date_to,
            countries=params.countries or [],
        )
        if (params.date_from is not None or params.date_to is not None or params.countries)
        else None
    )
    tracer = get_tracer("gdelt_intel.retrieval")
    with tracer.start_as_current_span("retrieval pgvector_chunks") as span:
        span.set_attribute("gen_ai.operation.name", "retrieval")
        span.set_attribute("gen_ai.data_source.id", "pgvector_chunks")
        # Results come back in fused order. Reranking happens once, in the agent (audit N11).
        candidate_k = max(params.top_k, 20)
        fused, _ = await hybrid_retrieve(
            conn,
            query=params.query,
            embedder=embedder,
            auth_ctx=auth_ctx,
            top_k=candidate_k,
            candidate_k=max(candidate_k, 20),
            rrf_k=60,
            filters=explicit_filters,
            # A date in a question about a company's files is one that stands in them, not the day
            # they were written, so it is no filter there.
            use_query_parser=explicit_filters is None and params.source_types != ["tenant_doc"],
            query_prefix=QUERY_PREFIX,
            source_types=params.source_types,
            ef_search=160,
            iterative_scan="relaxed_order",
            embed_column=embed_column,
            exact_lookup=exact_lookup,
        )

        ordered = fused
        span.set_attribute("gdelt.returned_count", min(len(ordered), params.top_k))

    items: list[HybridSearchItem] = []
    for chunk in ordered[: params.top_k]:
        score = chunk.rrf_score if chunk.rrf_score is not None else chunk.cosine_similarity
        items.append(
            HybridSearchItem(
                source_id=str(chunk.chunk_id),
                doc_id=str(chunk.doc_id),
                tenant_id=chunk.tenant_id,
                access_role=chunk.access_role,
                source_uri=chunk.source_uri or "",
                title=chunk.title[:200],
                event_date=chunk.event_date.isoformat() if chunk.event_date else None,
                country=chunk.country_iso2.strip() if chunk.country_iso2 else None,
                source_type=chunk.source_type,
                score=round(float(score), 6),
                rerank_score=(
                    round(float(chunk.rerank_score), 6) if chunk.rerank_score is not None else None
                ),
                exact_match=chunk.exact_match,
                snippet=best_excerpt(chunk.text, params.query, limit=_SNIPPET_MAX_CHARS),
            )
        )
    out = HybridSearchOutput(items=items, returned_count=len(items))
    return out.model_dump(mode="json")


async def execute_query_event_metrics(
    conn: psycopg.AsyncConnection[Any],
    *,
    params: QueryEventMetricsInput,
    auth_ctx: RequestAuthContext,
) -> dict[str, Any]:
    """Run parameterized aggregate query over public GDELT `events` inside `tenant_tx`."""
    sql = _METRICS_SQL_BY_GROUP[params.group_by]
    actor_like = f"%{params.actor}%" if params.actor is not None else None
    sql_params: tuple[Any, ...] = (
        params.date_from,
        params.date_to,
        params.country,
        params.country,
        actor_like,
        actor_like,
        actor_like,
        params.root_code,
        params.root_code,
        params.limit,
    )
    tracer = get_tracer("gdelt_intel.retrieval")
    with tracer.start_as_current_span("retrieval postgres_events") as span:
        span.set_attribute("gen_ai.operation.name", "retrieval")
        span.set_attribute("gen_ai.data_source.id", "postgres_events")
        async with tenant_tx(conn, auth_ctx):
            async with conn.cursor() as cur:
                await cur.execute("SET LOCAL statement_timeout = 3000")
                await cur.execute(sql, sql_params)
                rows = await cur.fetchall()
                total_events = int(rows[0][6]) if rows else 0
                listed: list[Any] = []
                most: list[Any] = []
                articles: list[Any] = []
                if 0 < total_events <= _LISTED_EVENTS_MAX:
                    await cur.execute(_LISTED_EVENTS_SQL, (*sql_params[:-1], _LISTED_EVENTS_MAX))
                    listed = await cur.fetchall()
                elif total_events and params.group_by in {"day", "month"}:
                    await cur.execute(_MOST_REPORTED_SQL, (*sql_params[:-1], _MOST_REPORTED_MAX))
                    most = await cur.fetchall()
                    await cur.execute(_MOST_ARTICLES_SQL, (*sql_params[:-1], 1))
                    articles = await cur.fetchall()
        span.set_attribute("gdelt.returned_count", len(rows))

    buckets = [
        EventMetricBucket(
            bucket=_named_country(str(r[0])) if params.group_by == "country" else str(r[0]),
            event_count=int(r[1]),
            total_articles=int(r[2]),
            total_mentions=int(r[5]),
            mean_goldstein=round(float(r[3]), 4) if r[3] is not None else None,
            mean_tone=round(float(r[4]), 4) if r[4] is not None else None,
        )
        for r in rows
    ]
    if params.group_by == "month":
        # A month without events is a zero, and Claude can't tell that from a month left out.
        counted = {b.bucket: b for b in buckets}
        none = {"event_count": 0, "total_articles": 0, "total_mentions": 0}
        buckets = [
            counted.get(month) or EventMetricBucket(bucket=month, **none)
            for month in _months(params.date_from, params.date_to)
        ][: params.limit]
    meaning = load_reference_tables().root_description(params.root_code)
    out = QueryEventMetricsOutput(
        counted=CountedEvents(
            date_from=params.date_from,
            date_to=params.date_to,
            country=_named_country(params.country) if params.country else "all countries",
            event_type=f"{params.root_code} ({(meaning or 'unknown code').capitalize()})"
            if params.root_code
            else "all types",
            actor="only actors matching your `actor` text" if params.actor else "all actors",
        ),
        group_by=params.group_by,
        buckets=buckets,
        total_events=total_events,
        total_mentions=int(rows[0][7]) if rows else 0,
        more_buckets=bool(rows) and int(rows[0][8]) > len(rows),
        # Only a complete list is given here: a partial one would read as if it were everything.
        events=[_listed(r) for r in listed] if len(listed) == total_events else [],
        most_reported=[_listed(r) for r in most],
        most_articles=_listed(articles[0]) if articles else None,
    )
    return out.model_dump(mode="json")


async def execute_list_limits(
    conn: psycopg.AsyncConnection[Any],
    *,
    params: ListLimitsInput,
    auth_ctx: RequestAuthContext,
) -> dict[str, Any]:
    """The main limit of every record that the caller may read, if it fits. Nothing says that there
    are records they may not read."""
    with get_tracer("gdelt_intel.retrieval").start_as_current_span("retrieval limits") as span:
        span.set_attribute("gen_ai.operation.name", "retrieval")
        span.set_attribute("gen_ai.data_source.id", "tenant_limits")
        open_to_them = await limits_open_to(conn, auth_ctx)
        wanted = folded(params.place or "")
        fitting = [
            x
            for x in open_to_them
            if wanted in folded(x.site)
            and (params.above is None or x.value > params.above)
            and (params.below is None or x.value < params.below)
        ]
        span.set_attribute("gdelt.returned_count", len(fitting))
    out = ListLimitsOutput(
        items=[
            ListedLimit(
                source_id=str(x.row["chunk_id"]),
                doc_id=str(x.row["doc_id"]),
                tenant_id=str(x.row["tenant_id"]),
                access_role=str(x.row["access_role"]),
                title=str(x.row["title"])[:200],
                event_date=str(x.row["event_date"]) if x.row["event_date"] else None,
                country=str(x.row["country_iso2"] or "").strip() or None,
                record=x.record,
                place=x.site,
                limit=x.value,
                unit=x.unit,
            )
            for x in fitting
        ],
        returned_count=len(fitting),
        places=[] if fitting else sorted({x.site for x in open_to_them}),
    )
    return out.model_dump(mode="json")


def _months(first: dt.date, last: dt.date) -> list[str]:
    count = (last.year - first.year) * 12 + last.month - first.month
    return [
        f"{first.year + (first.month - 1 + n) // 12}-{(first.month - 1 + n) % 12 + 1:02d}"
        for n in range(count + 1)
    ]


def _listed(row: Sequence[Any]) -> ListedEvent:
    return ListedEvent(**dict(zip(ListedEvent.model_fields, row, strict=True)))


def _named_country(code: str) -> str:
    """ "France (FR)". Readers got "the country coded XX" for events that GDELT couldn't place."""
    name = load_reference_tables().iso2_to_name.get(code)
    return f"{name} ({code})" if name else code if code != "XX" else "place unknown"


def _tool_definitions(allowed_tools: Sequence[str] | None = None) -> list[dict[str, Any]]:
    base_specs: list[dict[str, Any]] = [
        {
            "name": "hybrid_search",
            "title": "Search events and documents",
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
            "description": (
                "Find passages about specific events or company documents. Returns up to `top_k` "
                "passages the caller may read, best first, each with a source_id to cite. If the "
                "question names a record number (such as ACM-2048) or an event cluster ID, copy it "
                "into `query` unchanged: exact matches come first. Not for counting; use "
                "query_event_metrics for totals."
            ),
            "inputSchema": HybridSearchInput.model_json_schema(),
            "outputSchema": HybridSearchOutput.model_json_schema(),
        },
        {
            "name": "query_event_metrics",
            "title": "Count events",
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
            "description": (
                "Count public events and their media mentions in a date range, grouped by day, "
                "month, event type (root_code) or country. `total_events` and `total_mentions` "
                "cover every matching event, even when `limit` shortens the list. When at most "
                f"{_LISTED_EVENTS_MAX} events match, `events` lists each of them with a source_id "
                "to cite. When more do, `most_reported` names the stories that most news sites "
                "had (grouped by day or month). Use it for how many, how much or trend questions, "
                "to list all events of a kind, and for what happened in a place or a period. It "
                "never covers company documents."
            ),
            "inputSchema": QueryEventMetricsInput.model_json_schema(),
            "outputSchema": QueryEventMetricsOutput.model_json_schema(),
        },
        {
            "name": "list_limits",
            "title": "List the main limit of every record",
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
            "description": (
                "List the main limit (the ceiling) of every company record that the caller may "
                "read, each with its place, figure, unit and a source_id to cite. Unlike a search "
                "it leaves no record out. Use it for which, all, how many, the highest or the "
                "lowest, more or less than a figure, to compare places, and before you call one "
                "the only one. A document may set other limits in its text or tables, and those "
                "aren't here: use hybrid_search for them, and before you say there is no limit."
            ),
            "inputSchema": ListLimitsInput.model_json_schema(),
            "outputSchema": ListLimitsOutput.model_json_schema(),
        },
    ]
    if allowed_tools is None:
        return base_specs
    allowed_set = set(allowed_tools)
    return [t for t in base_specs if t["name"] in allowed_set]


def build_tool_manifest(allowed_tools: Sequence[str] | None = None) -> dict[str, Any]:
    """Construct canonical tool manifest with per-tool and overall SHA-256 digests."""
    tools = _tool_definitions(allowed_tools)
    tool_hashes: dict[str, str] = {}
    for spec in tools:
        canonical = json.dumps(
            spec, separators=(",", ":"), sort_keys=True, ensure_ascii=False
        ).encode("utf-8")
        tool_hashes[str(spec["name"])] = hashlib.sha256(canonical).hexdigest()

    overall_canonical = json.dumps(
        {"protocol_version": MCP_PROTOCOL_VERSION, "tools": tools},
        separators=(",", ":"),
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
    manifest_sha256 = hashlib.sha256(overall_canonical).hexdigest()
    return {
        "schema_version": "1.0",
        "protocol_version": MCP_PROTOCOL_VERSION,
        "tools": tools,
        "tool_hashes": tool_hashes,
        "manifest_sha256": manifest_sha256,
    }
