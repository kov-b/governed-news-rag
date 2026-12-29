"""The same questions several times, because one good round can be luck. Calls Claude: paid.

    uv run python -m evals.repeat --systems agent,tools+skill --rounds 3 --max-usd 1.5

For each setup: the mean, the spread between the rounds, a 95% range over the questions, seconds
(typical and slowest twentieth), what 1,000 questions cost, and where the time goes. Never with the
final test, which runs once for each model.

    uv run python -m evals.repeat --questions people --use test --max-usd 0.6

asks the questions that a person wrote, on the data of the public demo, where they were written.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from evals import people
from evals.metrics import percentile_linear
from evals.run import QUESTIONS, RESULTS, SNAPSHOT, evaluate, per_step
from evals.saving import save_result, uncommitted
from evals.schemas import ANSWERABLE, SHOULD_DECLINE, Record
from evals.stats import bootstrap_mean_ci
from gdelt_intel.config import Settings


def _right(record: Record) -> bool | None:
    """Right, for a question with an answer, or an honest no where there is none."""
    if record.category in ANSWERABLE:
        return bool(record.correct)
    if record.category in SHOULD_DECLINE:
        return bool(record.declined)
    return None


def over_rounds(rounds: Sequence[Sequence[Record]]) -> dict[str, Any]:
    """One setup over several rounds. A question counts as often as it was asked, and the range is
    drawn over questions, since three answers to one question aren't three questions."""
    each = [[r for r in map(_right, one) if r is not None] for one in rounds]
    shares = [statistics.fmean(one) for one in each if one]
    of_question: dict[str, list[float]] = defaultdict(list)
    for record in (r for one in rounds for r in one):
        if (right := _right(record)) is not None:
            of_question[record.qid].append(float(right))
    means = [statistics.fmean(v) for v in of_question.values()]
    everything = [r for one in rounds for r in one]
    seconds = [r.seconds for r in everything]
    costs = [1000 * statistics.fmean(r.cost_usd for r in one) for one in rounds if one]
    return {
        "rounds": len(rounds),
        "questions": len(of_question),
        "right": {
            "mean": round(statistics.fmean(shares), 4),
            "each_round": [round(s, 4) for s in shares],
            "lowest": round(min(shares), 4),
            "highest": round(max(shares), 4),
            "standard_deviation": round(statistics.stdev(shares), 4) if len(shares) > 1 else None,
            "ci95": list(bootstrap_mean_ci(means)),
        },
        "right_every_time": sum(m == 1.0 for m in means),
        "never_right": sum(m == 0.0 for m in means),
        "now_and_then": sum(0.0 < m < 1.0 for m in means),
        "errors": sum(bool(r.error) for r in everything),
        "leaks": sum(bool(r.leaks) for r in everything),
        "seconds": {
            "p50": round(percentile_linear(seconds, 0.5), 2),
            "p95": round(percentile_linear(seconds, 0.95), 2),
        },
        "steps_ms": per_step(everything),
        "cost_usd_per_1000": {
            "mean": round(statistics.fmean(costs), 4),
            "lowest": round(min(costs), 4),
            "highest": round(max(costs), 4),
        },
    }


async def ask(args: argparse.Namespace, questions: Path) -> tuple[list[list[Record]], float]:
    rounds: list[list[Record]] = []
    spent = 0.0
    for n in range(args.rounds):
        one = argparse.Namespace(
            split="dev",
            systems=args.systems.split(","),
            search_only=False,
            limit=args.limit,
            only=args.only.split(",") if args.only else None,
            cheap=True,
            resume=None,
            parallel=4,
            max_usd=args.max_usd - spent,
            questions=questions,
            snapshot=SNAPSHOT,
            results=RESULTS,
            judge=Settings().judge_model,
            summary=None,
        )
        report, records = await evaluate(one)
        spent += report.total_cost_usd
        rounds.append(records)
        # paid for, so it is in the log at once, should a later round break
        print(f"round {n + 1}: ${spent:.4f} so far, {report.systems.keys()}", flush=True)
    return rounds, spent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--systems", default="agent,tools+skill")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--questions", choices=("practice", "people"), default="practice")
    parser.add_argument("--use", choices=("practice", "test"), default="practice")
    parser.add_argument("--only", default="", help="only these kinds of question")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--max-usd", type=float, default=1.0)
    args = parser.parse_args(argv)
    if changed := uncommitted():  # before any money is spent, not after
        raise SystemExit(f"Commit first: {', '.join(changed[:5])}")
    with TemporaryDirectory() as folder:
        source = QUESTIONS
        if args.questions == "people":
            source = Path(folder)
            items = people.as_items(people.read(), args.use)
            if not items:
                raise SystemExit(f"Nobody has written {args.use} questions yet: {people.PEOPLE}")
            # they were written while reading the public demo, so that is the data they are about
            os.environ["EVAL_DATABASE_URL"] = Settings().database_url.get_secret_value()
            text = "".join(i.model_dump_json() + "\n" for i in items)
            (source / "dev.jsonl").write_text(text, encoding="utf-8")
        rounds, spent = asyncio.run(ask(args, source))
    names = list(dict.fromkeys(r.system for one in rounds for r in one))
    save_result(
        "repeat__dev" if args.questions == "practice" else "repeat__people",
        {
            "answered_by": str(Settings().llm_model),
            "data": "the evaluation"
            if args.questions == "practice"
            else "the public demo",
            "use": args.use,
            "only": args.only,
            "limit": args.limit,
            "setups": {
                n: over_rounds([[r for r in one if r.system == n] for one in rounds]) for n in names
            },
            "total_cost_usd": round(spent, 4),
            "records": [[json.loads(r.model_dump_json()) for r in one] for one in rounds],
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
