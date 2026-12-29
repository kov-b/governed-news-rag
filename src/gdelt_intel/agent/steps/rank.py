"""Puts what was found in order and cuts it to what fits."""

from __future__ import annotations

import datetime as dt
import itertools
import uuid
from typing import Any

from langchain_core.runnables import RunnableConfig

from gdelt_intel.agent.compaction import maybe_compact_thread
from gdelt_intel.agent.state import AgentDeps, AgentState, extract_deps
from gdelt_intel.agent.steps.common import effective_ref_date, elapsed_ms, emit, sigmoid
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.own_document import OWN_DOCUMENT
from gdelt_intel.retrieval.dense import RetrievedChunk
from gdelt_intel.retrieval.exact import PAGES_OF_EACH, extract_identifiers

#: Stories that Claude picks from, besides five from the search.
_REPORTED_KEPT = 20


async def _hydrate_missing_texts(
    deps: AgentDeps,
    retrieved_meta: list[dict[str, Any]],
) -> tuple[int, int]:
    """Hydrate full chunk text from Postgres inside `tenant_tx`, falling back to snippets."""
    missing_uuids: list[uuid.UUID] = []
    for item in retrieved_meta:
        cid = str(item.get("chunk_id", ""))
        if not cid or cid in deps.text_cache:
            continue
        if str(item.get("source_type", "")) == "gdelt_metrics":
            continue
        try:
            missing_uuids.append(uuid.UUID(cid))
        except ValueError:
            continue

    hydrated_db = 0
    if missing_uuids and deps.pools is not None:
        async with deps.pools.reader.connection() as conn:
            async with tenant_tx(conn, deps.auth_ctx):
                async with conn.cursor() as cur:
                    await cur.execute(
                        """
                        SELECT
                            c.chunk_id::text,
                            c.text,
                            d.tenant_id,
                            d.access_role,
                            d.source_uri
                        FROM chunks c
                        JOIN documents d ON d.doc_id = c.doc_id
                        WHERE c.chunk_id = ANY(%s)
                          AND d.deleted_at IS NULL
                        """,
                        (missing_uuids,),
                    )
                    rows = await cur.fetchall()

        for cid, text, tenant_id, access_role, source_uri in rows:
            deps.text_cache[str(cid)] = str(text)
            hydrated_db += 1
            for item in retrieved_meta:
                if item.get("chunk_id") == str(cid):
                    item["tenant_id"] = str(tenant_id)
                    item["access_role"] = str(access_role)
                    item["source_uri"] = str(source_uri or "")

    snippet_fallbacks = 0
    for item in retrieved_meta:
        cid = str(item.get("chunk_id", ""))
        if cid and cid not in deps.text_cache and cid in deps.snippet_cache:
            deps.text_cache[cid] = deps.snippet_cache[cid]
            snippet_fallbacks += 1
    return hydrated_db, snippet_fallbacks


def _hop_keys_for_item(item: dict[str, Any]) -> list[str]:
    hops: list[str] = []
    for raw in item.get("hop_ids") or []:
        s = str(raw).strip()
        if s and s not in hops:
            hops.append(s)
    for k in ("hop_id", "sub_query"):
        v = str(item.get(k) or "").strip()
        if v and v not in hops:
            hops.append(v)
    return hops


def _select_multihop_pre_rerank(
    search_items: list[dict[str, Any]],
    *,
    cand_limit: int,
    min_per_hop: int = 6,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Allocate `>= min_per_hop` candidates per hop before cross-encoder reranking (audit A4)."""
    buckets: dict[str, list[dict[str, Any]]] = {}
    for item in search_items:
        for hop_key in _hop_keys_for_item(item):
            buckets.setdefault(hop_key, []).append(item)

    distinct_hops = list(buckets.keys())
    if len(distinct_hops) < 2:
        return search_items[:cand_limit], []

    per_hop_quota = max(min_per_hop, cand_limit // len(distinct_hops))
    total_cap = max(cand_limit, min_per_hop * len(distinct_hops))
    selected: list[dict[str, Any]] = []
    seen_cids: set[str] = set()

    for hop_key in distinct_hops:
        taken = 0
        for item in buckets[hop_key]:
            cid = str(item.get("chunk_id", ""))
            if cid and cid in seen_cids:
                if hop_key in _hop_keys_for_item(item):
                    taken += 1
                    if taken >= per_hop_quota:
                        break
                continue
            if cid:
                seen_cids.add(cid)
            selected.append(item)
            taken += 1
            if taken >= per_hop_quota:
                break

    for item in search_items:
        if len(selected) >= total_cap:
            break
        cid = str(item.get("chunk_id", ""))
        if cid and cid in seen_cids:
            continue
        if cid:
            seen_cids.add(cid)
        selected.append(item)

    return selected, distinct_hops


def _select_multihop_post_rerank(
    items: list[dict[str, Any]],
    *,
    distinct_hops: list[str],
    keep_top_k: int,
    min_per_hop: int = 2,
) -> list[dict[str, Any]]:
    """Retain `>= min_per_hop` top-ranked candidates from every hop in final context."""
    if len(distinct_hops) < 2 or len(items) <= keep_top_k:
        return items[:keep_top_k]

    target_k = max(keep_top_k, min_per_hop * len(distinct_hops))
    selected: list[dict[str, Any]] = []
    seen_cids: set[str] = set()

    for hop_key in distinct_hops:
        taken = 0
        for item in items:
            if hop_key not in _hop_keys_for_item(item):
                continue
            cid = str(item.get("chunk_id", ""))
            if cid and cid in seen_cids:
                taken += 1
                if taken >= min_per_hop:
                    break
                continue
            if cid:
                seen_cids.add(cid)
            selected.append(item)
            taken += 1
            if taken >= min_per_hop:
                break

    for item in items:
        if len(selected) >= target_k:
            break
        cid = str(item.get("chunk_id", ""))
        if cid and cid in seen_cids:
            continue
        if cid:
            seen_cids.add(cid)
        selected.append(item)

    return selected


def _pages_in_turns(
    ranked: list[dict[str, Any]], named: list[str], texts: dict[str, str]
) -> list[dict[str, Any]]:
    """All pages of the records that a question names, one of each record in turns, marked with
    their record. "What limits do ACM-2048 and ACM-2066 set?" kept five of six pages, and the one
    with the second limit was the sixth."""
    pages: dict[str, list[dict[str, Any]]] = {name: [] for name in named}
    for it in ranked:
        # a file is about the record in its title, and may mention another one
        for words in (str(it.get("title") or ""), texts.get(str(it.get("chunk_id", "")), "")):
            if of := next((name for name in named if name in words), None):
                if it.get("exact_match"):
                    pages[of].append(it | {"of_record": of})
                break
    turns = itertools.zip_longest(*pages.values())
    return [it for turn in turns for it in turn if it]


def _with_every_page_named(
    kept: list[dict[str, Any]], ranked: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """The pages of a record that the question names, all of them and first, then the rest that was
    kept. The ranking reads only the beginning of a page, the figure may stand at the end of the
    last one, and what comes late is cut off when the text gets too long for Claude."""
    ids = {str(it.get("chunk_id", "")) for it in kept}
    named = [it for it in ranked if it.get("exact_match")]
    room = 3 + sum(str(it.get("chunk_id", "")) in ids for it in named)
    return [*named[:room], *(it for it in kept if not it.get("exact_match"))]


async def rerank_and_compact_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Hydrate full Postgres text, preserve per-hop diversity, cross-encoder rerank, and compact."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="rerank_and_compact")

    recent_turns = list(state.get("recent_turns") or [])
    history_summary = dict(state.get("history_summary") or {})
    flags = dict(state.get("flags") or {})
    if recent_turns:
        new_summary, trimmed_turns, compacted = await maybe_compact_thread(
            recent_turns,
            max_tokens=deps.settings.harness_compact_thread_tokens,
            llm_client=deps.llm_client,
            reference_date=effective_ref_date(deps),
        )
        if compacted:
            history_summary = new_summary
            recent_turns = trimmed_turns
            flags["compacted"] = True

    retrieved = [dict(it) for it in (state.get("retrieved") or [])]
    hydrated_db, snippet_fb = await _hydrate_missing_texts(deps, retrieved)
    flags["hydrated_full_text_count"] = int(flags.get("hydrated_full_text_count", 0)) + hydrated_db
    flags["snippet_fallback_count"] = int(flags.get("snippet_fallback_count", 0)) + snippet_fb

    others = ("gdelt_metrics", OWN_DOCUMENT)
    search_items = [it for it in retrieved if it.get("source_type") not in others]
    own_items = [it for it in retrieved if it.get("source_type") == OWN_DOCUMENT]
    metric_items = [it for it in retrieved if it.get("source_type") == "gdelt_metrics"]
    is_timeline = str((state.get("intent") or {}).get("task", "")) == "timeline"
    if any(it.get("listed") for it in search_items):
        # A complete list is neither ranked nor shortened: every entry belongs to the answer.
        budgets = dict(state.get("budgets") or {})
        budgets["latency_ms"] = elapsed_ms(deps)
        await emit(deps, "STEP_FINISHED", stepName="rerank_and_compact")
        return {
            "retrieved": [it for it in search_items if it.get("listed")] + metric_items,
            "history_summary": history_summary,
            "recent_turns": recent_turns,
            "flags": flags,
            "budgets": budgets,
        }
    search_items = _of_the_period(search_items, state)
    newest_first = bool((state.get("intent") or {}).get("newest_first"))
    reported = _some_of_each_count(
        [it for it in search_items if it.get("reported")], newest_first=newest_first
    )
    if is_timeline:
        search_items = [it for it in search_items if not it.get("reported")]
    named = extract_identifiers(str(state.get("question", "")))
    several = len(named) > 1
    cand_limit = 12
    keep_top_k = 5
    distinct_hops: list[str] = []
    if is_timeline:
        candidates = search_items[:cand_limit]
    else:
        candidates, distinct_hops = _select_multihop_pre_rerank(search_items, cand_limit=cand_limit)
        if len(distinct_hops) >= 2:
            keep_top_k = max(keep_top_k, 2 * len(distinct_hops))
    # The visitor's own document is ranked with the rest and takes nobody's place: it is at most six
    # pieces more, and an exact record still goes first.
    candidates = [*candidates, *own_items]

    everything: list[dict[str, Any]] = []
    if deps.reranker is not None and candidates:
        chunk_models: list[RetrievedChunk] = []
        meta_by_cid: dict[str, dict[str, Any]] = {}
        for it in candidates:
            cid = str(it.get("chunk_id", ""))
            text = deps.text_cache.get(cid, "")[:1024]
            if not cid or not text:
                continue
            try:
                c_uuid = uuid.UUID(cid)
                d_uuid = uuid.UUID(str(it.get("doc_id", cid)))
            except ValueError:
                continue
            meta_by_cid[cid] = it
            ed: dt.date | None = None
            if isinstance(it.get("event_date"), str) and it["event_date"]:
                try:
                    ed = dt.date.fromisoformat(it["event_date"])
                except ValueError:
                    ed = None
            chunk_models.append(
                RetrievedChunk(
                    chunk_id=c_uuid,
                    doc_id=d_uuid,
                    tenant_id=str(it.get("tenant_id", deps.auth_ctx.tenant_id)),
                    access_role=str(it.get("access_role", "public")),
                    source_type=str(it.get("source_type", "gdelt_event")),
                    source_uri=str(it.get("source_uri", "")),
                    title=str(it.get("title", "")),
                    text=text,
                    event_date=ed,
                    country_iso2=it.get("country"),
                    cosine_similarity=float(it.get("score", 0.0)),
                    exact_match=bool(it.get("exact_match")),
                )
            )
        if chunk_models:
            in_full = len(distinct_hops) >= 2 or several
            rerank_k = len(chunk_models) if in_full else min(keep_top_k, len(chunk_models))
            question = str(state.get("question", ""))
            by_part: dict[str, list[RetrievedChunk]] = {}
            for chunk in chunk_models:
                # Two parts in one sentence look like neither. A named record finds itself.
                part = str(meta_by_cid[str(chunk.chunk_id)].get("sub_query") or "")
                own_words = len(distinct_hops) >= 2 and not named
                by_part.setdefault(part if own_words and part else question, []).append(chunk)
            reranked: list[RetrievedChunk] = []
            for words, chunks in by_part.items():
                ranked, _ = await deps.reranker.rerank(
                    query=words, chunks=chunks, top_k=min(rerank_k, len(chunks))
                )
                reranked += ranked
            if len(by_part) > 1:
                reranked.sort(key=lambda c: -float(c.rerank_score or 0.0))
            reranked_meta: list[dict[str, Any]] = []
            for ch in reranked:
                meta = dict(meta_by_cid[str(ch.chunk_id)])
                raw_score = float(ch.rerank_score or 0.0)
                meta["rerank_score"] = raw_score
                meta["rerank_prob"] = sigmoid(raw_score)
                reranked_meta.append(meta)
            everything = reranked_meta
            if len(distinct_hops) >= 2:
                search_items = _with_every_page_named(
                    _select_multihop_post_rerank(
                        reranked_meta, distinct_hops=distinct_hops, keep_top_k=keep_top_k
                    ),
                    reranked_meta,
                )
            else:
                search_items = reranked_meta
    else:
        search_items = [*search_items, *own_items]
        search_items.sort(
            key=lambda it: (
                not it.get("exact_match"),
                -float(it.get("rerank_prob", it.get("score", 0.0))),
            )
        )
        everything = search_items
        if len(distinct_hops) >= 2:
            search_items = _select_multihop_post_rerank(
                search_items, distinct_hops=distinct_hops, keep_top_k=keep_top_k
            )
        else:
            search_items = search_items[:keep_top_k]
    if several and (pages := _pages_in_turns(everything, named, deps.text_cache)):
        in_turns = {str(it["chunk_id"]) for it in pages}
        rest = [it for it in search_items if str(it.get("chunk_id")) not in in_turns]
        # beside them as many others as beside one record. Two searches have chosen theirs already.
        search_items = [*pages, *rest[: keep_top_k - (0 if distinct_hops else PAGES_OF_EACH)]]
    if is_timeline:
        found = [*reported, *search_items[:keep_top_k]]
        search_items = sorted(
            found, key=lambda it: str(it.get("event_date") or ""), reverse=newest_first
        )

    budgets = dict(state.get("budgets") or {})
    budgets["latency_ms"] = elapsed_ms(deps)
    await emit(deps, "STEP_FINISHED", stepName="rerank_and_compact")
    return {
        "retrieved": search_items + metric_items,
        "history_summary": history_summary,
        "recent_turns": recent_turns,
        "flags": flags,
        "budgets": budgets,
    }


def _of_the_period(items: list[dict[str, Any]], state: AgentState) -> list[dict[str, Any]]:
    """News of the days that were asked about. Search looks outside of them when it finds next to
    nothing inside, and "last week" got a story of last month, without a word about it. So other
    days count only when there is nothing else, and then they say so."""
    intent = state.get("intent") or {}
    first, last = intent.get("date_from"), intent.get("date_to")
    if not (first and last) or extract_identifiers(str(state.get("question", ""))):
        return items

    def elsewhere(it: dict[str, Any]) -> bool:
        day = str(it.get("event_date") or "")
        # a company's file may be of any day, and a part of a question has days of its own
        news = it.get("source_type") == "gdelt_event" and not it.get("hop_id")
        return bool(news and day and not str(first) <= day <= str(last))

    if any(it.get("source_type") == "gdelt_event" and not elsewhere(it) for it in items):
        return [it for it in items if not elsewhere(it)]
    return [it | {"outside_the_period": True} if elsewhere(it) else it for it in items]


def _some_of_each_count(
    reported: list[dict[str, Any]], *, newest_first: bool
) -> list[dict[str, Any]]:
    """The stories that the count named, taken in turns from each country. Ten from China left no
    room for one from Japan. And a short list comes in order of date, so the first eight were the
    oldest: the latest news from Ukraine ended before a car bomb in Kyiv."""
    counts: dict[str, list[dict[str, Any]]] = {}
    for item in reported:
        counts.setdefault(str(item.get("counted_in")), []).append(item)
    if newest_first:
        for stories in counts.values():
            stories.sort(key=lambda it: str(it.get("event_date") or ""), reverse=True)
    turns = itertools.zip_longest(*counts.values())
    return [item for turn in turns for item in turn if item][:_REPORTED_KEPT]
