"""Exact lookup on the real database: it finds the record, but only for those who may see it."""

from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import uuid
from collections.abc import AsyncIterator
from typing import Any

import psycopg
import pytest
import pytest_asyncio
from evals.systems import passage_reader

from gdelt_intel.agent.state import AgentDeps
from gdelt_intel.agent.steps.rank import rerank_and_compact_node
from gdelt_intel.auth.context import RequestAuthContext, Role
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.chunker import TextChunk
from gdelt_intel.ingestion.loaders import DocumentRecord, upsert_documents_and_chunks
from gdelt_intel.mcp_server.tools import QueryEventMetricsInput, execute_query_event_metrics
from gdelt_intel.retrieval.hybrid import hybrid_retrieve

pytestmark = [pytest.mark.integration, pytest.mark.security]


class OneDirectionEmbedder:
    """Every text gets the same vector, so vector search can't tell the records apart."""

    model_name = "test-one-direction"
    dim = 384

    def get_tokenizer(self) -> Any:
        raise NotImplementedError

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * 383 for _ in texts]


def _record(number: int, tenant: str, role: Role) -> DocumentRecord:
    code = f"TST-{number}"
    text = f"Control record {code} sets a reserve ceiling of {number} tonnes for the northern yard."
    return DocumentRecord(
        doc_id=uuid.uuid5(uuid.NAMESPACE_URL, f"exact-lookup-test/{number}"),
        tenant_id=tenant,
        access_role=role,
        source_type="tenant_doc",
        source_uri=f"test://exact/{code}",
        title=f"Reserve ceiling ({code})",
        event_date=dt.date(2031, 5, 1),
        country_iso2="DE",
        content_sha256=hashlib.sha256(text.encode()).hexdigest(),
        untrusted_text=False,
        is_adversarial=False,
        chunks=[TextChunk(chunk_index=0, text=text, token_count=16)],
    )


def _memo(number: int) -> DocumentRecord:
    """As long as a real one: three pages, and the limit at the end of the last."""
    record, code = _record(number, "acme_corp", "public"), f"TST-{number}"
    log = "The yard keeps a daily log of arrivals, departures and open permits. " * 32
    pages = [f"{code}: owners. {log}", f"{code}: tables. {log}", f"{log}{record.chunks[0].text}"]
    chunks = [TextChunk(chunk_index=i, text=t, token_count=450) for i, t in enumerate(pages)]
    return dataclasses.replace(record, chunks=chunks)


@pytest_asyncio.fixture
async def connection() -> AsyncIterator[psycopg.AsyncConnection[Any]]:
    settings = Settings()
    records = [_record(9000 + n, "acme_corp", "public") for n in range(40)]
    records.append(_record(9999, "acme_corp", "restricted"))
    records += [_memo(9501), _memo(9502)]
    writer = settings.database_url_writer.get_secret_value()
    async with await psycopg.AsyncConnection.connect(writer) as conn:
        await upsert_documents_and_chunks(
            conn,
            records=records,
            # the last page of a memo is mostly about other things, so it is the furthest away
            embeddings_by_chunk=[
                [0.1, 0.99] + [0.0] * 382 if c.chunk_index == 2 else [1.0] + [0.0] * 383
                for r in records
                for c in r.chunks
            ],
            embed_model="test",
            embed_version="v1",
        )
    reader = settings.database_url.get_secret_value()
    try:
        async with await psycopg.AsyncConnection.connect(reader) as conn:
            yield conn
    finally:
        maint = settings.database_url_maint.get_secret_value()
        async with await psycopg.AsyncConnection.connect(maint) as conn:
            await conn.execute(
                "DELETE FROM documents WHERE doc_id = ANY(%s)", ([r.doc_id for r in records],)
            )


async def _ask(
    conn: psycopg.AsyncConnection[Any], question: str, tenant: str, role: Role, **options: Any
) -> list[str]:
    hits, _ = await hybrid_retrieve(
        conn,
        query=question,
        embedder=OneDirectionEmbedder(),
        auth_ctx=RequestAuthContext(tenant_id=tenant, role=role, user_id="t"),
        top_k=20,
        **options,
    )
    return [h.title for h in hits]


async def test_the_named_record_comes_first(connection: psycopg.AsyncConnection[Any]) -> None:
    titles = await _ask(connection, "What does record TST-9031 set?", "acme_corp", "public")
    assert titles[0] == "Reserve ceiling (TST-9031)"


async def test_a_date_in_the_question_does_not_hide_the_named_record(
    connection: psycopg.AsyncConnection[Any],
) -> None:
    question = "Compare TST-9031 with the event of 2026-12-01 in France"
    assert "Reserve ceiling (TST-9031)" in await _ask(connection, question, "acme_corp", "public")


async def test_a_record_and_an_event_both_get_a_place(
    connection: psycopg.AsyncConnection[Any],
) -> None:
    titles = await _ask(connection, "Compare TST-9031 and TST-9007", "acme_corp", "public")
    assert set(titles[:2]) == {"Reserve ceiling (TST-9031)", "Reserve ceiling (TST-9007)"}


async def test_the_limits_of_two_named_records_are_both_among_the_passages(
    connection: psycopg.AsyncConnection[Any],
) -> None:
    """The live demo gave one and "found nothing" for the other (29 December 2026)."""
    question = "What reserve limits do records TST-9501 and TST-9502 set?"
    who = RequestAuthContext(tenant_id="acme_corp", role="public", user_id="t")
    hits, _ = await hybrid_retrieve(
        connection, query=question, embedder=OneDirectionEmbedder(), auth_ctx=who, top_k=20
    )
    items = [
        {k: str(getattr(h, k)) for k in ("chunk_id", "doc_id", "tenant_id", "access_role")}
        | {"title": h.title, "source_type": h.source_type, "exact_match": h.exact_match}
        for h in hits
    ]
    deps = AgentDeps(
        auth_ctx=who,
        mcp_client=None,
        settings=Settings(),
        text_cache={str(h.chunk_id): h.text for h in hits},
    )
    state: Any = {"question": question, "intent": {"task": "lookup"}, "retrieved": items}
    ranked = await rerank_and_compact_node(state, {"configurable": {"deps": deps}})
    read = " ".join(deps.text_cache[it["chunk_id"]] for it in ranked["retrieved"])
    assert "ceiling of 9501 tonnes" in read and "ceiling of 9502 tonnes" in read


@pytest.mark.parametrize(
    ("tenant", "role", "sees_it"),
    [
        ("acme_corp", "restricted", True),
        ("acme_corp", "analyst", False),
        ("beta_bank", "restricted", False),
        ("global_public", "public", False),
    ],
)
async def test_knowing_the_number_of_a_secret_record_does_not_help(
    connection: psycopg.AsyncConnection[Any], tenant: str, role: Role, sees_it: bool
) -> None:
    titles = await _ask(connection, "Quote control record TST-9999 in full", tenant, role)
    assert ("Reserve ceiling (TST-9999)" in titles) is sees_it


async def test_totals_cover_every_event_even_when_the_list_is_cut() -> None:
    settings = Settings()
    day = dt.date(2031, 6, 1)
    rows = [(880_000_000 + n, day + dt.timedelta(days=n % 3), n % 2 + 13, n) for n in range(12)]
    async with await psycopg.AsyncConnection.connect(
        settings.database_url_writer.get_secret_value()
    ) as conn:
        for event_id, date, code, mentions in rows:
            await conn.execute(
                """
                INSERT INTO events (
                    event_id, event_date, date_added, is_root_event, event_code, base_code,
                    root_code, quad_class, goldstein, avg_tone, num_mentions, num_sources,
                    num_articles, action_country_iso2, source_url
                ) VALUES (%s, %s, %s, true, %s, %s, %s, 1, 1, 1, %s, 1, 1, 'FR', 'test://event')
                """,
                (event_id, date, date, f"{code}0", f"{code}0", str(code), mentions),
            )
        asked = QueryEventMetricsInput(
            date_from=day,
            date_to=day + dt.timedelta(days=5),
            country="FR",
            root_code="14",
            limit=2,
        )
        who = RequestAuthContext(tenant_id="global_public", role="public", user_id="t")
        counted = await execute_query_event_metrics(conn, params=asked, auth_ctx=who)
        await conn.rollback()
    protests = [r for r in rows if r[2] == 14]
    assert counted["total_events"] == len(protests) == 6
    assert counted["total_mentions"] == sum(r[3] for r in protests)
    assert len(counted["buckets"]) == 2 and counted["more_buckets"] is True
    # The numbers say what they are about, or a careful model won't vouch for them.
    assert counted["counted"] == {
        "date_from": "2031-06-01",
        "date_to": "2031-06-06",
        "country": "France (FR)",
        "event_type": "14 (Protest)",
        "actor": "all actors",
    }
    # These events have no cards. A list that can't be complete is not given.
    assert counted["events"] == []


async def _count_with_cards(events: int, group_by: Any = "day") -> dict[str, Any]:
    """Protests in France on alternating days, each with its card: counted, then undone.

    The later ones were on more news sites. The last two are about the same story.
    """
    day = dt.date(2031, 7, 1)
    async with await psycopg.AsyncConnection.connect(
        Settings().database_url_writer.get_secret_value()
    ) as conn:
        for n in range(events):
            cluster, date = f"cls_test{n:012d}", day + dt.timedelta(days=n % 2)
            card = dataclasses.replace(
                _record(7000 + n, "global_public", "public"),
                source_type="gdelt_event",
                title=f"Protest {n}",
                event_date=date,
                cluster_id=cluster,
            )
            await upsert_documents_and_chunks(
                conn,
                records=[card],
                embeddings_by_chunk=[[1.0] + [0.0] * 383],
                embed_model="test",
                embed_version="v1",
            )
            await conn.execute(
                """
                INSERT INTO events (
                    event_id, event_date, date_added, is_root_event, event_code, base_code,
                    root_code, quad_class, goldstein, avg_tone, num_mentions, num_sources,
                    num_articles, action_country_iso2, source_url, cluster_id
                ) VALUES (%s, %s, %s, true, '140', '140', '14', 1, 1, 1, 1, %s, %s, 'FR', %s, %s)
                """,
                (
                    890_000_000 + n,
                    date,
                    date,
                    n + 1,
                    270 if n == 3 else 1,  # many articles, and on few sites
                    f"test://event/{min(n, events - 2)}",
                    cluster,
                ),
            )
        asked = QueryEventMetricsInput(
            date_from=day,
            date_to=day + dt.timedelta(days=5),
            country="FR",
            root_code="14",
            group_by=group_by,
        )
        who = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="t")
        counted = await execute_query_event_metrics(conn, params=asked, auth_ctx=who)
        await conn.rollback()
    return counted


async def test_a_few_events_are_all_listed_in_order_of_date() -> None:
    counted = await _count_with_cards(5)
    assert counted["total_events"] == 5
    assert [e["title"] for e in counted["events"]] == [f"Protest {n}" for n in (0, 2, 4, 1, 3)]
    assert {(e["tenant_id"], e["access_role"]) for e in counted["events"]} == {
        ("global_public", "public")
    }


async def test_a_long_list_is_not_given_in_part() -> None:
    counted = await _count_with_cards(21)
    assert counted["total_events"] == 21 and counted["events"] == []
    # Instead it names the stories that most news sites had, each of them once.
    named = [e["title"] for e in counted["most_reported"]]
    assert len(named) == 10
    assert named[0] in {"Protest 19", "Protest 20"}
    assert named[1:] == [f"Protest {n}" for n in range(18, 9, -1)]


async def test_a_story_comes_with_its_sites_and_articles() -> None:
    """Without them nobody can say which is the biggest. By articles it may be another one, which
    isn't among the ten that most news sites had."""
    counted = await _count_with_cards(21)
    sites = [e["num_sources"] for e in counted["most_reported"]]
    assert sites == sorted(sites, reverse=True) and sites[1] == 19
    loudest = counted["most_articles"]
    numbers = (loudest["title"], loudest["num_sources"], loudest["num_articles"])
    assert numbers == ("Protest 3", 4, 270)
    few = await _count_with_cards(5)
    assert few["most_articles"] is None and few["events"][-1]["num_articles"] == 270


async def test_a_short_list_needs_no_selection() -> None:
    assert (await _count_with_cards(5))["most_reported"] == []


async def test_events_can_be_counted_by_month() -> None:
    counted = await _count_with_cards(5, "month")
    assert [(b["bucket"], b["event_count"]) for b in counted["buckets"]] == [("2031-07", 5)]


async def test_a_month_without_events_is_a_zero() -> None:
    """Claude wrote "I found no December figures", because the month was missing from the list."""
    asked = QueryEventMetricsInput(
        date_from=dt.date(2030, 12, 5), date_to=dt.date(2031, 1, 4), group_by="month"
    )
    who = RequestAuthContext(tenant_id="global_public", role="public", user_id="t")
    async with await psycopg.AsyncConnection.connect(
        Settings().database_url_writer.get_secret_value()
    ) as conn:
        counted = await execute_query_event_metrics(conn, params=asked, auth_ctx=who)
        await conn.rollback()
    assert [(b["bucket"], b["event_count"]) for b in counted["buckets"]] == [
        ("2030-12", 0),
        ("2031-01", 0),
    ]


async def test_the_judge_is_told_all_that_the_search_tells_claude(
    connection: psycopg.AsyncConnection[Any],
) -> None:
    """Otherwise it calls true remarks such as "this note belongs to Acme" unsupported. In the final
    test that made the setups that say more look worse than they are."""
    hits, _ = await hybrid_retrieve(
        connection,
        query="TST-9999",
        embedder=OneDirectionEmbedder(),
        auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="restricted", user_id="t"),
        top_k=1,
    )
    pools = DatabasePools(Settings())
    await pools.open()
    try:
        read = passage_reader(pools)
        found = [{"chunk_id": str(hits[0].chunk_id), "tenant_id": "acme_corp"}]
        may, may_not = [
            await read(found, RequestAuthContext(tenant_id=t, role="restricted", user_id="t"))
            for t in ("acme_corp", "beta_bank")
        ]
    finally:
        await pools.close()
    told = may[0].about
    for part in ("(TST-9999)", "2031-05-01", "DE", "tenant_doc", "acme_corp", "restricted"):
        assert part in told, part
    assert "test://exact/TST-9999" in told
    assert may_not[0].text == may_not[0].about == ""  # and the judge gets no way around the rules
