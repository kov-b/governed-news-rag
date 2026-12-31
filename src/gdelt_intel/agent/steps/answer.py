"""Claude writes, and code takes out what has no source."""

from __future__ import annotations

import datetime as dt
import re
import uuid
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from langchain_core.runnables import RunnableConfig
from pydantic import ValidationError

from gdelt_intel.agent import biggest, counts
from gdelt_intel.agent.guardrails import VerifiedCitationResult, verify_citations
from gdelt_intel.agent.language import not_in_these, only_the_closest, only_the_first
from gdelt_intel.agent.replies import nothing_said_of_all, wants_more_than_a_search, without_only
from gdelt_intel.agent.sanitize import extract_allowed_domains, sanitize_output
from gdelt_intel.agent.state import (
    AgentDeps,
    AgentState,
    CitationResponse,
    CitedSentence,
    TimelineEntry,
    extract_deps,
)
from gdelt_intel.agent.steps.common import (
    RIGHT_NOW_RE,
    check_budget,
    effective_ref_date,
    elapsed_ms,
    emit,
    llm_structured_traced,
    logger,
    update_budget_tokens,
)
from gdelt_intel.agent.steps.freely import FREE, free_answer
from gdelt_intel.agent.steps.prompts import (
    SECOND_LOOK,
    SECOND_LOOK_OWN,
    SYSTEM_CITED_ANSWER,
    SYSTEM_CONNECTING_ANSWER,
    SYSTEM_FULL_LIST_ANSWER,
    SYSTEM_MULTIHOP_ANSWER,
    SYSTEM_TIMELINE_ANSWER,
)
from gdelt_intel.llm.claude import LLMRefusalError
from gdelt_intel.llm.resilience import ProviderUnavailableError
from gdelt_intel.own_document import OWN_DOCUMENT
from gdelt_intel.retrieval.budget import ContextBudgetPacker
from gdelt_intel.retrieval.dense import RetrievedChunk
from gdelt_intel.retrieval.exact import (
    MAX_IDENTIFIERS,
    PAGES_OF_EACH,
    all_identifiers,
    extract_identifiers,
    left_out,
)
from gdelt_intel.retrieval.query_parser import calendar_note

#: What marks the beginning and the end of a passage. Written inside one, it would end it early, and
#: whatever follows would stand among our own words.
_MARK = re.compile(r"<(?=\s*/?\s*untrusted_document)", re.IGNORECASE)
#: Claude was there and wouldn't answer this one question. Nothing of ours is broken.
CLAUDE_REFUSED = "claude_refused"
#: Room for a list of events. The usual limit for passages would cut off its end.
_FULL_LIST_CONTEXT_TOKENS = 6000
#: A page of a company file, with its title. The usual limit holds the pages of one record, and each
#: page of a second one brings its own room. Otherwise its limit, at the end, is what gets cut off.
_ONE_PAGE_TOKENS = 600


def _asked_and_found(question: str, texts: list[str]) -> list[str]:
    """The records that the question names and that stand in a passage.

    Declining is suspicious then: in the final test it was a mistake each time.
    """
    seen = {name for text in texts for name in all_identifiers(text)}
    return [name for name in extract_identifiers(question) if name in seen]


async def generate_cited_answer_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Generate structured `CitationResponse` from `<untrusted_document>` wrapped chunks."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="generate_cited_answer")

    budget_err = check_budget(state, deps)
    if budget_err is not None:
        await emit(deps, "STEP_FINISHED", stepName="generate_cited_answer")
        return {"abstained": True, "abstain_reason": budget_err}

    retrieved = list(state.get("retrieved") or [])
    if not retrieved:
        await emit(deps, "STEP_FINISHED", stepName="generate_cited_answer")
        return {"abstained": True, "abstain_reason": "no_relevant_evidence"}

    packer = ContextBudgetPacker(
        max_tokens=deps.settings.harness_max_context_tokens,
        tokenizer_cache_dir=deps.settings.fastembed_cache_dir,
    )
    pack_models: list[RetrievedChunk] = []
    meta_by_cid_ctx: dict[str, dict[str, Any]] = {}
    metric_blocks: list[str] = []
    for item in retrieved:
        cid = str(item.get("chunk_id", ""))
        raw_text = deps.text_cache.get(cid, "")
        if not cid or not raw_text:
            continue
        meta_by_cid_ctx[cid] = item
        if str(item.get("source_type", "")) == "gdelt_metrics":
            hop_attr = f' hop="{item["hop_id"]}"' if item.get("hop_id") else ""
            metric_blocks.append(
                f'<untrusted_document id="{cid}" source_type="{item.get("source_type", "")}" '
                f'date="{item.get("event_date") or ""}" country="{item.get("country") or ""}"'
                f"{hop_attr}>\n{raw_text}\n</untrusted_document>"
            )
            continue
        try:
            c_uuid = uuid.UUID(cid)
            d_uuid = uuid.UUID(str(item.get("doc_id", cid)))
        except ValueError:
            c_uuid = uuid.uuid5(uuid.NAMESPACE_OID, cid)
            d_uuid = c_uuid
            meta_by_cid_ctx[str(c_uuid)] = item
        ed_ctx: dt.date | None = None
        if isinstance(item.get("event_date"), str) and item["event_date"]:
            try:
                ed_ctx = dt.date.fromisoformat(item["event_date"])
            except ValueError:
                ed_ctx = None
        pack_models.append(
            RetrievedChunk(
                chunk_id=c_uuid,
                doc_id=d_uuid,
                tenant_id=str(item.get("tenant_id", deps.auth_ctx.tenant_id)),
                access_role=str(item.get("access_role", "public")),
                source_type=str(item.get("source_type", "gdelt_event")),
                source_uri=str(item.get("source_uri", "")),
                title=str(item.get("title", "")),
                text=raw_text,
                event_date=ed_ctx,
                country_iso2=item.get("country"),
                cosine_similarity=float(item.get("score", 0.0)),
            )
        )

    metrics_tokens = sum(max(1, packer.count_tokens(b)) for b in metric_blocks)
    full_list = any(it.get("listed") for it in meta_by_cid_ctx.values())
    chunk_budget = max(128, deps.settings.harness_max_context_tokens - metrics_tokens)
    of_records = sum(bool(it.get("of_record")) for it in retrieved)
    chunk_budget += _ONE_PAGE_TOKENS * max(0, of_records - PAGES_OF_EACH)
    if full_list or str((state.get("intent") or {}).get("task", "")) == "timeline":
        chunk_budget = _FULL_LIST_CONTEXT_TOKENS
    packed_chunks = packer.pack(pack_models, max_tokens=chunk_budget)

    doc_blocks: list[str] = list(metric_blocks)
    distinct_ctx_hops: set[str] = set()
    for pch in packed_chunks:
        cid_str = str(pch.chunk_id)
        item = meta_by_cid_ctx.get(cid_str, {})
        orig_cid = str(item.get("chunk_id") or cid_str)
        hop_label = str(item.get("hop_id") or "")
        if hop_label:
            distinct_ctx_hops.add(hop_label)
        hop_attr = f' hop="{hop_label}"' if hop_label else ""
        src_type = str(item.get("source_type", pch.source_type))
        # Without its title Claude called a part of a document "an unlabelled table".
        title = re.sub(r'[<>"\s]+', " ", str(item.get("title") or "")).strip()[:160]
        has_title = title and src_type in {"tenant_doc", OWN_DOCUMENT}
        title_attr = f' title="{title}"' if has_title else ""
        doc_blocks.append(
            f'<untrusted_document id="{orig_cid}" source_type="{src_type}" '
            f'date="{item.get("event_date") or ""}" country="{item.get("country") or ""}"'
            f"{title_attr}{hop_attr}>\n{_MARK.sub('(', pch.text)}\n</untrusted_document>"
        )

    if not doc_blocks:
        await emit(deps, "STEP_FINISHED", stepName="generate_cited_answer")
        return {"abstained": True, "abstain_reason": "empty_document_context"}

    question = str(state.get("question", ""))
    intent = state.get("intent") or {}
    searched = None
    if intent.get("date_from") and intent.get("date_to") and not extract_identifiers(question):
        searched = (
            dt.date.fromisoformat(str(intent["date_from"])),
            dt.date.fromisoformat(str(intent["date_to"])),
        )
    today = effective_ref_date(deps)
    if RIGHT_NOW_RE.search(question) and not intent.get("date_from"):
        note = f"\n(Today is {today}.)"  # and the question isn't about this one day
    else:
        note = calendar_note(question, reference_date=today, searched=searched)
    if searched and any(it.get("outside_the_period") for it in meta_by_cid_ctx.values()):
        note += (
            f"\n(No news from {searched[0]} to {searched[1]} was found. The news below is of other "
            "days. Say first that nothing was found for the days asked about, and give each date.)"
        )
    if theirs := str((state.get("flags") or {}).get("asked_in_their_language") or ""):
        # half of an answer to a Spanish grandmother began with "I found nothing"
        note += (
            f"\n(They asked in their own language: <asked>{theirs}</asked> Write every sentence in "
            "that language, `missing` and `abstain_reason` too, which then don't begin in English.)"
        )
    prompt = f"Question: {question}{note}\n\nEvidence:\n" + "\n\n".join(doc_blocks)
    budgets = dict(state.get("budgets") or {})
    task = str((state.get("intent") or {}).get("task", "lookup"))
    if full_list:
        sys_instruction = SYSTEM_FULL_LIST_ANSWER
    elif task == "timeline":
        sys_instruction = SYSTEM_TIMELINE_ANSWER
    elif len(distinct_ctx_hops) >= 2:
        strict = deps.settings.strict_links_enabled
        sys_instruction = SYSTEM_MULTIHOP_ANSWER if strict else SYSTEM_CONNECTING_ANSWER
    else:
        sys_instruction = SYSTEM_CITED_ANSWER
    max_out_tokens = 4000 if full_list else 1600 if task == "timeline" else 1000
    if (state.get("flags") or {}).get("asked_in_their_language"):
        max_out_tokens *= 2  # other languages take more tokens, and half an answer is an error

    if deps.llm_client is None:
        await emit(deps, "STEP_FINISHED", stepName="generate_cited_answer")
        return {"abstained": True, "abstain_reason": "no_llm_client"}

    flags = dict(state.get("flags") or {})
    try:
        try:
            cited_resp, usage = await llm_structured_traced(
                deps,
                prompt=prompt,
                schema=CitationResponse,
                system_instruction=sys_instruction,
                temperature=0.0,
                max_output_tokens=max_out_tokens,
            )
        except ProviderUnavailableError as exc:
            if not isinstance(exc.__cause__, ValidationError):
                raise
            # Claude did answer, and the end was cut off. That was "something on our side" too.
            max_out_tokens *= 2
            flags["asked_with_more_room"] = True
            cited_resp, usage = await llm_structured_traced(
                deps,
                prompt=prompt,
                schema=CitationResponse,
                system_instruction=sys_instruction,
                temperature=0.0,
                max_output_tokens=max_out_tokens,
            )
        budgets = update_budget_tokens(budgets, usage)
        found = _asked_and_found(question, [pch.text for pch in packed_chunks])
        look = SECOND_LOOK.format(names=" and ".join(found)) if found else ""
        if not look and any(pch.source_type == OWN_DOCUMENT for pch in packed_chunks):
            look = SECOND_LOOK_OWN
        if cited_resp.abstained and look and deps.settings.second_look_enabled:
            # Only what this person may read is among the passages, so a second look shows nothing
            # that the first one didn't.
            try:
                again, usage = await llm_structured_traced(
                    deps,
                    prompt=f"{prompt}\n\n{look}",
                    schema=CitationResponse,
                    system_instruction=sys_instruction,
                    temperature=0.0,
                    max_output_tokens=max_out_tokens,
                )
            except Exception as exc:  # then the first answer stands
                logger.warning("second_look_failed", error=str(exc))
                flags["second_look"] = "failed"
            else:
                budgets = update_budget_tokens(budgets, usage)
                flags["second_look"] = "declined again" if again.abstained else "answered"
                if not again.abstained:
                    cited_resp = again
    except ProviderUnavailableError as exc:
        # what it was goes into every result, so that nobody has to guess again
        flags["failed_with"] = type(exc.__cause__ or exc).__name__
        logger.warning(
            "generate_cited_answer_provider_unavailable",
            error=str(exc),
            error_type=flags["failed_with"],
        )
        refused = isinstance(exc.__cause__, LLMRefusalError)
        await emit(deps, "STEP_FINISHED", stepName="generate_cited_answer")
        return {
            "abstained": True,
            "abstain_reason": CLAUDE_REFUSED if refused else "provider_unavailable",
            "budgets": budgets,
            "flags": flags,
        }
    except Exception as exc:
        logger.warning("generate_cited_answer_failed", error=str(exc))
        await emit(deps, "STEP_FINISHED", stepName="generate_cited_answer")
        return {"abstained": True, "abstain_reason": "generation_error", "budgets": budgets}

    budgets["latency_ms"] = elapsed_ms(deps)
    await emit(deps, "STEP_FINISHED", stepName="generate_cited_answer")
    return {
        "answer": cited_resp.model_dump(mode="json"),
        "abstained": cited_resp.abstained,
        "abstain_reason": cited_resp.abstain_reason or "",
        "budgets": budgets,
        "flags": flags,
    }


def _without_ranks(answer: CitationResponse, texts: Mapping[str, str]) -> CitationResponse:
    """Only the counts know which story is the biggest: see `biggest.py`."""

    def modest[T: (CitedSentence, TimelineEntry)](said: list[T]) -> list[T]:
        kept = []
        for one in said:
            counted = any(sid in texts for sid in one.source_ids if sid.startswith("metrics:"))
            sources = " ".join(texts.get(sid, "") for sid in one.source_ids)
            text = one.text if counted else biggest.without_a_rank(one.text, sources)
            if text:
                kept.append(one if text == one.text else one.model_copy(update={"text": text}))
        return kept

    return answer.model_copy(
        update={
            "sentences": modest(answer.sentences),
            "timeline_entries": modest(answer.timeline_entries),
        }
    )


def _with_marks(sentences: list[CitedSentence], numbers: Mapping[str, Any]) -> str:
    """As `verify_citations` writes them: each sentence and the numbers of its sources."""
    marks = ("".join(f"[{numbers[sid]}]" for sid in s.source_ids) for s in sentences)
    return " ".join(f"{s.text} {m}" for s, m in zip(sentences, marks, strict=True))


def _no_word_about_the_rest(
    sentences: list[CitedSentence], asked: str, files: int, typed: str
) -> tuple[list[CitedSentence], bool, bool]:
    """A search brings the few files that fit best. A "no" about all of them becomes one about
    those, with the same sources. Also: whether it did, and whether there was one at all."""
    if wants_more_than_a_search(asked):
        sentences = [s.model_copy(update={"text": without_only(s.text)}) for s in sentences]
    found, whole = nothing_said_of_all([s.text for s in sentences], asked)
    if not whole or not found:  # one subject of several: its name has to stay
        return sentences, False, bool(found)
    sources = list(dict.fromkeys(sid for i in found for sid in sentences[i].source_ids))
    ours = CitedSentence(text=not_in_these(files, typed), source_ids=sources)
    return [ours, *(s for i, s in enumerate(sentences) if i not in found)], True, True


def _counted_by_code(
    verified: VerifiedCitationResult, state: AgentState, deps: AgentDeps
) -> VerifiedCitationResult | None:
    """Claude's counts were refused, and no other is left: the table in a sentence of code's own.

    It goes through the same check as Claude's.
    """
    if not verified.refused_figures or any(re.search(r"\d", s.text) for s in verified.sentences):
        return None
    question, retrieved = str(state.get("question", "")), list(state.get("retrieved") or [])
    ours = [
        CitedSentence(text=said, source_ids=[sid])
        for sid in (
            str(i.get("chunk_id")) for i in retrieved if i.get("source_type") == "gdelt_metrics"
        )
        if (said := counts.in_words(deps.text_cache.get(sid, ""), question))
    ]
    if not ours:
        return None
    again = verify_citations(
        CitationResponse(sentences=ours),
        retrieved,
        deps.auth_ctx,
        task="metrics",
        max_date_lag_days=deps.settings.timeline_date_lag_days,
        drop_policy=deps.settings.citation_drop_policy,
        question=question,
        texts=deps.text_cache,
    )
    if again.abstained or len(again.sentences) != len(ours):
        return None
    return replace(
        again,
        dropped_sentence_count=verified.dropped_sentence_count,
        invented_figures=verified.invented_figures,
        refused_figures=verified.refused_figures,
    )


async def verify_citations_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Deterministically verify every sentence citation against authorized retrieved IDs."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="verify_citations")

    if state.get("abstained"):
        await emit(deps, "STEP_FINISHED", stepName="verify_citations")
        return {}

    if (state.get("flags") or {}).get("lane") == FREE:
        checked = free_answer(state, deps)
        await emit(deps, "STEP_FINISHED", stepName="verify_citations")
        return checked

    raw_answer = state.get("answer") or {}
    written = CitationResponse.model_validate(raw_answer)
    parsed = _without_ranks(written, deps.text_cache)
    if not (parsed.sentences or parsed.timeline_entries) and (
        written.sentences or written.timeline_entries
    ):
        await emit(deps, "STEP_FINISHED", stepName="verify_citations")
        return {"abstained": True, "abstain_reason": biggest.CANT_RANK}
    task = str((state.get("intent") or {}).get("task", "lookup"))
    verified = verify_citations(
        parsed,
        list(state.get("retrieved") or []),
        deps.auth_ctx,
        task=task,
        max_date_lag_days=deps.settings.timeline_date_lag_days,
        drop_policy=deps.settings.citation_drop_policy,
        question=str(state.get("question", "")),
        texts=deps.text_cache,
        newest_first=bool((state.get("intent") or {}).get("newest_first")),
        typed=str((state.get("flags") or {}).get("asked_in_their_language") or ""),
    )

    flags = dict(state.get("flags") or {})
    if task == "metrics" and not flags.get("asked_in_their_language"):
        if by_code := _counted_by_code(verified, state, deps):
            verified = by_code
            flags["counted_by_code"] = True
    flags["dropped_sentences"] = verified.dropped_sentence_count
    flags["dropped_timeline_entries"] = verified.dropped_timeline_entries
    flags["rejected_source_ids"] = verified.rejected_source_ids
    flags["moved_sources"] = verified.moved_sources
    flags["unconfirmed_figures"] = verified.unconfirmed_figures
    flags["invented_figures"] = verified.invented_figures
    flags["refused_figures"] = verified.refused_figures[:5]
    flags["citation_support_ratio"] = verified.citation_support_ratio
    if verified.abstained and verified.abstain_reason_type:
        flags["abstain_reason_type"] = verified.abstain_reason_type

    rendered, sentences = verified.rendered_text, list(verified.sentences)
    cited = {(c.get("source_type"), c.get("doc_id")) for c in verified.citations}
    files = sum(kind == "tenant_doc" for kind, _ in cited)
    asked = str(state.get("question", ""))
    # only if it was found to be in another language: "List every record that has a limit" has an
    # "a" and no other small word, and would pass for Portuguese
    typed = str(flags.get("asked_in_their_language") or "")
    only_files, wants = bool(files) and files == len(cited), wants_more_than_a_search(asked)
    denied = of_all = False
    if only_files and sentences:
        sentences, denied, of_all = _no_word_about_the_rest(sentences, asked, files, typed)
        if sentences != verified.sentences:
            numbers = {str(c.get("chunk_id")): c.get("index") for c in verified.citations}
            before, after = (_with_marks(said, numbers) for said in (verified.sentences, sentences))
            rendered = rendered.replace(before, after, 1)
    if only_files and (wants or of_all) and not denied:
        note = only_the_closest(files, wants == "the extreme", typed)
        # beside what Claude didn't find, and apart from the sentences that have a source
        rendered += f"{' ' if '\n\n' in rendered else '\n\n'}{note}"
    if not verified.abstained and (too_many := left_out(asked)):
        note = only_the_first(MAX_IDENTIFIERS, too_many, typed)
        rendered += f"{' ' if '\n\n' in rendered else '\n\n'}{note}"

    await emit(deps, "STEP_FINISHED", stepName="verify_citations")
    return {
        "answer": {
            "sentences": [s.model_dump(mode="json") for s in sentences],
            "timeline_entries": [e.model_dump(mode="json") for e in verified.timeline_entries],
            "citations": verified.citations,
            "rendered_text": rendered,
        },
        "abstained": verified.abstained,
        "abstain_reason": verified.abstain_reason,
        "flags": flags,
    }


async def sanitize_output_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Strip unsafe content and stream verified timeline entries progressively via AG-UI."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="sanitize_output")
    answer = dict(state.get("answer") or {})
    flags = dict(state.get("flags") or {})

    citations = list(answer.get("citations") or [])
    allowed_domains = extract_allowed_domains([str(c.get("source_uri", "")) for c in citations])
    cite_num_by_id = {
        str(c.get("chunk_id", "")): int(c.get("index", 0)) for c in citations if c.get("chunk_id")
    }

    rendered = str(answer.get("rendered_text", ""))
    san_rendered = sanitize_output(rendered, allowed_domains=allowed_domains)
    answer["rendered_text"] = san_rendered.text

    canary_seen = san_rendered.canary_redacted
    clean_sentences: list[dict[str, Any]] = []
    for sent in answer.get("sentences") or []:
        s_res = sanitize_output(str(sent.get("text", "")), allowed_domains=allowed_domains)
        canary_seen = canary_seen or s_res.canary_redacted
        clean_sentences.append({"text": s_res.text, "source_ids": list(sent.get("source_ids", []))})
    answer["sentences"] = clean_sentences

    clean_timeline: list[dict[str, Any]] = []
    abstained = bool(state.get("abstained", False))
    for idx, entry in enumerate(answer.get("timeline_entries") or [], start=1):
        t_res = sanitize_output(str(entry.get("text", "")), allowed_domains=allowed_domains)
        canary_seen = canary_seen or t_res.canary_redacted
        s_ids = [str(sid) for sid in (entry.get("source_ids") or [])]
        clean_entry = {
            "date": str(entry.get("date", "")),
            "text": t_res.text,
            "source_ids": s_ids,
        }
        clean_timeline.append(clean_entry)
        if not abstained and clean_entry["date"] and clean_entry["text"] and s_ids:
            await emit(
                deps,
                "CUSTOM",
                name="timeline_entry",
                value={
                    "index": idx,
                    **clean_entry,
                    "citation_numbers": [cite_num_by_id[s] for s in s_ids if s in cite_num_by_id],
                },
            )
    answer["timeline_entries"] = clean_timeline

    flags["canary_redacted"] = canary_seen
    flags["stripped_images"] = san_rendered.stripped_images
    flags["stripped_html"] = san_rendered.stripped_html
    flags["stripped_urls"] = san_rendered.stripped_urls

    await emit(deps, "STEP_FINISHED", stepName="sanitize_output")
    return {"answer": answer, "flags": flags}
