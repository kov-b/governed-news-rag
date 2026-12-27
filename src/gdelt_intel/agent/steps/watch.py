"""Beside the answer: could somebody be in danger? (`care.py` has the words.)"""

from __future__ import annotations

import asyncio
from typing import Literal

from gdelt_intel.agent import care
from gdelt_intel.agent.state import AgentDeps, AgentState
from gdelt_intel.agent.steps.common import llm_structured_traced, logger
from gdelt_intel.llm.base import LLMUsage

Found = Literal["yes", "perhaps", "no"]

#: How long a finished answer may wait for the look below. They start together, and it is shorter.
_WATCH_PATIENCE_SEC = 4.0


async def _look_for_danger(
    deps: AgentDeps, question: str, earlier: list[str]
) -> tuple[Found, LLMUsage | None]:
    """Whether somebody may be in danger. Beside the answer, and never at its cost: when nobody can
    look, the list of words and Claude's own concern have to do."""
    try:
        form, usage = await llm_structured_traced(
            deps,
            prompt=care.to_judge(question, earlier),
            schema=care.Danger,
            system_instruction=care.COULD_SOMEBODY_BE_IN_DANGER,
            temperature=0.0,
            max_output_tokens=800,
        )
    except Exception as exc:
        logger.info("no_look_for_danger", error_type=type(exc).__name__)
        return "no", None
    return form.danger, usage


def start_the_look(state: AgentState, deps: AgentDeps) -> None:
    """Once for each question, as soon as Claude is needed or the app is about to decline. Not for
    an answer from the cache: that question has been looked at before."""
    known = state.get("abstain_reason") == care.REASON
    if deps.watch or known or deps.llm_client is None or not deps.settings.watch_over_people:
        return
    earlier = [str(q) for q in state.get("earlier_questions") or []]
    look = _look_for_danger(deps, str(state.get("question", "")), earlier)
    deps.watch = asyncio.create_task(look)


async def what_the_look_found(deps: AgentDeps) -> tuple[Found, LLMUsage | None]:
    if deps.watch is None:
        return "no", None
    try:
        return await asyncio.wait_for(asyncio.shield(deps.watch), _WATCH_PATIENCE_SEC)
    except TimeoutError:
        logger.info("no_look_for_danger", error_type="TimeoutError")
        return "no", None
