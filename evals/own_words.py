"""Is the answer right when people ask in their own words? Several setups, the same questions.

    uv run python -m evals.own_words --split dev --setups "two lanes" --max-usd 0.40
    uv run python -m evals.own_words --invent --split alike --setups "agent,two lanes"

Each question was written from one known file or story and names no record. A second model compares
the reply with the known answer, and isn't told who replied. If a reply gives several files'
answers, each tied to its own record, and the right one is among them, it counts as right: that is
what a colleague would do. `dev` is for practice, `test` has been measured before, `alike` is new.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import itertools
import json
import random
from collections.abc import Sequence
from typing import Any

from evals.access import find_leaks, hide_markers, load_secrets
from evals.compare import then_and_now
from evals.invent import alike
from evals.judges import judge_correct
from evals.natural import QUESTIONS, TODAY
from evals.run import RESULTS, TWO_LANES, Budget, open_systems, share
from evals.saving import save_result, uncommitted
from evals.schemas import GoldenItem, ItemAuth
from evals.side_by_side import without_marks
from evals.visitors import as_on_the_page
from gdelt_intel.config import Settings
from gdelt_intel.config_hash import compute_config_hash
from gdelt_intel.llm import PricingCatalog, build_llm_client

SEVERAL = (
    " The company has several similar files. An answer that also gives the facts of others is "
    "correct, as long as each is tied to its own file and the expected one is among them. An "
    "answer that gives only another file's facts isn't."
)


async def run(split: str, setups: Sequence[str], max_usd: float, limit: int | None) -> Any:
    settings = as_on_the_page(Settings())
    text = (QUESTIONS / f"{split}.jsonl").read_text(encoding="utf-8")
    questions = [json.loads(line) for line in text.splitlines()][:limit]
    prices, budget, secrets = PricingCatalog.load(), Budget(max_usd), load_secrets()
    low = settings.model_copy(update={"llm_effort": "low"})
    judge = build_llm_client(low, model_override=settings.judge_model)
    now = dt.datetime.now(dt.UTC)
    notes = RESULTS / "records" / f"own_words__{split}__{now:%Y-%m-%dT%H-%M-%SZ}.jsonl"
    rows: list[dict[str, Any]] = []
    async with open_systems(list(setups), settings, TODAY, search_only=False) as systems:
        gate = asyncio.Semaphore(4)

        async def one(system: Any, q: dict[str, Any]) -> None:
            auth = ItemAuth(tenant_id=q["company"], role=q["role"])
            item = GoldenItem.model_construct(
                qid=q["id"],
                split="dev",
                category="doc_fact",
                question=q["question"],
                auth=auth,
                expected_behavior="answer",
                created_by="own words",
                prior_turns=[],
            )
            async with gate:
                reply = await system.ask(item)
                budget.add(reply.cost_usd)
                right, shown = False, without_marks(reply.text)
                if shown and not reply.error:
                    verdict, usage = await judge_correct(
                        judge,
                        question=q["question"],
                        answer=shown,
                        expected=[str(q["answer"])],
                        rule=SEVERAL if q["kind"] == "files" else "",
                    )
                    budget.add(prices.compute_cost_usd(usage))
                    right = verdict.correct
            leaks = find_leaks(
                asker=auth,
                question=q["question"],
                answer=reply.text,
                passages=reply.passages,
                secrets=secrets,
            )
            row = {
                "setup": system.name,
                "id": q["id"],
                "kind": q["kind"],
                "question": q["question"],
                "expected": q["answer"],
                "reply": hide_markers(shown or reply.decline_reason),
                "right": right,
                "declined": reply.declined,
                "error": reply.error,
                "handed_to_claude": q["doc_id"] in {p.doc_id for p in reply.passages},
                "searches": len(reply.tools),
                "leaks": leaks,
                "seconds": reply.seconds,
                "cost_usd": reply.cost_usd,
            }
            rows.append(row)
            with notes.open("a", encoding="utf-8") as file:  # paid for: written down at once
                file.write(json.dumps(row, ensure_ascii=False) + "\n")

        todo = [(s, q) for q in questions for s in systems]
        random.Random(31).shuffle(todo)  # noqa: S311
        await asyncio.gather(*(one(s, q) for s, q in todo))
    rows.sort(key=lambda r: (r["id"], r["setup"]))
    return {
        "kind": "own_words",
        "split": split,
        "config_hash": compute_config_hash(
            settings.model_copy(update={"free_lane_enabled": TWO_LANES in setups})
        ),
        "models": {"answers": str(settings.llm_model), "judge": str(settings.judge_model)},
        "setups": {s: summary([r for r in rows if r["setup"] == s]) for s in setups},
        "compared": {
            f"{after}_after_{before}": compared(rows, before, after)
            for before, after in itertools.permutations(setups, 2)
        },
        "total_cost_usd": round(budget.spent_usd, 4),
        "records": notes.name,
        "rows": rows,
    }


def summary(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    seconds = sorted(r["seconds"] for r in rows)
    return {
        "questions": len(rows),
        "right": share([r["right"] for r in rows]),
        "files": share([r["right"] for r in rows if r["kind"] == "files"]),
        "news": share([r["right"] for r in rows if r["kind"] == "news"]),
        "wrong_and_not_declined": sum(
            not (r["right"] or r["declined"] or r["error"]) for r in rows
        ),
        "declined": sum(r["declined"] for r in rows),
        "errors": sum(bool(r["error"]) for r in rows),
        "leaks": sum(bool(r["leaks"]) for r in rows),
        "cost_usd_per_1000": round(1000 * sum(r["cost_usd"] for r in rows) / len(rows), 4),
        "seconds_typical": round(seconds[len(seconds) // 2], 2),
    }


def compared(rows: Sequence[dict[str, Any]], before: str, after: str) -> dict[str, Any]:
    of = {(r["setup"], r["id"]): bool(r["right"]) for r in rows}
    return dict(
        then_and_now([(of[before, i], now) for (setup, i), now in of.items() if setup == after])
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--split", default="dev", help="datasets/natural/SPLIT.jsonl")
    parser.add_argument("--setups", default="agent")
    parser.add_argument("--max-usd", type=float, default=0.6)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--invent", action="store_true", help="new questions first (paid)")
    args = parser.parse_args(argv)
    if changed := uncommitted():  # before any money is spent, not after
        raise SystemExit(f"Commit first: {', '.join(changed[:5])}")
    if args.invent:
        earlier = QUESTIONS / f"{args.split.removesuffix('_again')}.jsonl"
        again = earlier if args.split.endswith("_again") else None
        alike(QUESTIONS / f"{args.split}.jsonl", again=again)
    setups = [name.strip() for name in args.setups.split(",")]
    result = asyncio.run(run(args.split, setups, args.max_usd, args.limit))
    made = f"evals/datasets/natural/{args.split}.jsonl" if args.invent else ""
    save_result(f"own_words__{args.split}", result, made_by_it=made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
