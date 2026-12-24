"""Judge the saved answers of a run again, after the judge was corrected. Nothing is asked twice.

    uv run python -m evals.judge_again test__2026-12-22T23-26-14Z --max-usd 3

After the final test it came out that the judge of "is every claim in the sources?" had not been
shown all that Claude was shown: who owns a document, its access level, its link. It called true
remarks about them unsupported, and the setups that talk more freely make more of them. So the
comparison was unfair to them and kind to this app. The answers stay as they were. Only this one
judgement is made again, for every setup, and both numbers are kept.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from evals.access import hide_markers
from evals.judges import JUDGE_PROMPT_VERSION, judge_supported
from evals.run import RESULTS, Budget, share
from evals.schemas import Record
from evals.stats import exact_mcnemar_p
from evals.systems import passage_reader
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.config_hash import get_git_sha
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.llm import LLMClient, PricingCatalog, build_llm_client

#: Plain search answered too few questions to be compared with the others.
COMPARED = ("agent", "tools", "tools+skill")


class Verdict(BaseModel):
    """What the judge said about one answer, then and now."""

    system: str
    qid: str
    before: bool
    now: bool
    unsupported_claims: list[str] = Field(default_factory=list)


class SecondLook(BaseModel):
    """One pass over the saved answers of a run, written once and never edited."""

    schema_version: str = "1.0"
    run_id: str
    created_at: str = Field(
        default_factory=lambda: dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    git_sha: str
    of_run: str
    models: dict[str, str]
    systems: dict[str, dict[str, Any]]
    #: The judge has no say about answers that rest on the counting tool, and each setup used it for
    #: other questions. Only questions judged for all of them can be compared.
    same_questions: dict[str, Any]
    total_cost_usd: float
    records_file: str


def compare(verdicts: Sequence[Verdict], names: Sequence[str] = COMPARED) -> dict[str, Any]:
    """The setups side by side, on the questions that the judge looked at for every one of them."""
    by: dict[str, dict[str, Verdict]] = defaultdict(dict)
    for v in verdicts:
        by[v.system][v.qid] = v
    qids = sorted(set.intersection(*(set(by[name]) for name in names)))
    if not qids:
        return {"questions": 0}
    app = [by[names[0]][q].now for q in qids]
    against: dict[str, Any] = {}
    for name in names[1:]:
        other = [by[name][q].now for q in qids]
        against[name] = {
            "only_the_app": sum(a and not b for a, b in zip(app, other, strict=True)),
            "only_the_other": sum(b and not a for a, b in zip(app, other, strict=True)),
            "mcnemar_p": exact_mcnemar_p(other, app),
        }
    return {
        "questions": len(qids),
        "before": {n: share([by[n][q].before for q in qids]) for n in names},
        "now": {n: share([by[n][q].now for q in qids]) for n in names},
        "app_against": against,
    }


async def look_again(
    records: Sequence[Record], *, judge: LLMClient, pools: DatabasePools, budget: Budget
) -> list[Verdict]:
    """Judge every answer that was judged before, on the same sources with all that is known."""
    read = passage_reader(pools)
    prices = PricingCatalog.load()
    gate = asyncio.Semaphore(8)

    async def one(record: Record) -> Verdict:
        asker = RequestAuthContext(
            tenant_id=record.tenant_id, role=record.role, user_id="second-look"
        )
        async with gate:
            passages = await read([{"chunk_id": c} for c in dict.fromkeys(record.cited)], asker)
            verdict, usage = await judge_supported(
                judge,
                question=questions[record.qid],
                answer=record.answer,
                passages=[f"{p.about}\n{p.text}".strip() for p in passages],
            )
        budget.add(prices.compute_cost_usd(usage))
        return Verdict(
            system=record.system,
            qid=record.qid,
            before=bool(record.supported),
            now=verdict.supported,
            unsupported_claims=[hide_markers(c) for c in verdict.unsupported_claims],
        )

    questions = _questions()
    return await asyncio.gather(*(one(r) for r in records if r.supported is not None))


def _questions() -> dict[str, str]:
    from evals.run import QUESTIONS
    from evals.schemas import load_items

    return {
        item.qid: item.question
        for split in ("dev", "test")
        for item in load_items(QUESTIONS / f"{split}.jsonl")
    }


async def _run(args: argparse.Namespace) -> tuple[SecondLook, list[Verdict]]:
    settings = Settings()
    path = args.results / "records" / f"{args.run}.jsonl"
    records = [
        Record.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines()
    ]
    careful_enough = settings.model_copy(update={"llm_effort": "low"})
    judge = build_llm_client(careful_enough, model_override=settings.judge_model)
    budget = Budget(args.max_usd)
    pools = DatabasePools(settings.model_copy(update={"database_url": settings.eval_database_url}))
    await pools.open()
    try:
        verdicts = await look_again(records, judge=judge, pools=pools, budget=budget)
    finally:
        await pools.close()
    by: dict[str, list[Verdict]] = defaultdict(list)
    for v in verdicts:
        by[v.system].append(v)
    stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H-%M-%SZ")
    run_id = f"support__{args.run.split('__')[0]}__{stamp}"
    look = SecondLook(
        run_id=run_id,
        git_sha=get_git_sha(),
        of_run=args.run,
        models={"judge": str(settings.judge_model), "judge_prompts": JUDGE_PROMPT_VERSION},
        systems={
            name: {"before": share([v.before for v in vs]), "now": share([v.now for v in vs])}
            for name, vs in by.items()
        },
        same_questions=compare(verdicts),
        total_cost_usd=round(budget.spent_usd, 4),
        records_file=f"evals/results/records/{run_id}.jsonl",
    )
    return look, verdicts


def as_table(look: SecondLook) -> str:
    """Then and now, for the terminal and the GitHub run page."""

    def cell(c: dict[str, Any]) -> str:
        return f"{c['share']:.0%} ({c['count']}/{c['of']})"

    same = look.same_questions
    lines = [f"**{look.of_run}**, every claim in the sources, {look.models}", ""]
    lines += ["| Setup | Judge before | Judge now |", "|---|---:|---:|"]
    lines += [f"| {n} | {cell(s['before'])} | {cell(s['now'])} |" for n, s in look.systems.items()]
    if same["questions"]:
        lines += ["", f"On the same {same['questions']} questions:", ""]
        lines += ["| Setup | Judge before | Judge now |", "|---|---:|---:|"]
        lines += [
            f"| {n} | {cell(same['before'][n])} | {cell(c)} |" for n, c in same["now"].items()
        ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("run", help="such as test__2026-12-22T23-26-14Z")
    parser.add_argument("--max-usd", type=float, default=3.0, help="stop above this")
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--summary", type=Path, default=None, help="also append the table here")
    args = parser.parse_args(argv)
    if not Settings().judge_model:
        parser.error("set JUDGE_MODEL")
    split = args.run.split("__")[0]
    if split == "test" and (done := sorted(args.results.glob("support__test__*.json"))):
        parser.error(f"the final test already had its second look: {done[0]}")
    look, verdicts = asyncio.run(_run(args))
    (args.results / "records" / f"{look.run_id}.jsonl").write_text(
        "".join(v.model_dump_json() + "\n" for v in verdicts), encoding="utf-8"
    )
    (args.results / f"{look.run_id}.json").write_text(
        look.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    table = as_table(look)
    print(f"\n{table}\n\nUS${look.total_cost_usd}", file=sys.stdout)
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as out:
            out.write(table + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
