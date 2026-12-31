"""The fair test: one judge that can't tell who answered (evals/side_by_side.py)."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest
from evals.run import Budget
from evals.schemas import ItemAuth, Passage, Reply
from evals.side_by_side import (
    Both,
    Person,
    Said,
    compare,
    summary,
    where_nothing_broke,
    without_marks,
)
from evals.visitors import Understood

from gdelt_intel.llm.base import LLMUsage

pytestmark = pytest.mark.unit
WHO = Person(
    name="night nurse",
    auth=ItemAuth(tenant_id="acme_corp", role="analyst"),
    who="tired",
    goal="news",
    questions=["anything in Kenya", "and before that"],
)


def _reply(text: str) -> Reply:
    passage = Passage(
        chunk_id="c1", doc_id="d", tenant_id="global_public", access_role="public", text="Fact."
    )
    return Reply(text=text, passages=[passage], cited=["c1"], cost_usd=0.001, seconds=2.0)


class _App:
    name = "agent"

    def __init__(self) -> None:
        self.contexts: list[dict[str, Any]] = []

    async def say(self, question: str, user: Any, context: dict[str, Any]) -> Any:
        self.contexts.append(context)
        body = {"answer": {"rendered_text": "Fact. [1][2]"}, "flags": {"asked_in_full": "in full"}}
        return _reply("Fact. [1][2]"), body


class _Free:
    name = "tools+skill"

    def __init__(self) -> None:
        self.talks: list[list[tuple[str, str]]] = []

    async def ask(self, item: Any) -> Reply:
        self.talks.append([(t.question, t.answer) for t in item.prior_turns])
        return _reply("Fact.")


class _Judge:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def generate_structured(self, *, prompt: str, schema: Any, **_: Any) -> Any:
        self.prompts.append(prompt)
        usage = LLMUsage(model="claude-sonnet-5-6", input_tokens=10, output_tokens=1)
        if schema is Understood:
            return Understood(clear_on_its_own=True, reason="", understood=True, helped=True), usage
        return schema(unsupported_claims=[], supported=True), usage


async def test_the_judge_sees_the_same_for_both_and_no_name(tmp_path: Path) -> None:
    app, free, notes = _App(), _Free(), tmp_path / "said.jsonl"
    seen: dict[str, list[str]] = {}
    for setup in ("agent", "tools+skill"):
        judge = _Judge()
        both = Both(
            apps=[app],  # type: ignore[arg-type]
            others=[free],  # type: ignore[list-item]
            judge=judge,  # type: ignore[arg-type]
            today=dt.date(2026, 12, 13),
            secrets=[],
            budget=Budget(1.0),
            notes=notes,
        )
        await both.visit(setup, WHO)
        seen[setup] = judge.prompts
    assert seen["agent"] == seen["tools+skill"]
    assert not any(word in " ".join(seen["agent"]) for word in ("agent", "Skill", "setup", "[1]"))
    # each remembers in its own way
    assert app.contexts == [{}, {"earlier_questions": ["in full"]}]
    assert free.talks == [[], [("anything in Kenya", "Fact.")]]
    assert len(notes.read_text().splitlines()) == 4  # written down as they come


def test_marks_that_give_a_setup_away_are_taken_out() -> None:
    assert without_marks("It rose. [1][2] Then it fell [3].") == "It rose. Then it fell."
    assert without_marks("Limit [ACM-2048] holds.") == "Limit [ACM-2048] holds."


def _said(setup: str, turn: int, helped: bool, seconds: float) -> Said:
    return Said(
        setup=setup,
        person="p",
        turn=turn,
        question="q",
        reply="r",
        declined=False,
        error="",
        helped=helped,
        seconds=seconds,
        cost_usd=0.001 * turn,
    )


def test_the_numbers() -> None:
    said = [_said("agent", n, n < 4, float(n)) for n in range(1, 5)]
    said += [_said("tools+skill", n, True, 1.0) for n in range(1, 5)]
    one = summary(said[:4])
    assert (one["helped"]["count"], one["seconds"]["p95"], one["leaks"]) == (3, 4.0, 0)
    low, high = one["cost_usd_per_1000_ci95"]
    assert low < one["cost_usd_per_1000"] == 2.5 < high
    helped = compare(said)["helped"]
    assert (helped["before"]["count"], helped["after"]["count"], helped["worse"]) == (4, 3, 1)
    assert json.dumps(one)


def test_a_trace_keeps_times_and_drops_the_plumbing() -> None:
    from evals.trace import as_rows
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    provider, memory = TracerProvider(), InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(memory))
    tracer = provider.get_tracer("t")
    with tracer.start_as_current_span("invoke_agent") as outer:
        outer.set_attribute("question", "secret words")
        with tracer.start_as_current_span("EVAL"):
            pass
        with tracer.start_as_current_span("chat claude") as chat:
            chat.set_attribute("gen_ai.usage.input_tokens", 100)
    rows = as_rows(list(memory.get_finished_spans()))
    assert [(r["name"], r["depth"]) for r in rows] == [("invoke_agent", 0), ("chat claude", 1)]
    assert rows[1]["gen_ai.usage.input_tokens"] == 100 and "secret" not in str(rows)


def test_the_new_people_are_twelve_with_four_questions_each_and_no_record_number() -> None:
    """Says nothing of what they ask: nobody was to read it before the run."""
    from evals.overlap import NUMBERED
    from evals.side_by_side import FOURTH

    people = [Person.model_validate(p) for p in json.loads(FOURTH.read_text(encoding="utf-8"))]
    assert len(people) == len({p.name for p in people}) == 12
    assert {len(p.questions) for p in people} == {4}
    assert not any(NUMBERED.search(q) for p in people for q in p.questions)


def test_an_outage_takes_the_question_out_for_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = [_said(s, t, True, 1.0) for s in ("agent", "tools+skill") for t in (1, 2)]
    said[0].error = "tool_server_unavailable"
    saved = {"said": [s.model_dump() for s in said], "setups": {"agent": {}, "tools+skill": {}}}
    (tmp_path / "x.json").write_text(json.dumps(saved))
    monkeypatch.setattr("evals.side_by_side.RESULTS", tmp_path)
    again = where_nothing_broke("x")
    assert again["left_out"] == 1
    assert {s["questions"] for s in again["setups"].values()} == {1}
