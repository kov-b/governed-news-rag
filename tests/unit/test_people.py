"""Questions that people write, the look for repeats, rounds, and the hand check. No model."""

from __future__ import annotations

from pathlib import Path

import pytest
from evals import handcheck, overlap, people
from evals.repeat import over_rounds
from evals.schemas import Record
from evals.side_by_side import Said

pytestmark = pytest.mark.unit
HEAD = "written_by,written_on,use,asked_as,kind,question,expected_answer,source_documents,notes\n"
GOOD = (
    "KB,2026-12-28,practice,acme_corp:analyst,own files,"
    "How long may a box wait?,72 hours,Yard rules,\n"
)


def _table(tmp_path: Path, *lines: str) -> Path:
    path = tmp_path / "questions.csv"
    path.write_text(HEAD + "".join(lines), encoding="utf-8-sig")  # as Excel writes it
    return path


def test_a_persons_question_becomes_one_for_the_evaluation(tmp_path: Path) -> None:
    trap = "KB,2026-12-28,test,beta_bank:public,not there,Who won the cup?,,,\n"
    lines = people.read(_table(tmp_path, GOOD, ",,,,,,,,\n", trap))
    assert len(lines) == 2
    (item,) = people.as_items(lines, "practice")
    assert (item.created_by, item.reviewed_by, item.split) == ("person:KB", "human", "dev")
    assert item.expected_claims == ["72 hours"] and item.notes == "Yard rules"
    (other,) = people.as_items(lines, "test")
    assert (other.expected_behavior, other.category) == ("abstain", "unanswerable")


@pytest.mark.parametrize(
    ("line", "why"),
    [
        (GOOD.replace("KB", "Claude"), "only questions that a person wrote"),
        (GOOD.replace("KB", ""), "written_by"),
        (GOOD.replace("72 hours", ""), "say how and from which source"),
        (GOOD.replace("acme_corp:analyst", "acme"), "asked_as"),
        (GOOD.replace("practice", "both"), "use"),
    ],
)
def test_what_is_wrong_is_said_with_its_line(tmp_path: Path, line: str, why: str) -> None:
    with pytest.raises(ValueError, match="line 2") as error:
        people.read(_table(tmp_path, line))
    assert why in str(error.value)


def test_the_questions_that_people_wrote_are_in_their_own_words() -> None:
    """The file may be empty. As soon as it isn't, it has to keep to this."""
    lines = people.read()
    assert overlap.flagged([(line.use, line.question) for line in lines]) == []


def test_repeats_are_found_in_three_ways() -> None:
    practice = [
        "What does ACM-2048 say of the port of Antwerp?",
        "Is there a strike in Kenya at the moment?",
    ]
    same = "What does BTB-2101 say of the port of Rotterdam?"
    near = "is there a strike in Kenya at this moment"
    new = "Can I send the trucks on Friday?"
    found = overlap.across(practice, [practice[0], same, near, new])
    assert found["word_for_word"]["count"] == 1
    assert found["same_sentence_other_names"]["count"] == 2
    assert found["nearly_the_same_words"]["count"] >= 2
    assert found["test_questions_with_a_record_number"]["count"] == 2
    lines = [("practice", practice[1]), ("test", near), ("test", new), ("test", practice[0])]
    wrong = overlap.flagged(lines)
    assert len(wrong) == 2 and "record number" in wrong[0] and "nearly the same" in wrong[1]


def _record(qid: str, right: bool, seconds: float = 2.0) -> Record:
    return Record(
        system="agent",
        qid=qid,
        category="doc_fact",
        tenant_id="acme_corp",
        role="analyst",
        declined=False,
        correct=right,
        seconds=seconds,
        cost_usd=0.001,
        steps_ms={"answer": 900, "search": 100},
    )


def test_three_rounds_of_one_question_are_not_three_questions() -> None:
    rounds = [
        [_record("a", True), _record("b", True)],
        [_record("a", True), _record("b", False)],
        [_record("a", True), _record("b", True, seconds=9.0)],
    ]
    out = over_rounds(rounds)
    assert (out["questions"], out["rounds"]) == (2, 3)
    assert out["right"]["each_round"] == [1.0, 0.5, 1.0]
    assert (out["right_every_time"], out["now_and_then"], out["never_right"]) == (1, 1, 0)
    assert out["right"]["ci95"][0] == pytest.approx(2 / 3, abs=0.01)
    assert out["steps_ms"]["answer"]["p50"] == 900 and out["cost_usd_per_1000"]["mean"] == 1.0


def _said(n: int, setup: str, supported: bool) -> Said:
    return Said(
        setup=setup,
        person="p",
        turn=n,
        question="q",
        reply="r [1]",
        declined=False,
        error="",
        supported=supported,
        cited=["c"],
        seconds=1,
        cost_usd=0,
    )


def test_the_hand_check_takes_from_both_and_gives_nothing_away() -> None:
    said = [_said(n, s, n % 5 > 0) for n in range(30) for s in ("agent", "tools+skill")]
    chosen = handcheck.pick(said, 20)
    assert len(chosen) == 20 and sum(not s.supported for s in chosen) == 10
    accepted = [s.setup for s in chosen if s.supported]
    assert accepted.count("agent") == accepted.count("tools+skill") == 5
    page = handcheck.PAGE.read_text(encoding="utf-8")
    assert not any(word in page for word in ("agent", "Skill", "supported", "http"))


def test_the_person_beside_the_judge() -> None:
    about = {"setup": "agent", "person": "p", "turn": 1}
    key = {
        "of_run": "x",
        "answers": {
            "a01": about | {"judge": True},
            "a02": about | {"judge": False},
            "a03": about | {"judge": False},
            "a04": about | {"judge": True},
        },
    }
    said = {"a01": "yes", "a02": "yes", "a03": "no", "a04": "unsure"}
    out = handcheck.both_said({k: {"verdict": v} for k, v in said.items()}, key)
    assert (out["both_yes"], out["both_no"], out["only_the_judge_objects"]) == (1, 1, 1)
    assert (out["not_sure"], out["agree"]["count"], out["agree"]["of"]) == (1, 2, 3)
