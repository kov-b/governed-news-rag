"""Does the search still find a company's own documents when 500 companies share one table?

    docker run -d --name scale-postgres -p 5439:5432 ...     a database of its own (docs/SCALING.md)
    python -m evals.scale fill    --admin URL --copy-from URL --companies 500 --passages 250000
    python -m evals.scale measure --admin URL --reader URL

The passages are real ones with their real vectors: the public news as it is, and the companies'
documents copied to many companies, each vector moved a little at random. So every company has
documents much like everybody else's. That is the hard case: the nearest neighbours of a question
belong to others. What is measured is the app's own search, as the database role that the app has,
and beside it how the app searched before. Nothing here asks Claude.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import random
import re
import time
import uuid
from pathlib import Path
from typing import Any

import numpy as np
import psycopg
from pgvector.psycopg import register_vector, register_vector_async

from gdelt_intel.auth.context import RequestAuthContext, allowed_roles
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.retrieval.dense import dense_retrieve
from gdelt_intel.retrieval.sparse import fts_retrieve

RESULTS = Path(__file__).resolve().parent / "results"
SEED = 20261226
NEAR, ASKED = 0.35, 0.75  # how far a copy, and a question, lie from the passage they come from
BANDS = {"small": (0, 300), "medium": (300, 2000), "large": (2000, 10**9)}
NEWS, ALL = "idx_chunks_news_hnsw", "idx_all_for_comparison"

#: How the app searched until 26 December 2026: one index over everybody's passages.
ONE_INDEX = """
    SELECT chunk_id, tenant_id FROM chunks
    WHERE deleted_at IS NULL AND ((tenant_id = 'global_public' AND access_role = 'public')
       OR (tenant_id = %s AND access_role = ANY(%s)))
    ORDER BY embedding <=> %s::vector LIMIT %s
"""
Found = list[tuple[Any, str]]


async def one_index(
    db: Any, vector: Any, ctx: RequestAuthContext, k: int, ef: int = 160, far: int = 1
) -> Found:
    async with tenant_tx(db, ctx):
        await db.execute(f"SET LOCAL hnsw.ef_search = {ef}")
        await db.execute("SET LOCAL hnsw.iterative_scan = relaxed_order")
        await db.execute(f"SET LOCAL hnsw.max_scan_tuples = {20_000 * far}")
        await db.execute(f"SET LOCAL hnsw.scan_mem_multiplier = {far}")
        asked = (ctx.tenant_id, list(allowed_roles(ctx.role)), vector, k)
        return [(r[0], r[1]) for r in await (await db.execute(ONE_INDEX, asked)).fetchall()]


async def deeper(db: Any, vector: Any, ctx: RequestAuthContext, k: int) -> Found:
    """The same, told to look much further. Without it the comparison would be too easy."""
    return await one_index(db, vector, ctx, k, ef=400, far=10)


async def the_app(db: Any, vector: Any, ctx: RequestAuthContext, k: int) -> Found:
    found = await dense_retrieve(db, query_embedding=vector, auth_ctx=ctx, top_k=k, ef_search=160)
    return [(f.chunk_id, f.tenant_id) for f in found]


WAYS = {"one_index": one_index, "one_index_deeper": deeper, "the_app": the_app}


def moved(vectors: Any, by: float, rng: np.random.Generator) -> Any:
    noise = rng.normal(size=vectors.shape)
    noise *= by / np.linalg.norm(noise, axis=1, keepdims=True)
    out = vectors + noise
    return (out / np.linalg.norm(out, axis=1, keepdims=True)).astype(np.float32)


def sizes(companies: int, passages: int) -> list[int]:
    """A few large customers and many small ones, as everywhere."""
    weight = 1 / (np.arange(companies) + 3.0) ** 0.9
    return [max(20, int(n)) for n in weight / weight.sum() * passages]


def one(db: Any, sql: str, *values: Any) -> Any:
    return db.execute(sql, values).fetchone()


REAL = """
    SELECT tenant_id, access_role, event_date, country_iso2, source_type, title, text, token_count,
           embedding
    FROM chunks WHERE deleted_at IS NULL
"""
#: the columns of a passage and how each is written to the wire
WIRE = {
    "chunk_id": "uuid",
    "doc_id": "uuid",
    "tenant_id": "text",
    "access_role": "text",
    "event_date": "date",
    "country_iso2": "text",
    "source_type": "text",
    "title": "text",
    "text": "text",
    "token_count": "int4",
    "chunk_index": "int4",
    "embedding": "vector",
    "embed_model": "text",
}


def fill(args: argparse.Namespace) -> None:
    rng = np.random.default_rng(SEED)
    with psycopg.connect(args.copy_from) as source:
        register_vector(source)
        real = source.execute(REAL).fetchall()
    news = [r for r in real if r[0] == "global_public"]
    files = [r for r in real if r[4] == "tenant_doc"]
    of_files = np.stack([np.asarray(r[8].to_list(), dtype=np.float32) for r in files])
    of_news = np.stack([np.asarray(r[8].to_list(), dtype=np.float32) for r in news])
    with psycopg.connect(args.admin) as db:
        register_vector(db)
        if one(db, "SELECT count(*) FROM chunks") != (0,):
            raise SystemExit("this database isn't empty")
        # building an index once is much faster than keeping it up with every row
        [news_index] = one(db, "SELECT pg_get_indexdef(%s::regclass)", NEWS)
        db.execute(f"DROP INDEX {NEWS}")
        put(db, "global_public", news, of_news)
        for i, n in enumerate(sizes(args.companies, args.passages)):
            name = f"company_{i:04d}"
            db.execute(
                "INSERT INTO tenants (tenant_id, display_name) VALUES (%s, %s)", (name, name)
            )
            chosen = rng.integers(0, len(files), n)
            put(db, name, [files[k] for k in chosen], moved(of_files[chosen], NEAR, rng))
        db.commit()
        db.execute("SET maintenance_work_mem = '1GB'")
        everybody = f"CREATE INDEX {ALL} ON chunks USING hnsw (embedding vector_cosine_ops)"
        for name, statement in ((NEWS, news_index), (ALL, everybody)):
            began = time.perf_counter()
            db.execute(statement)
            db.commit()
            print(f"{name} built in {time.perf_counter() - began:.0f} s")
    with psycopg.connect(args.admin, autocommit=True) as db:
        db.execute("VACUUM ANALYZE chunks")


def put(db: Any, tenant: str, rows: list[Any], vectors: Any) -> None:
    """The passages of one company, ten to a document."""
    docs = [uuid.uuid4() for _ in range(0, len(rows), 10)]
    with db.cursor() as cur:
        columns = "doc_id, tenant_id, access_role, source_type, title, content_sha256"
        with cur.copy(f"COPY documents ({columns}) FROM STDIN") as c:
            for doc, r in zip(docs, rows[::10], strict=True):
                c.write_row((doc, tenant, r[1], r[4], r[5], doc.hex * 2))
        with cur.copy(f"COPY chunks ({', '.join(WIRE)}) FROM STDIN WITH (FORMAT BINARY)") as c:
            c.set_types(list(WIRE.values()))
            for i, (r, v) in enumerate(zip(rows, vectors, strict=True)):
                c.write_row((uuid.uuid4(), docs[i // 10], tenant, *r[1:8], i % 10, v, "scale"))


ONE_OF_ITS_OWN = """
    SELECT embedding FROM chunks WHERE tenant_id = %s ORDER BY md5(chunk_id::text || %s) LIMIT 1
"""


def questions(admin: Any, many: dict[str, int], each: int) -> list[tuple[str, str, Any]]:
    """A question lies near a passage of the company that asks it."""
    rng = np.random.default_rng(SEED + 1)
    asked = []
    for band, (low, high) in BANDS.items():
        names = sorted(t for t, n in many.items() if low <= n < high)
        for name in rng.choice(names, each):
            [near] = one(admin, ONE_OF_ITS_OWN, str(name), str(rng.integers(10**9)))
            asked.append((band, str(name), moved(np.array([near.to_list()]), ASKED, rng)[0]))
    return asked


async def ask(db: Any, band: str, name: str, vector: Any, k: int) -> list[dict[str, Any]]:
    """One question in every way, held against a look at every single passage."""
    ctx = RequestAuthContext(tenant_id=name, role="restricted", user_id="scale")
    async with tenant_tx(db, ctx):
        await db.execute("SET LOCAL enable_indexscan = off")
        best = await (
            await db.execute(ONE_INDEX, (name, list(allowed_roles(ctx.role)), vector, k))
        ).fetchall()
    truth, own = {c for c, _ in best}, {c for c, t in best if t == name}
    done = []
    for way in random.sample(list(WAYS), len(WAYS)):  # so that none always finds the pages warm
        began = time.perf_counter()
        found = await WAYS[way](db, vector, ctx, k)
        took = (time.perf_counter() - began) * 1000
        ids = {c for c, _ in found}
        done.append(
            {
                "way": way,
                "band": band,
                "ms": took,
                "returned": len(found),
                "recall": len(truth & ids) / len(truth),
                "own": len(own & ids) / len(own) if own else None,
                "foreign": sum(t not in (name, "global_public") for _, t in found),
            }
        )
    return done


#: may the planner use the word index before it checks who may read? (db/roles.sql says why it may)
MAY = "ALTER FUNCTION pg_catalog.ts_match_vq(tsvector, tsquery) {} LEAKPROOF"
SOME_TEXTS = """
    SELECT tenant_id, text FROM chunks WHERE tenant_id = ANY(%s) AND length(text) > 200
    ORDER BY md5(chunk_id::text) LIMIT %s
"""


async def by_words(
    admin: Any, reader: str, many: dict[str, int], each: int, k: int
) -> dict[str, Any]:
    """The other search, with and without that leave. It has to find the same in the same order."""
    names = random.Random(SEED).sample(sorted(many), 60)  # noqa: S311
    texts = admin.execute(SOME_TEXTS, (names, each)).fetchall()
    ms: dict[str, list[float]] = {"NOT": [], "": []}
    found: dict[str, list[list[uuid.UUID]]] = {"NOT": [], "": []}
    for leave in ms:
        admin.execute(MAY.format(leave))
        admin.commit()
        # a new connection: an old one keeps the plan that it made before
        async with await psycopg.AsyncConnection.connect(reader) as db:
            for tenant, text in texts:
                long_ones = re.findall(r"[A-Za-z]{5,}", text)
                words = random.Random(text).sample(long_ones, 3)  # noqa: S311
                ctx = RequestAuthContext(tenant_id=tenant, role="restricted", user_id="scale")
                began = time.perf_counter()
                question = f"What do we say about {' '.join(words)}?"
                hits = await fts_retrieve(db, query=question, auth_ctx=ctx, top_k=k)
                ms[leave].append((time.perf_counter() - began) * 1000)
                found[leave].append([h.chunk_id for h in hits])
    return {
        "questions": len(texts),
        "same_found": sum(a == b for a, b in zip(found["NOT"], found[""], strict=True)),
        "p50_ms_without_leave": round(sorted(ms["NOT"])[len(texts) // 2]),
        "p50_ms": round(sorted(ms[""])[len(texts) // 2]),
        "p95_ms_without_leave": round(sorted(ms["NOT"])[int(len(texts) * 0.95)]),
        "p95_ms": round(sorted(ms[""])[int(len(texts) * 0.95)]),
    }


def summed_up(r: list[dict[str, Any]], k: int) -> dict[str, Any]:
    ms, own = sorted(x["ms"] for x in r), [x["own"] for x in r if x["own"] is not None]
    return {
        "questions": len(r),
        "found": round(100 * sum(x["recall"] for x in r) / len(r), 1),
        "own_files_found": round(100 * sum(own) / len(own), 1) if own else None,
        "nothing_missing": sum(x["recall"] == 1 for x in r),
        "fewer_than_asked": sum(x["returned"] < k for x in r),
        "p50_ms": round(ms[len(ms) // 2]),
        "p95_ms": round(ms[int(len(ms) * 0.95)]),
        "of_other_companies": sum(x["foreign"] for x in r),
    }


async def measure(args: argparse.Namespace) -> None:
    with psycopg.connect(args.admin) as admin:
        register_vector(admin)
        counted = admin.execute("SELECT tenant_id, count(*) FROM chunks GROUP BY 1").fetchall()
        many = {t: n for t, n in counted if t != "global_public"}
        size = "SELECT pg_relation_size(%s::regclass) / 1048576"
        about: dict[str, Any] = {
            "companies": len(many),
            "passages_of_companies": sum(many.values()),
            "passages_of_news": sum(n for _, n in counted) - sum(many.values()),
            "largest_company": max(many.values()),
            "index_over_everything_mb": int(one(admin, size, ALL)[0]),
            "index_of_the_news_mb": int(one(admin, size, NEWS)[0]),
            "top_k": args.top_k,
            "seed": SEED,
        }
        asked = questions(admin, many, args.questions)
    results = []
    async with await psycopg.AsyncConnection.connect(args.reader) as db:
        await register_vector_async(db)
        for band, name, vector in asked:
            results += await ask(db, band, name, vector, args.top_k)
    with psycopg.connect(args.admin) as admin:
        about["by_words"] = await by_words(admin, args.reader, many, args.questions, args.top_k)
    ways = {
        way: {
            band: summed_up(
                [x for x in results if (x["way"], x["band"]) == (way, band)], args.top_k
            )
            for band in BANDS
        }
        for way in WAYS
    }
    stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H-%M-%SZ")
    out = RESULTS / f"scale__{len(many)}_companies__{stamp}.json"
    out.write_text(json.dumps(about | {"ways": ways}, indent=1) + "\n", encoding="utf-8")
    print(about["by_words"])
    for way, bands in ways.items():
        for band, r in bands.items():
            print(way, band, r)
    print(out)


def main() -> None:
    p = argparse.ArgumentParser(description="The search with many companies in one table")
    does = p.add_subparsers(dest="does", required=True)
    f = does.add_parser("fill")
    f.add_argument("--copy-from", required=True)
    f.add_argument("--companies", type=int, default=500)
    f.add_argument("--passages", type=int, default=250_000)
    m = does.add_parser("measure")
    m.add_argument("--reader", required=True)
    m.add_argument("--questions", type=int, default=60, help="for each size of company")
    m.add_argument("--top-k", type=int, default=20)
    for one in (f, m):
        one.add_argument("--admin", required=True)
    args = p.parse_args()
    if args.does == "fill":
        fill(args)
    else:
        asyncio.run(measure(args))


if __name__ == "__main__":
    main()
