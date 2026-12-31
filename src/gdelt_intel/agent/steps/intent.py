"""What is being asked: read by rules first, and by Claude where the words leave it open."""

from __future__ import annotations

import datetime as dt
import json
import re
from typing import Any, Literal

from langchain_core.runnables import RunnableConfig

from gdelt_intel.agent import replies
from gdelt_intel.agent.injection import detect_out_of_scope
from gdelt_intel.agent.state import AgentState, Intent, extract_deps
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
from gdelt_intel.agent.steps.prompts import SYSTEM_PARSE_INTENT
from gdelt_intel.agent.steps.watch import start_the_look
from gdelt_intel.ingestion.reference import load_reference_tables
from gdelt_intel.retrieval.exact import extract_identifiers
from gdelt_intel.retrieval.query_parser import isnt_sure_of_the_day, parse_query_filters

_METRICS_KEYWORDS = (
    "how many events",
    "how many protests",
    "how many threats",
    "how many assaults",
    "how many clashes",
    "event count",
    "event metrics",
    "average goldstein",
    "mean goldstein",
    "average tone",
    "mean tone",
    "daily volume",
    "count events",
)
_COMPARE_KEYWORDS = (" compare ", " versus ", " vs ", "difference between")
_TIMELINE_KEYWORDS = (
    " timeline",
    " chronology",
    " chronological",
    " day by day",
    " day-by-day",
    " sequence of events",
    " over time",
    " evolution of ",
)
#: "How many memos do we have?" The count tool knows news events only, so these are looked up.
_COUNTS_FILES = re.compile(
    # what is counted stands right behind it: "how many protests broke records" counts protests
    r"\b(?:how many|number of|count) (?:of )?(?:the |our |all )?"
    r"(?:(?!\w+s\b|(?:people|men|women|children|police)\b)[\w-]+ ){0,2}"
    r"(?:memos?|files?|records?|documents?|polic(?:y|ies)|limits?|ceilings?)\b",
    re.IGNORECASE,
)
#: "Compare India and Pakistan on 11 December, who had more stories?" Claude reads a comparison, and
#: two searches can't say it. Only of news: "who had more to say" isn't counted.
_WHO_HAD_MORE = (
    r"\b(?:which|who)(?: (?:country|place|one|of (?:them|the two)))? (?:had|has|got|gets|saw) "
    r"(?:the )?(?:more|most|fewer|fewest|less|least) "
    r"(?:news|stor(?:y|ies)|events?|articles?|reports?|coverage)\b"
)
#: Words that ask for a number. Claude alone would also count what stands in a document.
_COUNTING_RE = re.compile(
    r"\b(?:how many|how often|number of|counts?|total|more or (?:fewer|less)|fewer|the most)\b"
    # "Which had more news in the last seven days, Pakistan or Iran?"
    r"|\b(?:which|who|where)\b[^.?!]{0,30}\b(?:more|less)\b[^.?!]*\bor\b"
    # "Was there more news about Russia or Ukraine?", and not "Is there anything more on it?"
    r"|\b(?:was|were|is|are) there\b[^.?!]{0,20}\b(?:more|less) "
    r"(?:news|stor(?:y|ies)|events?|articles?|reports?|coverage)\b[^.?!]*\bor\b"
    rf"|{_WHO_HAD_MORE}",
    re.IGNORECASE,
)
_LATEST_RE = re.compile(r"\b(?:latest|newest|most recent)\b", re.IGNORECASE)
_MULTIHOP_CONNECTOR_RE = re.compile(
    r"\b(?:relate to|compare(?:d)? with|align with|versus|vs\.?|difference between)\b",
    re.IGNORECASE,
)


#: Small words that only English has. "In", "an", "was", "so" and "me" stand in other languages too.
_ENGLISH_WORDS = frozenset(
    "the and of is are were be been does did have what which who whom whose when where why how "
    "there this that these those its you we they our your my not can could would should will about "
    "from with by if please tell show give anything something going just got like lately happened "
    "happening news latest between any both".split()
)


def written_in_english(question: str) -> bool:
    """Claude also "translates" typos and dialect, so the words have a say as well."""
    return any(w in _ENGLISH_WORDS for w in re.findall(r"[^\W\d_]+", question.lower()))


def _in_english(question: str, translated: str | None) -> str | None:
    """The question in English if it is in another language. All news and files here are English, so
    a German question found nothing in them. No record may get lost on the way, and none appear."""
    english = (translated or "").strip()
    if not english or english == question or written_in_english(question):
        return None
    same = set(extract_identifiers(english)) == set(extract_identifiers(question))
    return english if same else None


def deterministic_intent(
    question: str,
    *,
    history_summary: dict[str, Any] | None = None,
    recent_turns: list[dict[str, str]] | None = None,
    reference_date: dt.date | None = None,
) -> Intent:
    parsed = parse_query_filters(question, reference_date=reference_date)
    low = f" {question.lower()} "

    countries = list(parsed.countries)
    date_from = parsed.date_from.isoformat() if parsed.date_from else None
    date_to = parsed.date_to.isoformat() if parsed.date_to else None
    query_rewrite = question.strip()[:512]

    # Build effective prior memory from compacted history_summary + uncompacted prior user turns.
    prev_countries: list[str] = []
    prev_win: dict[str, Any] = {}
    prev_entities: list[str] = []
    if history_summary:
        prev_countries = [str(c) for c in history_summary.get("countries", []) if c]
        prev_win = dict(history_summary.get("date_window") or {})
        prev_entities = [str(e) for e in history_summary.get("entities", []) if e]

    prior_turns = list(recent_turns or [])
    if prior_turns and prior_turns[-1].get("role") == "user":
        prior_turns = prior_turns[:-1]
    prior_user_texts = [
        str(t.get("content", "")).strip()
        for t in prior_turns
        if t.get("role") == "user" and str(t.get("content", "")).strip()
    ]
    if prior_user_texts:
        last_u = parse_query_filters(prior_user_texts[-1], reference_date=reference_date)
        if not prev_countries and last_u.countries:
            prev_countries = list(last_u.countries)
        if not prev_win.get("from") and last_u.date_from is not None:
            prev_win["from"] = last_u.date_from.isoformat()
            prev_win["to"] = (last_u.date_to or last_u.date_from).isoformat()
        if not prev_entities and len(prior_user_texts[-1].split()) >= 3:
            prev_entities = [prior_user_texts[-1][:120]]

    # Follow-up inheritance when current turn narrows or shifts filters.
    if prev_countries and not countries:
        countries = prev_countries[:5]
    # "And the day before?" Not "the day before yesterday", which says itself which day it is.
    if date_from is None and ("day before" in low or "previous day" in low):
        anchor = prev_win.get("from") or prev_win.get("to")
        if isinstance(anchor, str) and anchor:
            try:
                prev_day = dt.date.fromisoformat(anchor) - dt.timedelta(days=1)
                date_from = prev_day.isoformat()
                date_to = prev_day.isoformat()
            except ValueError:
                pass
    elif date_from is None and isinstance(prev_win.get("from"), str):
        date_from = prev_win["from"]
        date_to = prev_win.get("to") or date_from

    if len(question.split()) <= 6 and prev_entities:
        ents = " ".join(prev_entities[:2])
        query_rewrite = f"{question.strip()} {ents}".strip()[:512]

    task: Literal["lookup", "timeline", "compare", "metrics", "out_of_scope"] = "lookup"
    if any(kw in low for kw in _METRICS_KEYWORDS):
        task = "metrics"
    elif any(kw in low for kw in _TIMELINE_KEYWORDS):
        task = "timeline"
    elif any(kw in low for kw in _COMPARE_KEYWORDS) and len(countries) >= 2:
        task = "compare"
    elif (
        date_from
        and date_to
        and date_from != date_to
        # Whoever names one record, or a day they aren't sure of, wants one thing and no list.
        and not extract_identifiers(question)
        and not isnt_sure_of_the_day(question)
    ):
        task = "timeline"

    sub_queries: list[str] = []
    if task == "compare" and len(countries) >= 2:
        sub_queries = [f"{query_rewrite} ({cc})"[:512] for cc in countries[:3]]
    elif _MULTIHOP_CONNECTOR_RE.search(question):
        parts = _MULTIHOP_CONNECTOR_RE.split(question, maxsplit=1)
        if len(parts) == 2:
            left = re.sub(
                r"^(?:how\s+(?:did|do|does|are|were)\s+|what\s+)",
                "",
                parts[0].strip(" ?."),
                flags=re.IGNORECASE,
            ).strip()
            right = parts[1].strip(" ?.")
            if len(left) >= 6 and len(right) >= 6:
                sub_queries = [left[:512], right[:512]]
                if any(kw in low for kw in _COMPARE_KEYWORDS):
                    task = "compare"

    return Intent(
        task=task,
        query_rewrite=query_rewrite,
        date_from=date_from,
        date_to=date_to,
        countries=countries[:5],
        root_code=parsed.root_code,
        entities=[],
        source_types=[],
        sub_queries=sub_queries,
    )


async def parse_intent_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Parse structured intent before tool planning (`LLM` + deterministic filter guard)."""
    deps = extract_deps(config)
    start_the_look(state, deps)
    await emit(deps, "STEP_STARTED", stepName="parse_intent")
    if state.get("abstained"):
        await emit(deps, "STEP_FINISHED", stepName="parse_intent")
        return {}

    question = str(state.get("question", ""))
    history_summary, recent_turns = _conversation(state)
    det_intent = deterministic_intent(
        question,
        history_summary=history_summary,
        recent_turns=recent_turns,
        reference_date=effective_ref_date(deps),
    )
    budgets = dict(state.get("budgets") or {})
    updates: dict[str, Any] = {}

    chosen = det_intent
    if deps.llm_client is not None and check_budget(state, deps) is None:
        context_hint = ""
        if history_summary:
            context_hint = (
                f"\nPrior context summary: "
                f"{json.dumps(history_summary, separators=(',', ':'), ensure_ascii=False)}"
            )
        elif earlier := [t for t in recent_turns[:-1] if t.get("role") == "user"]:
            asked = " | ".join(str(t.get("content", ""))[:160] for t in earlier[-3:])
            context_hint = f"\nEarlier questions of the same person: {asked}"
        today = effective_ref_date(deps)
        prompt = f"Today is {today}.\nQuestion: {question}{context_hint}"
        try:
            llm_intent, usage = await llm_structured_traced(
                deps,
                prompt=prompt,
                schema=Intent,
                system_instruction=SYSTEM_PARSE_INTENT,
                temperature=0.0,
                max_output_tokens=220 if written_in_english(question) else 600,
            )
            budgets = update_budget_tokens(budgets, usage)
            if english := _in_english(question, llm_intent.in_english):
                # From here on it runs like any English question. Only the answer is written in the
                # language they asked in (steps/answer.py).
                flags = dict(state.get("flags") or {}) | {"asked_in_their_language": question}
                updates = {"question": english, "flags": flags}
                question = english
                chosen = det_intent = deterministic_intent(
                    english,
                    history_summary=history_summary,
                    recent_turns=recent_turns,
                    reference_date=today,
                )
                out_of_scope, reason = detect_out_of_scope(english)
                if out_of_scope:
                    await emit(deps, "STEP_FINISHED", stepName="parse_intent")
                    return updates | {
                        "intent": {"task": "out_of_scope"},
                        "abstained": True,
                        "abstain_reason": reason,
                        "budgets": budgets,
                    }
            if _is_a_remark(llm_intent, det_intent, question):
                await emit(deps, "STEP_FINISHED", stepName="parse_intent")
                return updates | {
                    "intent": {"task": "out_of_scope"},
                    "abstained": True,
                    "abstain_reason": replies.NOTHING_ASKED,
                    "budgets": budgets,
                }
            # What the words say exactly counts first. Claude fills in what they leave open, and
            # nothing at all when a record or an event is named: that finds itself.
            named = bool(extract_identifiers(question))
            read = Intent() if named else _checked_reading(llm_intent, today=today)
            low_q = f" {question.lower()} "
            if _COUNTS_FILES.search(question):  # the count tool knows news events only
                chosen_task: Any = "lookup"
            elif (
                det_intent.task == "metrics"
                or (read.task == "metrics" and _COUNTING_RE.search(question))
                # Of all words for a number only these: "Compare how many people died in ..."
                or (read.task == "compare" and re.search(_WHO_HAD_MORE, question, re.IGNORECASE))
            ):
                chosen_task = "metrics"
            elif any(kw in low_q for kw in _TIMELINE_KEYWORDS):
                chosen_task = "timeline"
            elif llm_intent.task == "timeline" and extract_identifiers(question):
                chosen_task = "lookup"  # It names one record or event, so there is nothing to list.
            elif llm_intent.task in {"lookup", "timeline", "compare"}:
                chosen_task = llm_intent.task
            else:
                chosen_task = det_intent.task
            date_from, date_to = det_intent.date_from, det_intent.date_to
            if date_from is None:
                date_from, date_to = read.date_from, read.date_to
            search_words = det_intent.query_rewrite
            if not named and read.date_from is None and RIGHT_NOW_RE.search(question):
                # "Which limit applies today?" isn't about one day. The search tool reads dates
                # out of its query as well, so the word goes.
                date_from = date_to = None
                search_words = RIGHT_NOW_RE.sub("", search_words).strip()
            if own_files := (
                chosen_task == "lookup"
                and read.about == "company files"
                and deps.auth_ctx.tenant_id != "global_public"
            ):
                # "Are we on track for 28 November?" is about what a file says of that day. As a
                # filter it hid every file that wasn't written on it.
                date_from = date_to = None
            of_events = chosen_task in {"timeline", "metrics", "compare"}
            merged_sub_queries = [
                sq[:512]
                for sq in (
                    llm_intent.sub_queries[:2]
                    if len(llm_intent.sub_queries) >= 2 or not det_intent.sub_queries
                    else det_intent.sub_queries[:2]
                )
            ]
            parts_name = {i for sq in merged_sub_queries for i in extract_identifiers(sq)}
            if set(extract_identifiers(question)) - parts_name:
                # "Reserve ceiling of the Gdansk yard" without its number finds every other yard
                merged_sub_queries = []
            # "American soldiers in Caracas" names the United States, and is about Venezuela too
            abroad = (
                chosen_task == "lookup"
                and read.about == "news"
                and bool(det_intent.countries)
                and not set(read.countries) <= set(det_intent.countries)
            )
            chosen = Intent(
                task=chosen_task,
                about=read.about,
                query_rewrite=search_words[:512],
                date_from=date_from,
                date_to=date_to,
                countries=list(
                    dict.fromkeys(
                        [*det_intent.countries, *(read.countries if of_events or abroad else [])]
                        if updates or abroad
                        else det_intent.countries or (read.countries if of_events else [])
                    )
                )[:5],
                root_code=det_intent.root_code
                or (read.root_code if chosen_task == "metrics" else None),
                entities=llm_intent.entities[:10],
                source_types=["tenant_doc"] if own_files else [],
                sub_queries=merged_sub_queries,
                newest_first=llm_intent.newest_first or bool(_LATEST_RE.search(question)),
            )
        except Exception as exc:
            logger.warning("parse_intent_llm_fallback", error=str(exc))
            chosen = det_intent

    budgets["latency_ms"] = elapsed_ms(deps)
    await emit(deps, "STEP_FINISHED", stepName="parse_intent")
    return {"intent": chosen.model_dump(mode="json"), "budgets": budgets, **updates}


def _is_a_remark(read: Intent, words: Intent, question: str) -> bool:
    """ "Cheers anyway mate, I'll google it" was searched for, and got a refusal. Claude says that
    nothing is asked, and the words may not say otherwise: a question mark, a figure, a place, a
    time or a record."""
    named = words.countries or words.date_from or extract_identifiers(question)
    return read.asks_nothing and not named and replies.may_be_a_remark(question)


def _conversation(state: AgentState) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """What was said before. Nothing, once a follow-up has been written out in full: a filter that
    sticks from an earlier question would then hide the answer to a new one."""
    if (state.get("flags") or {}).get("stands_alone"):
        return {}, []
    return dict(state.get("history_summary") or {}), list(state.get("recent_turns") or [])


def _checked_reading(read: Intent, *, today: dt.date) -> Intent:
    """What Claude read, without anything that can't be: other codes, and days after today."""

    def day(text: str | None) -> dt.date | None:
        try:
            return dt.date.fromisoformat((text or "")[:10])
        except ValueError:
            return None

    known = load_reference_tables().iso2_to_name
    first, last = day(read.date_from), day(read.date_to) or today
    real = first is not None and first <= min(last, today)
    return read.model_copy(
        update={
            "date_from": first.isoformat() if first and real else None,
            "date_to": min(last, today).isoformat() if real else None,
            "countries": [c for c in (c.strip().upper() for c in read.countries) if c in known],
            "root_code": read.root_code
            if re.fullmatch(r"0[1-9]|1\d|20", read.root_code or "")
            else None,
        }
    )


def route_after_intent(state: AgentState) -> Literal["refuse", "plan_tools"]:
    """Deterministic edge routing out-of-scope requests away from tool calls."""
    intent = state.get("intent") or {}
    if state.get("abstained") or intent.get("task") == "out_of_scope":
        return "refuse"
    return "plan_tools"
