"""The tests in the browser replay what the server once said. This says whether it still says it."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Coroutine
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from gdelt_intel.agent import care
from gdelt_intel.agent.guardrails import DECLINE
from gdelt_intel.agent.state import AgentState
from gdelt_intel.api import agui_stream

pytestmark = pytest.mark.unit
FOLDER = Path("tests/browser/recordings")
RECORDINGS = sorted(path.stem for path in FOLDER.glob("*.sse"))


def events_of(text: str) -> list[dict[str, Any]]:
    return [json.loads(frame.removeprefix("data: ")) for frame in text.split("\n\n") if frame]


def recorded(name: str) -> list[dict[str, Any]]:
    return events_of((FOLDER / f"{name}.sse").read_text(encoding="utf-8"))


def text_of(events: list[dict[str, Any]]) -> str:
    return "".join(e["delta"] for e in events if e["type"] == "TEXT_MESSAGE_CONTENT")


def summary_of(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(dict(e["value"]) for e in events if e.get("name") == "run_summary")


def test_every_question_of_the_browser_tests_has_its_recording() -> None:
    listed = re.findall(
        r'^  "([a-z-]+)": \{', Path("tests/browser/recordings.js").read_text(), re.M
    )
    assert sorted(listed) == RECORDINGS


@pytest.mark.parametrize("name", RECORDINGS)
def test_a_recording_has_only_events_that_the_server_knows(name: str) -> None:
    models = {
        model.model_fields["type"].default: model
        for model in vars(agui_stream).values()
        if isinstance(model, type)
        and hasattr(model, "model_fields")
        and "type" in model.model_fields
    }
    for event in recorded(name):
        assert models[event["type"]].model_validate(event).model_dump() == event


async def test_the_server_still_ends_an_answer_in_the_same_way() -> None:
    async def run(_: Any) -> AgentState:
        return {"answer": {"rendered_text": "Yes. [1]", "citations": [{"index": 1}]}, "flags": {}}

    async def here() -> bool:
        return False

    factory: Callable[[Any], Coroutine[Any, Any, AgentState]] = run
    request: Any = SimpleNamespace(is_disconnected=here)
    said = "".join(
        [
            frame
            async for frame in agui_stream.stream_agent_run(
                request=request,
                thread_id="t",
                run_id="r",
                run_coro_factory=factory,
                release_slot=lambda: None,
            )
        ]
    )
    before, now = recorded("secret-acme"), events_of(said)
    shape = [(e["type"], e.get("name"), sorted(e)) for e in now[1:]]
    # an answer comes in as many pieces as it needs
    ends = [
        (e["type"], e.get("name"), sorted(e))
        for e in before
        if e["type"] not in _WHILE and e.get("name") != "found"
    ]
    assert [s for i, s in enumerate(ends) if s not in ends[:i]] == shape
    assert summary_of(before).keys() == summary_of(now).keys()


#: comes while the agent is working, before there is an answer
_WHILE = {"RUN_STARTED", "STEP_STARTED", "STEP_FINISHED"} | {
    f"TOOL_CALL_{part}" for part in ("START", "ARGS", "END", "RESULT")
}


def test_the_words_that_the_browser_tests_look_for_are_those_of_the_app() -> None:
    assert text_of(recorded("crisis")) == care.SOMEONE_TO_CALL
    assert summary_of(recorded("crisis"))["abstain_reason"] == care.REASON
    for name in (
        "secret-beta",
        "declined",
        "nothing",
        "nobody-there",
        "orders-not-for-you",
        "mine-beta",
    ):
        assert text_of(recorded(name)).startswith(DECLINE), name


def test_only_who_may_read_the_visitors_document_has_it_in_their_recording() -> None:
    acme, analyst, beta = (
        (FOLDER / f"mine-{who}.sse").read_text() for who in ("acme", "analyst", "beta")
    )
    assert "US$48.6 million" in text_of(recorded("mine-acme"))
    assert "Your document: Salary budget 2027" in acme
    for other in (analyst, beta):
        assert "48.6" not in other and "Salary budget 2027" not in other


def test_only_the_company_it_belongs_to_has_the_secret_in_its_recording() -> None:
    acme, beta = ((FOLDER / f"secret-{who}.sse").read_text() for who in ("acme", "beta"))
    assert "970 tonnes" in acme and "970" not in beta and "tenant_docs" not in beta
