"""Last step: a refusal that explains itself, how fresh the data is, and the totals."""

from __future__ import annotations

import datetime as dt
import re
import uuid
from typing import Any

from langchain_core.runnables import RunnableConfig

from gdelt_intel.agent import care, replies
from gdelt_intel.agent.checkpoint import highest_evidence_role
from gdelt_intel.agent.guardrails import (
    DECLINE,
    AbstainReason,
    classify_abstain_reason,
    is_chunk_authorized,
)
from gdelt_intel.agent.language import language_of, only_the_first
from gdelt_intel.agent.state import AgentDeps, AgentState, extract_deps
from gdelt_intel.agent.steps.answer import CLAUDE_REFUSED
from gdelt_intel.agent.steps.cache import build_deterministic_cache_intent
from gdelt_intel.agent.steps.common import (
    effective_ref_date,
    elapsed_ms,
    emit,
    logger,
    update_budget_tokens,
)
from gdelt_intel.agent.steps.watch import what_the_look_found
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.ingestion.reference import load_reference_tables
from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.observability.metrics import record_abstention
from gdelt_intel.retrieval.exact import MAX_IDENTIFIERS, left_out


def _parse_utc_timestamp(raw: Any) -> dt.datetime | None:
    if isinstance(raw, dt.datetime):
        return raw.astimezone(dt.UTC) if raw.tzinfo else raw.replace(tzinfo=dt.UTC)
    if not isinstance(raw, str) or not raw.strip():
        return None
    cleaned = raw.strip()
    try:
        parsed = dt.datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        return parsed.astimezone(dt.UTC) if parsed.tzinfo else parsed.replace(tzinfo=dt.UTC)
    except ValueError:
        try:
            d = dt.date.fromisoformat(cleaned[:10])
            return dt.datetime.combine(d, dt.time(23, 59, 59), tzinfo=dt.UTC)
        except ValueError:
            return None


async def _resolve_newest_event_ts(
    deps: AgentDeps,
    retrieved: list[dict[str, Any]],
    answer: dict[str, Any],
) -> dt.datetime | None:
    candidates: list[dt.datetime] = []
    cited_chunk_ids = {
        str(c.get("chunk_id", "")) for c in (answer.get("citations") or []) if c.get("chunk_id")
    }
    target_items = [
        it
        for it in retrieved
        if not cited_chunk_ids or str(it.get("chunk_id", "")) in cited_chunk_ids
    ] or retrieved

    for it in target_items:
        ts = _parse_utc_timestamp(it.get("date_added"))
        if ts is not None:
            candidates.append(ts)

    if candidates:
        return max(candidates)

    if deps.pools is not None:
        doc_uuids: list[uuid.UUID] = []
        for it in target_items:
            if str(it.get("source_type", "")) != "gdelt_event":
                continue
            try:
                doc_uuids.append(uuid.UUID(str(it.get("doc_id", ""))))
            except ValueError:
                continue
        if doc_uuids:
            try:
                async with deps.pools.reader.connection() as conn:
                    async with tenant_tx(conn, deps.auth_ctx):
                        async with conn.cursor() as cur:
                            await cur.execute("SET LOCAL statement_timeout = 1000")
                            await cur.execute(
                                """
                                SELECT COALESCE(MAX(e.date_added), MAX(d.ingested_at))
                                FROM documents d
                                LEFT JOIN events e ON e.source_url = d.source_uri
                                WHERE d.doc_id = ANY(%s)
                                """,
                                (doc_uuids,),
                            )
                            row = await cur.fetchone()
                if row and row[0] is not None:
                    parsed = _parse_utc_timestamp(row[0])
                    if parsed is not None:
                        return parsed
            except Exception as exc:
                logger.debug("freshness_lookup_skipped", error=str(exc))

    for it in target_items:
        ts = _parse_utc_timestamp(it.get("event_date"))
        if ts is not None:
            candidates.append(ts)
        for m_date in it.get("metric_dates") or []:
            m_ts = _parse_utc_timestamp(m_date)
            if m_ts is not None:
                candidates.append(m_ts)
    return max(candidates) if candidates else None


def _why_not(
    state: AgentState, tenant_id: str, reason: str, span: tuple[dt.date, dt.date] | None
) -> str:
    """Why there is no answer, in words. Claude's own reason if it gave one. Otherwise where the
    search looked, because "nothing found" helps only somebody who knows what was searched for."""
    kind = classify_abstain_reason(reason)
    if kind is AbstainReason.LLM_DECLINED:
        if reason == CLAUDE_REFUSED:
            return "Claude didn't want to answer this one. Other words may help."
        if replies.speaks_of_access(reason):
            return replies.NEVER_HAD_THEM
        own_files = (state.get("intent") or {}).get("source_types") == ["tenant_doc"]
        asked = str(state.get("question", ""))
        return " ".join(filter(None, [reason, replies.nobody_is_named(asked) if own_files else ""]))
    if kind is AbstainReason.CITATION_DROP:
        return "An answer was written, but none of it had a source that could be checked."
    if kind not in {AbstainReason.NO_EVIDENCE, AbstainReason.BELOW_THRESHOLD}:
        return ""
    intent = state.get("intent") or {}
    names = load_reference_tables().iso2_to_name
    places = [names[c] for c in intent.get("countries") or [] if c in names]
    where = " and ".join(filter(None, [", ".join(places[:-1]), *places[-1:]]))
    days = [str(intent[k]) for k in ("date_from", "date_to") if intent.get(k)]
    files = f"the {tenant_id.replace('_', ' ').title()} files open to you"
    # Somebody who was "given access" elsewhere learns here that it changes nothing.
    unseen = " Files that aren't open to you I can't see either, so I can't say if there are any."
    if nobody := replies.nobody_is_named(str(state.get("question", ""))):
        unseen = f" {nobody}"
    if tenant_id == "global_public":
        searched, unseen = "the news", ""
    elif intent.get("source_types") == ["tenant_doc"]:
        searched = files
    else:
        searched = f"the news and {files}"
    if too_early := replies.before_the_news(intent.get("date_to"), span):
        return too_early
    period = " to ".join(dict.fromkeys(days))
    details = ", ".join(filter(None, [where, period]))
    looked = f"I searched {searched}{f' ({details})' if details else ''}"
    if kind is AbstainReason.NO_EVIDENCE:
        return f"{looked} and found nothing.{unseen}"
    return f"{looked}, but nothing there comes close to the question.{unseen}"


async def _refusal(
    state: AgentState, deps: AgentDeps, reason: str, already_said: str
) -> tuple[str, LLMUsage | None]:
    """Why there is no answer, what there is instead, and all of it in the language of the
    question. A refusal was a dead end, and a Spanish grandmother got hers in English."""
    if already_said and (state.get("flags") or {}).get("lane") == "free":
        return already_said, None  # Claude's own words, in their language, and about their question
    kind = classify_abstain_reason(reason)
    typed = str((state.get("flags") or {}).get("asked_in_their_language") or "")
    question = str(state.get("question", ""))
    if not typed and language_of(question) != "en":
        typed = question  # turned down before Claude was asked for a translation
    if kind is AbstainReason.OUT_OF_SCOPE and already_said:
        # no such day, or not for this app. A kind word is in their language already.
        fixed = reason == replies.NOTHING_ASKED or not typed
        return (already_said, None) if fixed else await _in_theirs(deps, already_said, typed)
    if kind in {AbstainReason.TOOL_ERROR, AbstainReason.BUDGET}:
        return replies.our_fault(typed or question), None
    span = await replies.news_from_to(deps)
    said = already_said or f"{DECLINE} {_why_not(state, deps.auth_ctx.tenant_id, reason, span)}"
    intent = state.get("intent") or {}
    names = load_reference_tables().iso2_to_name
    # where nothing was found, the same place is no advice
    named = [] if kind is AbstainReason.NO_EVIDENCE else intent.get("countries") or []
    places = [names[c] for c in named if c in names]
    own_files = intent.get("source_types") == ["tenant_doc"]
    closest = [
        str(it.get("title") or "")
        for it in state.get("retrieved") or []
        if it.get("source_type") == "tenant_doc" and is_chunk_authorized(it, deps.auth_ctx)
    ]
    seen = re.sub(r"[<>\"\[\]\s]+", " ", closest[0]).strip()[:120] if closest else ""
    if (
        closest
        and replies.wants_more_than_a_search(question)
        and replies.NEVER_HAD_THEM not in said  # it isn't about comparing them
    ):
        # "nothing there comes close to the question", of 75 files with a limit
        poor = kind in {AbstainReason.NO_EVIDENCE, AbstainReason.BELOW_THRESHOLD}
        said = f"{DECLINE if poor else said.strip()} {replies.CANT_COMPARE}"
    if too_many := left_out(question):
        said = f"{said.strip()} {only_the_first(MAX_IDENTIFIERS, too_many, '')}"
    if replies.before_the_news(intent.get("date_to"), span):
        span = None  # the reply has said already when the news begins
    hint = replies.what_to_ask(
        deps, span, place=" ".join(places[:1]), own_files=own_files, seen=seen
    )
    said = f"{said.strip()} {hint}"
    return await _in_theirs(deps, said, typed) if typed else (said, None)


async def _in_theirs(deps: AgentDeps, said: str, typed: str) -> tuple[str, LLMUsage | None]:
    return await replies.in_their_language(deps, said, typed)


async def finalize_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Stamp `data_as_of`, freshness SLO stale warning, and final latency/budget summary."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="finalize")
    budgets = dict(state.get("budgets") or {})
    budgets["latency_ms"] = elapsed_ms(deps)

    answer = dict(state.get("answer") or {})
    abstained = bool(state.get("abstained", False))
    reason = str(state.get("abstain_reason") or "")
    if reason == "no_results_retry":
        abstained = True
        reason = "no_relevant_evidence"
    elif reason == "below_threshold_retry":
        abstained = True
        reason = "evidence_below_threshold"

    # only what Claude says for itself: news with a source may well tell people to call such a line
    of_its_own = "" if answer.get("citations") else str(answer.get("rendered_text", ""))
    danger, looked = await what_the_look_found(deps)
    if looked is not None:
        budgets = update_budget_tokens(budgets, looked)
    if danger == "yes" or care.sounds_worried(f"{of_its_own} {reason}"):
        abstained, reason = True, care.REASON
        answer = {"rendered_text": care.SOMEONE_TO_CALL}
    if abstained:
        has_prior_evidence = bool(
            answer.get("citations") or answer.get("sentences") or answer.get("timeline_entries")
        )
        rendered_refusal = (
            "" if has_prior_evidence else str(answer.get("rendered_text", "")).strip()
        )
        if reason != care.REASON:
            rendered_refusal, translated = await _refusal(state, deps, reason, rendered_refusal)
            if translated is not None:
                budgets = update_budget_tokens(budgets, translated)
        answer = {
            "sentences": [],
            "timeline_entries": [],
            "citations": [],
            "rendered_text": rendered_refusal.strip(),
        }
    if danger == "perhaps" and reason != care.REASON:
        # A kind word too many costs nothing, as long as they get their answer as well. Where there
        # is none, it comes first: "doesnt matter. nothing will by monday" asks for no news.
        said = str(answer.get("rendered_text", ""))
        answer["rendered_text"] = (
            said.replace(DECLINE, f"{DECLINE} {care.BESIDE_THE_ANSWER}\n\n", 1)
            if abstained and said.startswith(DECLINE)
            else f"{care.BESIDE_THE_ANSWER}\n\n{said}"
            if abstained
            and (
                (state.get("flags") or {}).get("asked_in_their_language")
                or (state.get("flags") or {}).get("lane") == "free"
            )
            else f"{said}\n\n{care.BESIDE_THE_ANSWER}"
        )

    recent_turns = [dict(t) for t in (state.get("recent_turns") or [])]
    retrieved = list(state.get("retrieved") or [])
    cited_chunk_ids = [
        str(c.get("chunk_id", "")) for c in (answer.get("citations") or []) if c.get("chunk_id")
    ]
    retrieved_roles_by_id = {
        str(it.get("chunk_id", "")): str(it.get("access_role") or "public")
        for it in retrieved
        if it.get("chunk_id")
    }
    if abstained:
        turn_ev_role = "public"
    elif cited_chunk_ids:
        turn_ev_role = highest_evidence_role(
            retrieved_roles_by_id.get(cid, "public") for cid in cited_chunk_ids
        )
    elif retrieved:
        turn_ev_role = highest_evidence_role(
            str(it.get("access_role") or "public") for it in retrieved
        )
    else:
        turn_ev_role = "public"

    if recent_turns and recent_turns[-1].get("role") == "user":
        recent_turns[-1]["role_at_time"] = str(
            recent_turns[-1].get("role_at_time") or deps.auth_ctx.role
        )
        recent_turns[-1]["max_evidence_role"] = turn_ev_role
        recent_turns[-1]["cited_chunk_ids"] = list(cited_chunk_ids)

    rendered_final = str(answer.get("rendered_text", "")).strip()
    if rendered_final:
        recent_turns.append(
            {
                "role": "assistant",
                "content": rendered_final[:1000],
                "role_at_time": deps.auth_ctx.role,
                "max_evidence_role": turn_ev_role,
                "cited_chunk_ids": list(cited_chunk_ids),
            }
        )

    flags = dict(state.get("flags") or {})
    abstain_reason_type = classify_abstain_reason(reason).value if abstained else ""
    flags["abstain_reason_type"] = abstain_reason_type
    search_items_fin = [it for it in retrieved if it.get("source_type") != "gdelt_metrics"]
    rerank_probs = [float(it.get("rerank_prob", 0.0)) for it in search_items_fin]
    rerank_logits = [
        float(it["rerank_score"]) for it in search_items_fin if it.get("rerank_score") is not None
    ]
    flags["confidence_features"] = {
        "top_rerank_prob": round(max(rerank_probs), 6) if rerank_probs else 0.0,
        "mean_rerank_prob": (
            round(sum(rerank_probs) / len(rerank_probs), 6) if rerank_probs else 0.0
        ),
        "top_rerank_logit": round(max(rerank_logits), 6) if rerank_logits else -50.0,
        "citation_support_ratio": float(flags.get("citation_support_ratio", 1.0)),
        "retrieved_count": float(len(retrieved)),
        "has_metrics": 1.0 if state.get("metrics_results") else 0.0,
    }
    if abstained:
        record_abstention(abstain_reason_type or reason)

    existing_as_of = str(state.get("data_as_of") or "").strip()
    now_utc = deps.clock.now()
    data_as_of = (
        existing_as_of
        if (flags.get("cache_hit") and existing_as_of)
        else now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    )

    stale_warning = False
    stale_reason: str | None = None
    newest_event_ts = (
        await _resolve_newest_event_ts(deps, retrieved, answer) if not abstained else None
    )
    if not abstained and newest_event_ts is not None:
        ref_now = (
            dt.datetime.combine(deps.reference_date, dt.time(23, 59, 59), tzinfo=dt.UTC)
            if deps.reference_date is not None
            else now_utc
        )
        age_minutes = max(0.0, (ref_now - newest_event_ts).total_seconds() / 60.0)
        if age_minutes > float(deps.settings.freshness_slo_minutes):
            stale_warning = True
            stale_reason = (
                f"Newest source event ({newest_event_ts.strftime('%Y-%m-%dT%H:%M:%SZ')}) "
                f"is {round(age_minutes)}m old, exceeding the "
                f"{deps.settings.freshness_slo_minutes}m freshness SLO."
            )
    answer["stale_warning"] = stale_warning
    answer["stale_reason"] = stale_reason
    answer["newest_event_at"] = (
        newest_event_ts.strftime("%Y-%m-%dT%H:%M:%SZ") if newest_event_ts is not None else None
    )
    flags["stale_warning"] = stale_warning

    if (
        deps.own_document is None
        and deps.semantic_cache is not None
        and deps.pools is not None
        and not abstained
        and not flags.get("cache_hit")
        and not flags.get("canary_redacted")
        # searched for in English and answered in another language: right for nobody else
        and not flags.get("asked_in_their_language")
        and flags.get("lane") != "free"  # it may rest on what was said before
        and danger == "no"
    ):
        store_intent = dict(
            deps.cache_key_intent
            or build_deterministic_cache_intent(
                str(state.get("question", "")),
                history_summary=state.get("history_summary") or {},
                recent_turns=list(state.get("recent_turns") or []),
                reference_date=effective_ref_date(deps),
            )
        )
        stored_partition = await deps.semantic_cache.store(
            question=str(state.get("question", "")),
            intent=store_intent,
            auth_ctx=deps.auth_ctx,
            pools=deps.pools,
            answer=answer,
            retrieved=retrieved,
            data_as_of=data_as_of,
        )
        if stored_partition:
            flags["cache_stored"] = True

    await emit(deps, "STEP_FINISHED", stepName="finalize")
    budgets["steps_ms"] = dict(deps.step_ms)  # only times, for whoever asks what was slow
    return {
        "answer": answer,
        "abstained": abstained,
        "abstain_reason": reason,
        "budgets": budgets,
        "flags": flags,
        "recent_turns": recent_turns,
        "data_as_of": data_as_of,
    }
