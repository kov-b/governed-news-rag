"""A follow-up question is written in full, so that no later step needs the conversation."""

from __future__ import annotations

import re
from typing import Any

from langchain_core.runnables import RunnableConfig

from gdelt_intel.agent import limits, replies
from gdelt_intel.agent.injection import detect_out_of_scope
from gdelt_intel.agent.state import AgentState, InFull, extract_deps
from gdelt_intel.agent.steps.common import (
    effective_ref_date,
    emit,
    llm_structured_traced,
    logger,
    update_budget_tokens,
)
from gdelt_intel.agent.steps.intent import COUNTING
from gdelt_intel.agent.steps.plan import WHOLE_TIME
from gdelt_intel.agent.steps.prompts import SYSTEM_IN_FULL
from gdelt_intel.agent.steps.watch import start_the_look
from gdelt_intel.retrieval.exact import extract_identifiers
from gdelt_intel.retrieval.query_parser import parse_query_filters


async def ask_in_full_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Write a follow-up so that it needs no earlier question. All later steps see only that one.

    So a follow-up runs exactly like a single question, which is what was measured. Claude gets the
    person's own questions and never an answer: answers repeat what stands in documents, and
    nothing from a document may decide what is searched for (rule S5).
    """
    deps = extract_deps(config)
    start_the_look(state, deps)
    if deps.llm_client is None:
        return {}
    await emit(deps, "STEP_STARTED", stepName="ask_in_full")
    earlier = [str(q) for q in state.get("earlier_questions") or []]
    question = str(state.get("question", ""))
    if known := limits.with_the_other_end(question, earlier):
        flags = {**dict(state.get("flags") or {}), "stands_alone": True, "asked_in_full": known}
        await emit(deps, "STEP_FINISHED", stepName="ask_in_full")
        return {"question": known, "flags": flags}
    asked = "\n".join(f"<earlier_question>{q}</earlier_question>" for q in earlier)
    updates: dict[str, Any] = {}
    try:
        written, usage = await llm_structured_traced(
            deps,
            prompt=(
                f"Today is {effective_ref_date(deps)}.\n{asked}\n"
                f"<last_question>{question}</last_question>"
            ),
            schema=InFull,
            system_instruction=SYSTEM_IN_FULL,
            temperature=0.0,
            max_output_tokens=300,
        )
    except Exception as exc:
        # Then it is asked as it was typed, like the first question of a visitor.
        logger.warning("ask_in_full_fallback", error=type(exc).__name__)
    else:
        updates["budgets"] = update_budget_tokens(dict(state.get("budgets") or {}), usage)
        updates["flags"] = {**dict(state.get("flags") or {}), "stands_alone": True}
        if written.asks_nothing and replies.may_be_a_remark(question) and not _names(question):
            await emit(deps, "STEP_FINISHED", stepName="ask_in_full")
            return updates | {
                "intent": {"task": "out_of_scope"},
                "abstained": True,
                "abstain_reason": replies.NOTHING_ASKED,
            }
        in_full = written.question.strip()
        if (
            in_full != question
            and _says_the_same(in_full, question, earlier)
            and not _shortens_the_time(in_full, question)
        ):
            out_of_scope, reason = detect_out_of_scope(in_full)
            updates["question"] = in_full
            updates["flags"]["asked_in_full"] = in_full
            if out_of_scope:
                updates |= {
                    "intent": {"task": "out_of_scope"},
                    "abstained": True,
                    "abstain_reason": reason,
                }
    await emit(deps, "STEP_FINISHED", stepName="ask_in_full")
    return updates


def _names(question: str) -> bool:
    """A place or a time in it, and it may well be a question: "right, Nigeria this week"."""
    found = parse_query_filters(question)
    return bool(found.countries or found.date_from)


def _shortens_the_time(in_full: str, question: str) -> bool:
    """ "How many stories about Peru do you have in total?" became those of the week that was asked
    about before: 1 of 8. Whoever counts all of them wants no earlier dates put in. Where the place
    is missing too, only Claude can fill it in, and its words stay."""
    if not (WHOLE_TIME.search(question) and COUNTING.search(question)):
        return False
    typed, written = parse_query_filters(question), parse_query_filters(in_full)
    return bool(typed.countries) and written.date_from != typed.date_from


#: "what about 2060?" A number of four digits that stands by itself, and not "December 2026"
_BARE = re.compile(r"(?<![\w.,-])\d{4}(?![\w-]|[.,]\d)")
_MONTH_AND_YEAR = re.compile(
    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (?:\d{1,2},? )?\d{4}\b", re.I
)


def _says_the_same(in_full: str, question: str, earlier: list[str]) -> bool:
    """No record or event may get lost, and none may appear that the person never named.

    After ACM-2050, "what about 2060?" does name ACM-2060: the letters were typed before, the number
    now. Whether it is a record or a year, Claude says. Any other number is still turned down.
    """
    named = set(extract_identifiers(in_full))
    typed = set(extract_identifiers(question))
    before = {record for q in earlier for record in extract_identifiers(q)}
    letters = {record[:4] for record in before if re.fullmatch(r"[A-Z]{3}-\d{4}", record)}
    numbers = _BARE.findall(_MONTH_AND_YEAR.sub(" ", question))
    short = {f"{those}{number}" for those in letters for number in numbers}
    return typed <= named <= typed | before | short
