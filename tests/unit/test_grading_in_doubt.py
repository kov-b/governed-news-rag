"""An answer that has the right figure in it isn't always right. The audit of 31 December 2026 made
up three kinds of wrong answers, and the grader passed each one every time."""

from __future__ import annotations

from pathlib import Path

import pytest
from evals.grading import grade_exactly
from evals.schemas import GoldenItem, load_items

ITEMS = load_items(Path("evals/datasets/questions/test.jsonl"))
NUMBERS = [i for i in ITEMS if i.gold_answer and i.gold_answer.value_type == "number"]
NAMES = [i for i in ITEMS if i.gold_answer and i.gold_answer.value_type == "entity"]
DATES = [i for i in ITEMS if i.gold_answer and i.gold_answer.value_type == "date"]


def value(item: GoldenItem) -> str:
    assert item.gold_answer
    return f"{item.gold_answer.value} {item.gold_answer.unit}".strip()


@pytest.mark.parametrize(
    "wrong",
    [
        "The record does not set a ceiling of {}.",
        "It isn't {}.",
        "Control record ZZZ-9999 says {}.",
        "Cluster cls_0000000000000000 had {}.",
        "On 1 January 1999 it was {}.",
    ],
)
def test_the_right_figure_in_a_wrong_sentence_goes_to_the_judge(wrong: str) -> None:
    assert len(NUMBERS) > 90
    assert {grade_exactly(i, wrong.format(value(i))) for i in NUMBERS} == {None}


def test_the_same_for_a_name_and_a_date() -> None:
    assert {grade_exactly(i, f"It is not {value(i)}.") for i in NAMES} <= {None, False}
    assert {grade_exactly(i, f"It didn't happen on {value(i)}.") for i in DATES} == {None}
    assert {
        grade_exactly(i, f"Cluster cls_0000000000000000 was on {value(i)}.") for i in DATES
    } == {None}


def test_a_doubtful_sentence_beside_a_clear_one_changes_nothing() -> None:
    item = NUMBERS[0]
    clear = f"The value is {value(item)}."
    assert grade_exactly(item, clear) is True
    assert grade_exactly(item, f"{clear} The source does not call {value(item)} final.") is True


def test_every_answer_of_the_final_test_that_was_right_stays_right() -> None:
    from evals.audit.to_exam import answers

    items = {i.qid: i for i in ITEMS}
    passed = [r for r, _ in answers() if r.graded_by == "code" and r.correct]
    # lists of events are graded by the passages they cite, which the records name but don't quote
    passed = [r for r in passed if r.category != "timeline"]
    assert len(passed) > 150
    assert [r.qid for r in passed if grade_exactly(items[r.qid], r.answer) is not True] == []
