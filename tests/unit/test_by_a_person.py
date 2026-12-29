"""A person's verdicts beside the judge's."""

from __future__ import annotations

import json

import pytest
from evals.by_a_person import HERE, InTheSources, TestQuestion, Verdict, questions, replies, sources
from evals.side_by_side import Said


def _said(turn: int, setup: str, *, helped: bool, declined: bool = False) -> Said:
    return Said(
        setup=setup,
        person="Ann",
        turn=turn,
        question="?",
        reply=".",
        declined=declined,
        error="",
        helped=helped,
        seconds=1,
        cost_usd=0,
    )


def _verdict(turn: int, setup: str, says: str) -> Verdict:
    shown = "A" if setup == "agent" else "B"
    return Verdict.model_validate(
        {
            "person": "Ann",
            "turn": turn,
            "setup": setup,
            "shown_as": shown,
            "says": says,
            "seconds_for_both": 60,
        }
    )


@pytest.mark.unit
def test_not_sure_decides_nothing_and_each_question_is_compared_with_itself() -> None:
    said = [
        _said(1, "agent", helped=True, declined=True),
        _said(1, "tools+skill", helped=True),
        _said(2, "agent", helped=False),
        _said(2, "tools+skill", helped=True),
        _said(3, "agent", helped=True),
        _said(3, "tools+skill", helped=False),
    ]
    out = replies(
        [
            _verdict(1, "agent", "no"),
            _verdict(1, "tools+skill", "yes"),
            _verdict(2, "agent", "no"),
            _verdict(2, "tools+skill", "not sure"),
            _verdict(3, "agent", "yes"),
            _verdict(3, "tools+skill", "yes"),
        ],
        said,
    )
    assert (out["questions"], out["replies"], out["not_sure"], out["minutes"]) == (3, 6, 1, 3)
    app, free = (out["setups"][name] for name in ("agent", "tools+skill"))
    assert (app["helped_says_the_person"]["count"], app["helped_says_the_person"]["of"]) == (1, 3)
    assert (free["helped_says_the_person"]["count"], free["helped_says_the_person"]["of"]) == (2, 2)
    assert free["not_sure"] == 1 and free["helped_says_the_judge"]["of"] == 3
    # question 2 has no verdict for one reply, so it isn't compared
    fair = out["person_question_by_question"]
    assert (fair["questions"], fair["only_the_app_helped"], fair["only_the_tools_helped"]) == (
        2,
        0,
        1,
    )
    assert out["judge_question_by_question"]["questions"] == 3
    assert (out["agree"]["count"], out["agree"]["of"]) == (3, 5)
    assert (out["only_the_judge_says_yes"], out["only_the_person_says_yes"]) == (1, 1)
    assert out["replies_that_found_nothing"] == {
        "replies": 1,
        "helped_says_the_person": 0,
        "helped_says_the_judge": 1,
        "only_the_judge_says_yes": 1,
    }


@pytest.mark.unit
def test_each_question_has_a_verdict_on_both_replies() -> None:
    lines = (HERE / "replies.jsonl").read_text(encoding="utf-8").splitlines()
    verdicts = [Verdict.model_validate_json(line) for line in lines]
    seen = {(v.person, v.turn, v.setup) for v in verdicts}
    assert len(seen) == len(verdicts) == 48
    assert {(p, t) for p, t, _ in seen} == {(p, t) for p, t, s in seen if s == "agent"}


@pytest.mark.unit
def test_an_objection_of_only_one_of_the_two_is_told_apart() -> None:
    said = [_said(n, "agent", helped=True) for n in (1, 2, 3, 4)]
    for reply, supported in zip(said, (True, True, False, False), strict=True):
        reply.supported = supported
    verdicts = [
        InTheSources(person="Ann", turn=turn, setup="agent", says=says, seconds=9)  # type: ignore[arg-type]
        for turn, says in ((1, "yes"), (2, "no"), (3, "no"), (4, "not sure"))
    ]
    out = sources(verdicts, said)
    assert (out["both_yes"], out["both_no"], out["not_sure"]) == (1, 1, 1)
    assert (out["only_the_person_objects"], out["only_the_judge_objects"]) == (1, 0)
    assert (out["agree"]["count"], out["agree"]["of"]) == (2, 3)


@pytest.mark.unit
def test_nothing_wrong_in_a_sample_still_leaves_room_and_one_mistake_ends_that_sum() -> None:
    fine = [
        TestQuestion(qid=str(n), says="right", seconds=9, document_was_cut_at_first=False)
        for n in range(30)
    ]
    out = questions(fine)
    assert out["right"]["count"] == 30 and 0.09 < out["could_still_be_wrong_at_most"] < 0.1
    fine[0].says = "wrong"
    assert questions(fine)["could_still_be_wrong_at_most"] is None


@pytest.mark.unit
def test_the_marks_in_the_questions_are_those_that_a_person_gave() -> None:
    """\"human\" stood there twice without a person behind it. Now it needs a verdict."""
    lines = (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    checked = {TestQuestion.model_validate_json(line).qid for line in lines}
    test = HERE.parent / "questions" / "test.jsonl"
    marked = {
        q["qid"]
        for q in map(json.loads, test.read_text(encoding="utf-8").splitlines())
        if q["reviewed_by"] == "human"
    }
    assert marked == checked and len(checked) == 30
