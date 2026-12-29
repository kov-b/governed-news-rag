"""What a person said about the replies of the fair test, beside what the AI judge had said.

    uv run python -m evals.by_a_person replies

The verdicts stand in `datasets/by_a_person/`. The project's owner gave them on a page that showed
both replies to a question side by side, without the names of the setups and without the judge's
verdict. "Not sure" is counted apart and decides nothing. No model is asked, so it costs nothing.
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
from evals.stats import exact_mcnemar_p

HERE = Path(__file__).parent / "datasets" / "by_a_person"
#: The run whose replies were shown.
FAIR_TEST = "side_by_side__2026-12-27T21-08-48Z"
SETUPS = ("agent", "tools+skill")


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
        "checked_by": "the project's owner, not an independent person",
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("what", choices=("replies",))
    parser.parse_args(argv)
    lines = (HERE / "replies.jsonl").read_text(encoding="utf-8").splitlines()
    run = json.loads((RESULTS / f"{FAIR_TEST}.json").read_text(encoding="utf-8"))
    said = [Said.model_validate(s) for s in run["said"]]
    save_result(
        "by_a_person__replies", replies([Verdict.model_validate_json(x) for x in lines], said)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
