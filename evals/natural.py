"""Does search find the right source when people ask in their own words?

    uv run python -m evals.natural --split dev     # to choose settings
    uv run python -m evals.natural --split test    # for the number in the documents

129 questions that name no record and no event number. An agent wrote each from one story or memo
of the public demo, without knowing how the search works. No model is asked and nothing is spent.
Each question counts as found only when that very story or memo comes up, although another one may
answer it too: the numbers are a lower bound.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from evals.run import on_database
from evals.stats import bootstrap_mean_ci, paired_bootstrap_delta_ci, wilson_ci
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.config_hash import get_git_sha
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.retrieval.dense import RetrievedChunk, dense_retrieve
from gdelt_intel.retrieval.hybrid import hybrid_retrieve
from gdelt_intel.retrieval.reranker import CrossEncoderReranker
from gdelt_intel.retrieval.sparse import fts_retrieve

QUESTIONS = Path("evals/datasets/natural")
RESULTS = Path("evals/results")
#: The day it is in the public demo, whose data the questions are about.
TODAY = dt.date(2026, 12, 13)
DEPTH = 20
#: How many of them the agent has ranked (`steps/rank.py`): that takes most of the processor's time.
RANKED = 12
#: The search model wants this before a question (not before a document).
PREFIX = "Represent this sentence for searching relevant passages: "


def place_of(doc_id: str, found: Sequence[RetrievedChunk]) -> int | None:
    """Which place the right source has among the documents found, 1 being the best."""
    documents = list(dict.fromkeys(str(chunk.doc_id) for chunk in found))
    return documents.index(doc_id) + 1 if doc_id in documents else None


def summary(places: Sequence[int | None]) -> dict[str, Any]:
    n = len(places)
    shares: dict[str, Any] = {"questions": n}
    for k in (1, 5, DEPTH):
        hits = sum(p is not None and p <= k for p in places)
        low, high = wilson_ci(hits, n)
        shares[f"found_in_first_{k}"] = {
            "count": hits,
            "share": round(hits / n, 4),
            "ci95": [round(low, 4), round(high, 4)],
        }
    reciprocal = [1 / p if p else 0.0 for p in places]
    shares["mrr"] = {"value": round(sum(reciprocal) / n, 4), "ci95": bootstrap_mean_ci(reciprocal)}
    return shares


class Searches:
    """The same question in five ways, each with the rights of the person who asks."""

    def __init__(self, cfg: Settings, pools: DatabasePools) -> None:
        self.pools = pools
        self.embedder = FastEmbedder(
            model_name=cfg.embedding_model,
            cache_dir=cfg.fastembed_cache_dir,
            dim=cfg.embedding_dim,
        )
        self.reranker = CrossEncoderReranker(
            model_name=cfg.reranker_model, cache_dir=cfg.fastembed_cache_dir
        )

    async def run(self, row: dict[str, Any]) -> dict[str, int | None]:
        question = str(row["question"])
        who = RequestAuthContext(tenant_id=row["company"], role=row["role"], user_id="natural")
        vector = (await self.embedder.embed_texts([PREFIX + question]))[0]
        async with self.pools.reader.connection() as conn:
            by_words = await fts_retrieve(conn, query=question, auth_ctx=who, top_k=DEPTH)
            by_meaning = await dense_retrieve(
                conn, query_embedding=vector, auth_ctx=who, top_k=DEPTH, ef_search=160
            )

            async def together(only: list[str] | None) -> list[RetrievedChunk]:
                hits, _ = await hybrid_retrieve(
                    conn,
                    query=question,
                    embedder=self.embedder,
                    auth_ctx=who,
                    top_k=DEPTH,
                    candidate_k=DEPTH,
                    query_prefix=PREFIX,
                    ef_search=160,
                    reference_date=TODAY,
                    source_types=only,
                )
                return hits

            both = await together(None)
            # In the app Claude reads the question first. If it takes it for one about the company's
            # own files, only these are searched. Here it is always right about that.
            files = await together(["tenant_doc"]) if row["kind"] == "files" else None
        ranked = await self.rank(question, both)
        found = {"words": by_words, "meaning": by_meaning, "both": both, "ranked": ranked}
        found["told_what_it_is_about"] = (
            ranked if files is None else await self.rank(question, files)
        )
        return {way: place_of(row["doc_id"], chunks) for way, chunks in found.items()}

    async def rank(self, question: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        head, tail = chunks[:RANKED], chunks[RANKED:]
        first, _ = await self.reranker.rerank(query=question, chunks=head, top_k=len(head) or 1)
        return [*first, *tail]


async def measure(split: str, database: str) -> dict[str, Any]:
    base = Settings()
    cfg = base.model_copy(update={"database_url": on_database(base.database_url, database)})
    text = (QUESTIONS / f"{split}.jsonl").read_text(encoding="utf-8")
    rows = [json.loads(line) for line in text.splitlines()]
    pools = DatabasePools(cfg)
    await pools.open()
    try:
        searches = Searches(cfg, pools)
        places = [await searches.run(row) for row in rows]
    finally:
        await pools.close()

    ways = list(places[0])
    groups = {"all": rows, **{k: [r for r in rows if r["kind"] == k] for k in ("news", "files")}}
    of = {row["id"]: found for row, found in zip(rows, places, strict=True)}
    first_five = {
        way: [float((of[r["id"]][way] or 99) <= 5) for r in rows] for way in ("both", "ranked")
    }
    gain, low, high = paired_bootstrap_delta_ci(first_five["both"], first_five["ranked"])
    return {
        "kind": "natural_questions",
        "split": split,
        "at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "git_sha": get_git_sha(),
        "database": database,
        "systems": {
            way: {name: summary([of[r["id"]][way] for r in g]) for name, g in groups.items()}
            for way in ways
        },
        "ranking_adds_to_first_5": {"share": round(gain, 4), "ci95": [low, high]},
        "rows": [{**{k: r[k] for k in ("id", "question")}, "places": of[r["id"]]} for r in rows],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", choices=("dev", "test"), required=True)
    parser.add_argument("--database", default="gdelt_rag_demo", help="with the demo's stories")
    args = parser.parse_args()
    result = asyncio.run(measure(args.split, args.database))
    at = result["at"][:19].replace(":", "-")
    path = RESULTS / f"natural__{args.split}__{at}Z.json"
    path.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for way, groups in result["systems"].items():
        line = [
            f"{name} {g['found_in_first_1']['share']:.0%} {g['found_in_first_5']['share']:.0%} "
            f"{g[f'found_in_first_{DEPTH}']['share']:.0%} mrr {g['mrr']['value']:.2f}"
            for name, g in groups.items()
        ]
        print(f"{way:8}", " | ".join(line))
    print("ranking adds to the first five:", result["ranking_adds_to_first_5"], "\n" + str(path))


if __name__ == "__main__":
    main()
