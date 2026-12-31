"""New people and questions for a comparison (`evals/invent.py`), and who takes part in it."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from claude_agent_sdk import (
    AssistantMessage,
    ResultMessage,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)
from evals import invent
from evals.agent_sdk import ClaudeAgentSdk, take
from evals.own_words import compared, summary
from evals.schemas import Reply

from gdelt_intel.auth.context import RequestAuthContext

pytestmark = pytest.mark.unit


def _twelve(**changes: Any) -> invent.Twelve:
    one = {
        "company": "acme_corp",
        "role": "analyst",
        "who": "w",
        "goal": "g",
        "questions": ["a", "limit of ACM-2048?", "c", "d", "one too many"],
    }
    return invent.Twelve.model_validate(
        {"people": [one | {"name": f"P{n}"} | changes for n in range(12)]}
    )


def test_people_come_in_the_form_of_the_other_groups_and_name_no_record() -> None:
    people = invent.as_people(_twelve())
    assert len(people) == 12
    assert people[0]["questions"] == ["a", "limit of that one?", "c", "d"]
    with pytest.raises(SystemExit):
        invent.as_people(_twelve(name="the same"))
    with pytest.raises(SystemExit):
        invent.as_people(_twelve(questions=["a"]))


def test_what_is_there_is_never_written_over(tmp_path: Path) -> None:
    there = tmp_path / "sixth.json"
    there.write_text("[]")
    for write in (invent.people, invent.alike):
        with pytest.raises(SystemExit):
            write(there)
    assert there.read_text() == "[]"


def test_the_files_asked_about_have_others_like_them_and_no_earlier_question() -> None:
    picked = invent.files_that_resemble_others(40)
    used = {
        json.loads(line)["doc_id"]
        for asked in invent.NATURAL.glob("*.jsonl")
        for line in asked.read_text().splitlines()
    }
    there = invent.IN_THE_DEMO.read_text().split()
    assert {str(one.doc_id) for one, _ in picked} <= set(there)
    assert len({str(one.doc_id) for one, _ in picked}) == len(picked) > 0
    assert not used & {str(one.doc_id) for one, _ in picked}

    for one, others in picked:
        assert len(others) == 3
        assert all((o.tenant_id, o.access_role) == (one.tenant_id, one.access_role) for o in others)


def test_a_second_question_is_about_the_same_files_and_knows_the_first() -> None:
    files, before = invent.the_same_files_again(invent.NATURAL / "similar.jsonl")
    assert len(files) == len(before) == 40
    for one, others in files:
        assert before[str(one.doc_id)].endswith(")") and len(others) == 3
        assert all((o.tenant_id, o.access_role) == (one.tenant_id, one.access_role) for o in others)


def test_the_agent_sdk_gets_the_example_the_skill_and_a_form() -> None:
    agent = ClaudeAgentSdk(
        url="http://127.0.0.1:1",
        model="claude-haiku-5-5",
        token_for=lambda _: "t",
        read_passages=None,  # type: ignore[arg-type]
    )
    options = agent.options(RequestAuthContext("acme_corp", "analyst", "u"), "/tmp/empty")
    assert options.tools == [] and options.permission_mode == "dontAsk"
    assert options.mcp_servers["news"]["url"] == "http://127.0.0.1:1/mcp"
    assert "# Researching events" in options.system_prompt
    assert options.output_format["type"] == "json_schema"
    assert options.cwd == "/tmp/empty"


def test_what_the_agent_sdk_says_becomes_a_reply() -> None:
    reply, found = Reply(), []  # type: ignore[var-annotated]
    source = "00000000-0000-0000-0000-000000000001"
    call = ToolUseBlock(id="1", name="mcp__news__hybrid_search", input={"query": "strike"})
    take(AssistantMessage(content=[call], model="m"), reply, found)
    result = ToolResultBlock(
        tool_use_id="1", content=[{"type": "text", "text": json.dumps({"source_id": source})}]
    )
    for _ in range(2):
        take(UserMessage(content=[result]), reply, found)
    said = {"answered": True, "answer": "A strike.", "source_ids": [source]}
    rest: dict[str, Any] = {
        "duration_ms": 1,
        "duration_api_ms": 1,
        "num_turns": 2,
        "session_id": "s",
    }
    usage = {"input_tokens": 5, "cache_read_input_tokens": 90, "output_tokens": 7}
    end = ResultMessage(
        subtype="success",
        is_error=False,
        total_cost_usd=0.002,
        usage=usage,
        structured_output=said,
        **rest,
    )
    take(end, reply, found)
    assert (reply.text, reply.cited, reply.tools) == ("A strike.", [source], ["hybrid_search"])
    assert found == [{"chunk_id": source}]
    assert (reply.input_tokens, reply.output_tokens, reply.cost_usd) == (95, 7, 0.002)
    broken = Reply()
    take(ResultMessage(subtype="error_max_turns", is_error=True, **rest), broken, [])
    assert broken.error.startswith("error_max_turns")


def test_right_and_wrong_are_counted_for_each_setup() -> None:
    def row(setup: str, n: int, right: bool, kind: str = "files") -> dict[str, Any]:
        same = {"declined": False, "error": "", "leaks": [], "cost_usd": 0.001, "seconds": n}
        return {"setup": setup, "id": str(n), "right": right, "kind": kind, **same}

    rows = [row("agent", n, n == 1) for n in (1, 2, 3)] + [
        row("two lanes", n, True) for n in (1, 2, 3)
    ]
    assert summary(rows[:3])["right"]["count"] == 1
    assert summary(rows[:3])["wrong_and_not_declined"] == 2
    assert compared(rows, "agent", "two lanes")["better"] == 2
