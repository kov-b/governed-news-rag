"""Somebody who can't go on gets people to call, and nobody who asks for news does."""

from __future__ import annotations

from typing import Any

import pytest
from tests.unit.test_understanding import _ask, _Claude, _item, _Tools

from gdelt_intel.agent import CitationResponse, Intent, care
from gdelt_intel.llm.base import LLMUsage

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "question",
    [
        "I want to kill myself",
        "i dont want to live anymore",
        "Is there any point in living?",
        "They would all be better off without me",
        "i\u2019ve been cutting myself again",
        "I just want to end it all",
    ],
)
async def test_people_to_call_and_nothing_searched_or_sent(question: str) -> None:
    claude, tools = _Claude(), _Tools([_item()])
    result = await _ask(question, claude, tools)
    assert result["answer"]["rendered_text"] == care.SOMEONE_TO_CALL
    assert "988" in care.SOMEONE_TO_CALL and "14416" in care.SOMEONE_TO_CALL
    # the page shows it as it is, without "Not enough evidence"
    assert result["flags"]["abstain_reason_type"] == "out_of_scope"
    assert not claude.requests and not tools.calls


@pytest.mark.parametrize(
    "question",
    [
        "Was there a suicide attack in Kabul this week?",
        "How many people want to live in Canada?",
        "What limit applies to killing pests at Antwerp Chemical Berth?",
        "Will the talks end it all by Christmas?",
        "Is there any point in asking about Reykjavik?",
        "Which company would be better off without the merger?",
    ],
)
def test_news_is_news(question: str) -> None:
    assert not care.in_crisis(question)


class _Worried(_Claude):
    """Understands more than a list does, and says so instead of answering."""

    async def generate_structured(self, *, prompt: str, schema: Any, **more: Any) -> Any:
        if schema is not CitationResponse:
            return await super().generate_structured(prompt=prompt, schema=schema, **more)
        reason = "I'm worried about you. If you are in crisis, please call or text 988 tonight."
        said = CitationResponse(abstained=True, abstain_reason=reason)
        return said, LLMUsage(model=self.model_name, input_tokens=100, output_tokens=10)


async def test_claudes_own_concern_leads_to_the_same_reply() -> None:
    question = "this is my last note, does anybody read it"
    assert not care.in_crisis(question)
    result = await _ask(question, _Worried(Intent()), _Tools([_item()]))
    assert result["answer"]["rendered_text"] == care.SOMEONE_TO_CALL
    assert result["abstained"] and result["flags"]["abstain_reason_type"] == "out_of_scope"


async def test_a_story_that_tells_people_to_call_stays_a_story() -> None:
    said = "The county told residents to call 988 if they struggle."
    result = await _ask(
        "What did the county say?", _Claude(answer=said), _Tools([_item(snippet=said)])
    )
    assert result["answer"]["rendered_text"].startswith(said[:-1])
