"""A person's verdicts beside the judge's."""

from __future__ import annotations

import pytest
from evals.by_a_person import HERE, Verdict, replies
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
