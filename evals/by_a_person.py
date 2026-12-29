"""What a person said, beside what the AI judge had said.

    uv run python -m evals.by_a_person replies      # did a reply of the fair test help?
    uv run python -m evals.by_a_person sources      # does all of a reply stand in its sources?
    uv run python -m evals.by_a_person questions    # are the questions of the final test right?

The verdicts stand in `datasets/by_a_person/`. The project's owner gave them on a page that showed
neither the names of the setups nor the judge's verdict. "Not sure" is counted apart and decides
nothing. No model is asked, so it costs nothing.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from evals.run import RESULTS, share
from evals.saving import save_result
from evals.side_by_side import Said
from evals.stats import exact_mcnemar_p, zero_event_upper_bound

HERE = Path(__file__).parent / "datasets" / "by_a_person"
#: The run whose replies were shown.
FAIR_TEST = "side_by_side__2026-12-27T21-08-48Z"
SETUPS = ("agent", "tools+skill")
OWNER = "the project's owner, not an independent person"


class Verdict(BaseModel):
    """Did this reply help? The seconds are those for both replies to the question."""

    person: str
    turn: int
    setup: str
    shown_as: Literal["A", "B"]
    says: Literal["yes", "no", "not sure"]
    seconds_for_both: int


def _against_each_other(yes: dict[tuple[str, int], dict[str, bool]]) -> dict[str, Any]:
    """Only questions where both replies have a verdict."""
    pairs = [(v["agent"], v["tools+skill"]) for v in yes.values() if len(v) == len(SETUPS)]
    app, free = pairs.count((True, False)), pairs.count((False, True))
    return {
        "questions": len(pairs),
        "only_the_app_helped": app,
        "only_the_tools_helped": free,
        "mcnemar_p": exact_mcnemar_p([a for a, _ in pairs], [f for _, f in pairs]),
    }


def replies(verdicts: Sequence[Verdict], said: Sequence[Said]) -> dict[str, Any]:
    """How often each setup helped, by the person and by the judge, and how often they agree."""
    of = {(s.person, s.turn, s.setup): s for s in said}
    both = [(v, of[v.person, v.turn, v.setup]) for v in verdicts]
    sure = [(v, s) for v, s in both if v.says != "not sure"]
    by_person: dict[tuple[str, int], dict[str, bool]] = {}
    by_judge: dict[tuple[str, int], dict[str, bool]] = {}
    for v, s in both:
        by_judge.setdefault((v.person, v.turn), {})[v.setup] = s.helped
        if v.says != "not sure":
            by_person.setdefault((v.person, v.turn), {})[v.setup] = v.says == "yes"

    def count(judge: bool, person: str, rows: Sequence[tuple[Verdict, Said]] = sure) -> int:
        return sum(s.helped is judge and v.says == person for v, s in rows)

    nothing_found = [(v, s) for v, s in sure if s.declined]
    return {
        "of_run": FAIR_TEST,
        "checked_by": OWNER,
        "questions": len(by_judge),
        "replies": len(both),
        "minutes": round(sum(v.seconds_for_both for v in verdicts if v.shown_as == "A") / 60),
        "not_sure": len(both) - len(sure),
        "setups": {
            name: {
                "helped_says_the_person": share(
                    [v.says == "yes" for v, _ in sure if v.setup == name]
                ),
                "not_sure": sum(v.setup == name and v.says == "not sure" for v, _ in both),
                "helped_says_the_judge": share([s.helped for v, s in both if v.setup == name]),
            }
            for name in SETUPS
        },
        "person_question_by_question": _against_each_other(by_person),
        "judge_question_by_question": _against_each_other(by_judge),
        "agree": share([s.helped is (v.says == "yes") for v, s in sure]),
        "both_yes": count(True, "yes"),
        "both_no": count(False, "no"),
        "only_the_judge_says_yes": count(True, "no"),
        "only_the_person_says_yes": count(False, "yes"),
        "replies_that_found_nothing": {
            "replies": len(nothing_found),
            "helped_says_the_person": sum(v.says == "yes" for v, _ in nothing_found),
            "helped_says_the_judge": sum(s.helped for _, s in nothing_found),
            "only_the_judge_says_yes": count(True, "no", nothing_found),
        },
        "rows": [
            {**v.model_dump(), "judge_says_helped": s.helped, "found_nothing": s.declined}
            for v, s in both
        ],
    }


class InTheSources(BaseModel):
    """Does everything in this reply stand in the sources it names?"""

    person: str
    turn: int
    setup: str
    says: Literal["yes", "no", "not sure"]
    seconds: int


def sources(verdicts: Sequence[InTheSources], said: Sequence[Said]) -> dict[str, Any]:
    """Whether the person objects to the same replies as the judge."""
    of = {(s.person, s.turn, s.setup): s for s in said}
    both = [(v, bool(of[v.person, v.turn, v.setup].supported)) for v in verdicts]
    sure = [(v, judge) for v, judge in both if v.says != "not sure"]

    def count(judge: bool, person: str) -> int:
        return sum(j is judge and v.says == person for v, j in sure)

    return {
        "of_run": FAIR_TEST,
        "checked_by": OWNER,
        "drawn_from": "replies that name at most four sources, eight of each setup at random",
        "replies": len(both),
        "not_sure": len(both) - len(sure),
        "agree": share([j is (v.says == "yes") for v, j in sure]),
        "both_yes": count(True, "yes"),
        "both_no": count(False, "no"),
        "only_the_judge_objects": count(False, "yes"),
        "only_the_person_objects": count(True, "no"),
        "all_in_the_sources_says_the_person": {
            name: share([v.says == "yes" for v, _ in sure if v.setup == name]) for name in SETUPS
        },
        "rows": [{**v.model_dump(), "judge_says_yes": j} for v, j in both],
    }


class TestQuestion(BaseModel):
    """Is this question of the final test clear, and is its expected answer right?"""

    __test__ = False  # it isn't one of pytest's

    qid: str
    says: Literal["right", "wrong", "unclear"]
    seconds: int
    #: The page had lost the end of some documents. Those questions were shown a second time.
    document_was_cut_at_first: bool
    said_then: Literal["right", "wrong", "unclear", ""] = ""


def questions(verdicts: Sequence[TestQuestion]) -> dict[str, Any]:
    """How many are right, and how many of the others could still be wrong."""
    right = [v.says == "right" for v in verdicts]
    cut = [v for v in verdicts if v.document_was_cut_at_first]
    return {
        "checked_by": OWNER,
        "drawn_from": "the 256 test questions that ask for no count and no list, at random",
        "right": share(right),
        "wrong_or_unclear": len(right) - sum(right),
        "could_still_be_wrong_at_most": round(zero_event_upper_bound(len(right)), 3)
        if all(right)
        else None,
        "shown_twice_because_the_page_had_cut_their_document": len(cut),
        "of_these_marked_right_while_the_answer_was_missing": sum(
            v.said_then == "right" for v in cut
        ),
        "rows": [v.model_dump() for v in verdicts],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("what", choices=("replies", "sources", "questions"))
    what = parser.parse_args(argv).what
    lines = (HERE / f"{what}.jsonl").read_text(encoding="utf-8").splitlines()
    if what == "questions":
        checked = questions([TestQuestion.model_validate_json(x) for x in lines])
        save_result("by_a_person__questions", checked)
        return 0
    run = json.loads((RESULTS / f"{FAIR_TEST}.json").read_text(encoding="utf-8"))
    said = [Said.model_validate(s) for s in run["said"]]
    if what == "sources":
        result = sources([InTheSources.model_validate_json(x) for x in lines], said)
    else:
        result = replies([Verdict.model_validate_json(x) for x in lines], said)
    save_result(f"by_a_person__{what}", result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
