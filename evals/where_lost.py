"""An answer is wrong. At which step was it lost?

    uv run python -m evals.where_lost --split dev --max-usd 0.6

Guessing at causes is how a week goes into the wrong step. So nothing is asked for an opinion here:
one part after the other is swapped for one that can't be at fault, until the answer turns right.
The first swap that helps names the step.

129 questions in people's own words, each written from one known document (`datasets/natural`):

1. The app is asked as it is, and a second model compares its answer with the known one.
2. If it isn't right: was the document among the passages that Claude was given? Would the same
   search have had it without the plan's filters, and at which place?
3. Claude is asked again with that document in hand, and nothing else changed. If it is right now,
   the step before was at fault. If it is still wrong, it is the reading or the question.

Every document exists and may be read by whoever asks, so "missing" and "not allowed" can't occur
here. For a customer's own files these two come first.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import uuid
from collections import Counter
from collections.abc import Sequence
from typing import Any

import psycopg

from evals.access import hide_markers
from evals.judges import judge_correct
from evals.natural import DEPTH, PREFIX, QUESTIONS, TODAY, place_of
from evals.planner import PlannerAndReader
from evals.run import RESULTS, Budget, open_systems, share
from evals.saving import save_result, uncommitted
from evals.schemas import GoldenItem, ItemAuth, Reply
from evals.systems import Agent, as_user
from evals.visitors import as_on_the_page
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.llm import PricingCatalog, build_llm_client
from gdelt_intel.retrieval.hybrid import hybrid_retrieve

STEPS = ("right", "plan", "ranking", "search", "reading", "still_wrong_with_the_document")


def step_at_fault(
    *, right: bool, handed: bool, place: int | None, right_with_the_document: bool
) -> str:
    """Which swap turned the answer right. The order is the order of the steps, backwards."""
    if right:
        return "right"
    if not right_with_the_document:
        return "still_wrong_with_the_document"
    if handed:
        return "reading"  # it was there, among others, and wasn't used
    if place is None:
        return "search"  # not even without a filter among the first twenty
    return "ranking" if place > 5 else "plan"


async def passages_of(
    conn: psycopg.AsyncConnection[Any], doc_id: str, who: RequestAuthContext
) -> list[dict[str, Any]]:
    """The whole document, read with the rights of the person who asks."""
    async with tenant_tx(conn, who), conn.cursor() as cur:
        await cur.execute(
            "SELECT chunk_id::text, title, text, event_date::text, TRIM(country_iso2), source_type "
            "FROM chunks WHERE doc_id = %s AND deleted_at IS NULL ORDER BY chunk_index",
            (uuid.UUID(doc_id),),
        )
        names = ("source_id", "title", "snippet", "event_date", "country", "source_type")
        return [dict(zip(names, row, strict=True)) for row in await cur.fetchall()]


async def run(split: str, max_usd: float, limit: int | None) -> dict[str, Any]:
    settings = as_on_the_page(Settings())
    cfg = settings.model_copy(update={"database_url": settings.eval_database_url})
    text = (QUESTIONS / f"{split}.jsonl").read_text(encoding="utf-8")
    questions = [json.loads(line) for line in text.splitlines()][:limit]
    prices, budget = PricingCatalog.load(), Budget(max_usd)
    low = settings.model_copy(update={"llm_effort": "low"})
    judge = build_llm_client(low, model_override=settings.judge_model)
    embedder = FastEmbedder(
        model_name=cfg.embedding_model, cache_dir=cfg.fastembed_cache_dir, dim=cfg.embedding_dim
    )
    pools = DatabasePools(cfg)
    await pools.open()
    now = dt.datetime.now(dt.UTC)
    notes = RESULTS / "records" / f"where_lost__{split}__{now:%Y-%m-%dT%H-%M-%SZ}.jsonl"
    rows: list[dict[str, Any]] = []
    try:
        async with open_systems(
            ["agent", "planner"], settings, TODAY, search_only=False
        ) as systems:
            app = next(s for s in systems if isinstance(s, Agent))
            reader = next(s for s in systems if isinstance(s, PlannerAndReader))
            gate = asyncio.Semaphore(4)

            async def is_right(q: dict[str, Any], reply: Reply) -> bool:
                if reply.declined or reply.error or not reply.text:
                    return False
                verdict, usage = await judge_correct(
                    judge, question=q["question"], answer=reply.text, expected=[str(q["answer"])]
                )
                budget.add(prices.compute_cost_usd(usage))
                return verdict.correct

            async def one(q: dict[str, Any]) -> None:
                item = GoldenItem.model_construct(
                    qid=q["id"],
                    split="dev",
                    category="doc_fact",
                    question=q["question"],
                    auth=ItemAuth(tenant_id=q["company"], role=q["role"]),
                    expected_behavior="answer",
                    created_by="natural",
                    prior_turns=[],
                )
                who = as_user(item.auth, item.qid)
                async with gate:
                    reply = await app.ask(item)
                    budget.add(reply.cost_usd)
                    right = await is_right(q, reply)
                    handed = q["doc_id"] in {p.doc_id for p in reply.passages}
                    place, with_it = None, Reply()
                    if not right:
                        async with pools.reader.connection() as conn:
                            found, _ = await hybrid_retrieve(
                                conn,
                                query=q["question"],
                                embedder=embedder,
                                auth_ctx=who,
                                top_k=DEPTH,
                                candidate_k=DEPTH,
                                query_prefix=PREFIX,
                                ef_search=160,
                                use_query_parser=False,
                                reference_date=TODAY,
                            )
                            document = await passages_of(conn, q["doc_id"], who)
                        place = place_of(q["doc_id"], found)
                        answer = await reader.read(item, with_it, [{"items": document}])
                        budget.add(with_it.cost_usd)
                        if answer and answer.answered:
                            with_it.text = answer.answer
                    saved = not right and await is_right(q, with_it)
                row = {
                    "id": q["id"],
                    "kind": q["kind"],
                    "question": q["question"],
                    "expected": q["answer"],
                    "reply": hide_markers(reply.text or reply.decline_reason),
                    "declined": reply.declined,
                    "error": reply.error,
                    "handed_to_claude": handed,
                    "place_without_filters": place,
                    "with_the_document": hide_markers(with_it.text),
                    "step": step_at_fault(
                        right=right, handed=handed, place=place, right_with_the_document=saved
                    ),
                }
                rows.append(row)
                with notes.open("a", encoding="utf-8") as file:  # paid for: written down at once
                    file.write(json.dumps(row, ensure_ascii=False) + "\n")

            await asyncio.gather(*(one(q) for q in questions))
    finally:
        await pools.close()
    rows.sort(key=lambda r: r["id"])
    return {
        "kind": "where_lost",
        "split": split,
        "models": {"answers": str(settings.llm_model), "judge": str(settings.judge_model)},
        "all": count(rows),
        "news": count([r for r in rows if r["kind"] == "news"]),
        "files": count([r for r in rows if r["kind"] == "files"]),
        "total_cost_usd": round(budget.spent_usd, 4),
        "records": notes.name,
        "rows": rows,
    }


def count(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    steps = Counter(r["step"] for r in rows)
    return {
        "questions": len(rows),
        "right": share([r["step"] == "right" for r in rows]),
        "lost_at": {s: steps[s] for s in STEPS if s != "right"},
        "declined": sum(r["declined"] for r in rows),
        "errors": sum(bool(r["error"]) for r in rows),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--max-usd", type=float, default=0.6)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args(argv)
    if changed := uncommitted():  # before any money is spent, not after
        raise SystemExit(f"Commit first: {', '.join(changed[:5])}")
    save_result(f"where_lost__{args.split}", asyncio.run(run(args.split, args.max_usd, args.limit)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
