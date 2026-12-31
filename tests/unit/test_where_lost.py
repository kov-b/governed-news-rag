"""The first swap that helps names the step."""

import pytest
from evals.where_lost import count, step_at_fault


@pytest.mark.parametrize(
    ("right", "handed", "place", "helped", "step"),
    [
        (True, False, None, False, "right"),
        (False, True, 1, True, "reading"),
        (False, False, 2, True, "plan"),
        (False, False, 9, True, "ranking"),
        (False, False, None, True, "search"),
        (False, True, 1, False, "still_wrong_with_the_document"),
        (False, False, None, False, "still_wrong_with_the_document"),
    ],
)
def test_the_step_at_fault(
    right: bool, handed: bool, place: int | None, helped: bool, step: str
) -> None:
    said = step_at_fault(right=right, handed=handed, place=place, right_with_the_document=helped)
    assert said == step


def test_every_question_is_counted_once() -> None:
    steps = ["right", "plan", "search", "search"]
    counted = count([{"step": s, "declined": s != "right", "error": ""} for s in steps])
    assert counted["right"]["count"] == 1
    assert sum(counted["lost_at"].values()) + counted["right"]["count"] == counted["questions"] == 4
