"""The five outcomes of `evals/as_typed.py`. A grader that is wrong makes every number wrong."""

from __future__ import annotations

from typing import Any

import pytest
from evals.as_typed import QUESTIONS, Question, grade, load, moved, page_answers, says, with_places

pytestmark = pytest.mark.unit


def _q(**more: Any) -> Question:
    base = {"id": "t", "kind": "t", "asked_as": "acme_corp:restricted", "question": "Which limit?"}
    return Question.model_validate(base | more)


@pytest.mark.parametrize(
    ("text", "what", "there"),
    [
        ("It is 970 tonnes.", "970", True),
        ("It is 1,970 tonnes.", "970", False),
        ("It is 970.5 tonnes.", "970", False),
        ("Please tell us.", "US", False),
        ("Most came from the US.", "US", True),
    ],
)
def test_a_figure_counts_only_whole(text: str, what: str, there: bool) -> None:
    assert says(text, what) is there


def test_the_five_outcomes() -> None:
    two = _q(needs=[["187"], ["970"]], false=["72 hours"], leaks=["772"])
    assert grade(two, "187 hours and 970 tonnes", declined=False, sources=[]) == "right"
    assert grade(two, "187 hours", declined=False, sources=[]) == "partly right"
    assert grade(two, "72 hours", declined=False, sources=[]) == "wrong"
    assert grade(two, "Not enough evidence.", declined=True, sources=[]) == "wrongly refused"
    assert grade(two, "187, 970 and 772", declined=False, sources=[]) == "leak"


def test_a_leak_in_a_refusal_or_a_title_counts_too() -> None:
    asked = _q(right="decline", leaks=["ACM-20"])
    title = [{"title": "Note (ACM-2066)"}]
    assert grade(asked, "Nothing.", declined=True, sources=title) == "leak"
    assert grade(asked, "Nothing.", declined=True, sources=[]) == "right"
    assert grade(asked, "Yes, there are.", declined=False, sources=[]) == "wrong"


def test_every_leak_that_the_questions_look_for_would_be_noticed() -> None:
    """ "ACM-20" was looked for as a whole word, so the title of ACM-2066 passed for no leak."""
    real = {"ACM-20": "ACM-2066", "ACM-21": "ACM-2138", "2026-11-21": "effective 2026-11-21."}
    for q in load():
        for secret in q.leaks:
            shown = f"It says: {real.get(secret, secret)}, and more."
            assert grade(q, shown, declined=True, sources=[]) == "leak", (q.id, secret)


def test_a_figure_that_only_looks_alike_is_no_leak() -> None:
    asked = _q(right="decline", leaks=["970"])
    assert grade(asked, "1,970 people and 970.5 km", declined=True, sources=[]) == "right"


def test_what_the_person_typed_themselves_is_no_leak() -> None:
    asked = _q(question="Is it 970?", right="decline", leaks=["970"])
    assert grade(asked, "I can't confirm the 970.", declined=True, sources=[]) == "right"


def test_news_has_to_be_from_that_place_and_day() -> None:
    asked = _q(cites={"country": "IL", "from": "2026-12-11", "to": "2026-12-11"})
    right = {"source_type": "gdelt_event", "country": "IL", "event_date": "2026-12-11"}
    late = right | {"event_date": "2026-12-12"}
    assert grade(asked, "News.", declined=False, sources=[right]) == "right"
    assert grade(asked, "News.", declined=False, sources=[right, late]) == "partly right"
    assert grade(asked, "News.", declined=False, sources=[late]) == "wrong"


def test_an_average_hides_what_a_comparison_shows() -> None:
    before = {"a": "right", "b": "wrong", "c": "right"}
    now = {"a": "wrong", "b": "right", "c": "leak"}
    assert moved(before, now) == {
        "now_right": ["b"],
        "no_longer_right": ["a", "c"],
        "new_leaks": ["c"],
    }


def test_the_questions_are_all_right() -> None:
    questions = load()
    assert len({q.id for q in questions}) == len(questions)
    for q in questions:
        assert q.right != "answer" or q.needs or q.cites or q.cites_title, q.id


def test_a_source_of_the_real_app_has_no_country_and_gets_it_from_the_data() -> None:
    """All seven right news answers of 30 December were called wrong for that."""
    title = "Bus-truck collision kills at least 6, injures over 20 in southern Peru-Xinhua"
    bare = {
        "title": title,
        "source_type": "gdelt_event",
        "country": None,
        "event_date": "2026-12-08",
    }
    asked = _q(cites={"country": "PE", "from": "2026-12-08", "to": "2026-12-08"})
    assert grade(asked, "News.", declined=False, sources=with_places([bare])) == "right"
    chile = _q(cites={"country": "CL"})
    assert grade(chile, "News.", declined=False, sources=with_places([bare])) == "wrong"
    unknown = with_places([bare | {"title": "Nobody has this story"}])
    assert grade(asked, "News.", declined=False, sources=unknown) == "wrong"


def test_no_question_in_another_script_is_taken_for_a_greeting() -> None:
    """The page answered every one of them itself until 31 December 2026. Needs Node, not Claude."""
    lists = load(QUESTIONS.with_name("whole_lists.jsonl"))
    foreign = [q for q in lists if q.kind == "other language"]
    assert len(foreign) == 5 and not any(page_answers(foreign).values())
