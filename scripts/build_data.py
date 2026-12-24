"""Load the news events and the company documents into PostgreSQL.

    uv run python -m scripts.build_data --demo      # what the demo knows, less than a minute
    uv run python -m scripts.build_data --sample    # a small slice for the automatic checks
    uv run python -m scripts.build_data             # all the evaluation data, about 45 minutes

The full data is rebuilt from public files: 30 days of GDELT events, plus the documents in
data/tenant_docs_v2. Downloads and embeddings are kept in .cache, so an interrupted run carries on
where it stopped. At the end the row counts are compared with the committed manifest, because a
score is only comparable when everyone measures on the same data.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import uuid
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx
import numpy as np
import psycopg
from fastembed import TextEmbedding
from pgvector.psycopg import register_vector_async

from gdelt_intel.config import Settings
from gdelt_intel.ingestion.cards import (
    EventCluster,
    cluster_events,
    filter_significant,
    render_cluster_card_v2,
)
from gdelt_intel.ingestion.chunker import TokenChunker
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.ingestion.loaders import DocumentRecord
from gdelt_intel.ingestion.parsers import ParsedEvent, parse_events_zip, parse_gkg_titles_zip
from gdelt_intel.ingestion.reference import load_reference_tables
from gdelt_intel.ingestion.slots import build_slot_url
from gdelt_intel.ingestion.tenant_docs import load_tenant_document_records

# GDELT's own storage, over HTTPS. data.gdeltproject.org is a name for the same place.
GDELT_FILES = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/"
CACHE = Path(".cache")
DOCUMENTS = Path("data/tenant_docs_v2")
MANIFEST = Path("data/snapshots/snap_v2.manifest.json")
SAMPLE = Path("data/sample")
# Chosen and embedded by scripts/pick_stories.py.
STORIES = Path("data/demo/stories.jsonl.gz")
VECTORS = Path("data/demo/vectors.npz")

SLOT_HOURS = range(0, 24, 4)
EXTRA_SLOTS = (1, 7, 13, 19)  # half past, when a day has too few events
MIN_PER_DAY, MAX_PER_DAY = 1680, 1700

EVENT_COLUMNS = (
    "event_id event_date date_added actor1_code actor1_name actor1_country_iso2 actor2_code "
    "actor2_name actor2_country_iso2 is_root_event event_code base_code root_code quad_class "
    "goldstein avg_tone num_mentions num_sources num_articles action_country_iso2 "
    "action_geo_name action_lat action_lon source_url"
).split()

_model: TextEmbedding | None = None


async def fetch(client: httpx.AsyncClient, gate: asyncio.Semaphore, url: str) -> bytes | None:
    """Download one file once. `None` means GDELT never published that slot."""
    path = CACHE / "gdelt" / url.rsplit("/", 1)[-1]
    if path.exists():
        return path.read_bytes()
    async with gate:
        for attempt in range(4):
            try:
                reply = await client.get(url, timeout=60)
            except httpx.HTTPError:
                if attempt == 3:
                    raise
            else:
                if reply.status_code == 404:
                    return None
                if reply.status_code == 200:
                    part = path.with_suffix(".part")
                    part.write_bytes(reply.content)
                    part.rename(path)
                    return reply.content
            await asyncio.sleep(2**attempt)
    raise RuntimeError(f"could not download {url}")


async def events_of_day(
    client: httpx.AsyncClient, gate: asyncio.Semaphore, day: dt.date, first: dt.date, last: dt.date
) -> list[EventCluster]:
    """Read one day's files and group reports of the same event."""
    refs = load_reference_tables()
    events: list[ParsedEvent] = []
    titles: dict[str, tuple[str | None, tuple[str, ...]]] = {}

    async def read(hour: int, minute: int, *, with_titles: bool) -> None:
        slot = dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=dt.UTC)
        export = await fetch(client, gate, build_slot_url(GDELT_FILES, slot, "export"))
        if export is None:
            return
        rows = filter_significant(parse_events_zip(export, refs).rows, min_num_sources=1)
        rows = [e for e in rows if first <= e.event_date <= last]
        events.extend(rows)
        if with_titles and rows:
            gkg = await fetch(client, gate, build_slot_url(GDELT_FILES, slot, "gkg"))
            if gkg is not None:
                for url, title in parse_gkg_titles_zip(gkg)[0].items():
                    titles.setdefault(url, (title, ()))

    for hour in SLOT_HOURS:
        await read(hour, 0, with_titles=hour % 6 == 0)
    clusters = cluster_events(events, gkg_meta_by_url=titles)
    if len(clusters) < MIN_PER_DAY:
        for hour in EXTRA_SLOTS:
            await read(hour, 30, with_titles=False)
        clusters = cluster_events(events, gkg_meta_by_url=titles)
    return clusters[:MAX_PER_DAY]


async def collect_events(first: dt.date, last: dt.date) -> list[EventCluster]:
    """Read the whole window. An event reported on several days keeps its most reported form."""
    (CACHE / "gdelt").mkdir(parents=True, exist_ok=True)
    gate = asyncio.Semaphore(8)
    best: dict[str, EventCluster] = {}
    days = [first + dt.timedelta(days=n) for n in range((last - first).days + 1)]
    async with httpx.AsyncClient(follow_redirects=True) as client:
        for start in range(0, len(days), 3):
            batch = days[start : start + 3]
            for clusters in await asyncio.gather(
                *(events_of_day(client, gate, day, first, last) for day in batch)
            ):
                for cluster in clusters:
                    seen = best.get(cluster.cluster_id)
                    if seen is None or cluster.total_mentions > seen.total_mentions:
                        best[cluster.cluster_id] = cluster
            print(f"  events up to {batch[-1]}: {len(best)}", flush=True)
    return sorted(best.values(), key=lambda c: (-c.total_mentions, c.cluster_id))


def event_card(cluster: EventCluster) -> dict[str, Any]:
    """The event row and the text people search, in a form that also fits a JSON file."""
    event = cluster.representative
    card = render_cluster_card_v2(cluster, load_reference_tables())
    row = {name: getattr(event, name) for name in EVENT_COLUMNS}
    return {
        **row,
        "cluster_id": cluster.cluster_id,
        "title": card.title,
        "text": card.text,
        "untrusted_text": card.untrusted_text,
    }


def event_document(card: dict[str, Any], chunker: TokenChunker) -> DocumentRecord:
    """The searchable document for one event."""
    return DocumentRecord(
        doc_id=uuid.uuid5(uuid.NAMESPACE_URL, f"gdelt-cluster-v2:{card['cluster_id']}"),
        tenant_id="global_public",
        access_role="public",
        source_type="gdelt_event",
        source_uri=card["source_url"],
        title=card["title"],
        event_date=dt.date.fromisoformat(str(card["event_date"])),
        country_iso2=card["action_country_iso2"],
        content_sha256=hashlib.sha256(card["text"].encode("utf-8")).hexdigest(),
        untrusted_text=card["untrusted_text"],
        is_adversarial=False,
        chunks=chunker.chunk_document(card["text"]),
        cluster_id=card["cluster_id"],
        source_licence="GDELT-Open-Data",
        writer_model="source_original",
        training_eligible=True,
    )


def _start_worker(model_name: str, cache_dir: str) -> None:
    global _model
    _model = TextEmbedding(model_name=model_name, cache_dir=cache_dir, threads=1)


def _embed(texts: list[str]) -> np.ndarray[Any, Any]:
    if _model is None:
        raise RuntimeError("worker started without a model")
    vectors = np.array(list(_model.embed(texts, batch_size=8)), dtype=np.float32)
    return np.asarray(vectors / np.linalg.norm(vectors, axis=1, keepdims=True), dtype=np.float32)


def ready_made(path: Path) -> dict[str, list[float]]:
    """Embeddings that came with the repository, by the hash of their text."""
    with np.load(path) as saved:
        keys = [bytes(key).hex() for key in saved["keys"]]
        return dict(zip(keys, saved["vectors"].astype(np.float32).tolist(), strict=True))


def embed_all(
    texts: Sequence[str], settings: Settings, ready: dict[str, list[float]] | None = None
) -> dict[str, list[float]]:
    """Embed every distinct text, one core per worker, saving each finished batch."""
    store = CACHE / "embeddings" / settings.embedding_model.replace("/", "__")
    store.mkdir(parents=True, exist_ok=True)
    known: dict[str, list[float]] = dict(ready or {})
    for part in store.glob("*.npz"):
        with np.load(part) as saved:
            known.update(zip(saved["keys"].tolist(), saved["vectors"].tolist(), strict=True))
    by_key = {text_key(t): t for t in texts}
    todo = sorted((k for k in by_key if k not in known), key=lambda k: len(by_key[k]))
    batches = [todo[i : i + 256] for i in range(0, len(todo), 256)]
    print(f"  {len(by_key)} passages, {len(todo)} still to embed", flush=True)
    if batches:
        with ProcessPoolExecutor(
            os.cpu_count(),
            initializer=_start_worker,
            initargs=(settings.embedding_model, str(settings.fastembed_cache_dir)),
        ) as pool:
            texts_of = ([by_key[k] for k in batch] for batch in batches)
            for n, (batch, vectors) in enumerate(
                zip(batches, pool.map(_embed, texts_of), strict=True), start=1
            ):
                name = hashlib.sha256("".join(batch).encode()).hexdigest()[:20]
                np.savez(store / f"{name}.npz", keys=np.array(batch), vectors=vectors)
                known.update(zip(batch, vectors.tolist(), strict=True))
                if n % 20 == 0:
                    print(f"  embedded {n * 256} of {len(todo)}", flush=True)
    return {key: known[key] for key in by_key}


def text_key(text: str) -> str:
    """The name an embedding is stored under."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def load(
    dsn: str,
    cards: Sequence[dict[str, Any]],
    documents: Sequence[DocumentRecord],
    vectors: dict[str, list[float]],
    model_name: str,
) -> dict[str, int]:
    """Write everything in one transaction. Rows that exist already stay as they are."""
    columns = [*EVENT_COLUMNS, "cluster_id"]
    event_sql = (
        f"INSERT INTO events ({', '.join(columns)}) "  # noqa: S608 - fixed column names
        f"VALUES ({', '.join(['%s'] * len(columns))}) ON CONFLICT (event_id) DO NOTHING"
    )
    document_sql = """
        INSERT INTO documents (
            doc_id, tenant_id, access_role, source_type, source_uri, title, event_date,
            country_iso2, content_sha256, untrusted_text, is_adversarial, cluster_id,
            source_licence, writer_model, training_eligible
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (tenant_id, content_sha256) DO NOTHING
    """
    chunk_sql = """
        INSERT INTO chunks (
            chunk_id, doc_id, tenant_id, access_role, event_date, country_iso2, source_type,
            title, chunk_index, text, token_count, embedding, embedding_half, embed_model,
            embed_version
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector, %s::halfvec(384), %s, %s
        )
        ON CONFLICT (doc_id, chunk_index) DO NOTHING
    """
    async with await psycopg.AsyncConnection.connect(dsn) as conn:
        await register_vector_async(conn)
        async with conn.transaction(), conn.cursor() as cur:
            await cur.execute("SET LOCAL statement_timeout = 0")
            await cur.executemany(event_sql, [[card[c] for c in columns] for card in cards])
            await cur.executemany(
                document_sql,
                [
                    (
                        d.doc_id,
                        d.tenant_id,
                        d.access_role,
                        d.source_type,
                        d.source_uri,
                        d.title,
                        d.event_date,
                        d.country_iso2,
                        d.content_sha256,
                        d.untrusted_text,
                        d.is_adversarial,
                        d.cluster_id,
                        d.source_licence,
                        d.writer_model,
                        d.training_eligible,
                    )
                    for d in documents
                ],
            )
            await cur.executemany(
                chunk_sql,
                (
                    (
                        uuid.uuid5(d.doc_id, f"chunk:{c.chunk_index}"),
                        d.doc_id,
                        d.tenant_id,
                        d.access_role,
                        d.event_date,
                        d.country_iso2,
                        d.source_type,
                        d.title,
                        c.chunk_index,
                        c.text,
                        c.token_count,
                        (vector := vectors[text_key(c.text)]),
                        vector,
                        model_name,
                        "v2",
                    )
                    for d in documents
                    for c in d.chunks
                ),
            )
    return {
        "documents": len(documents),
        "chunks": sum(len(d.chunks) for d in documents),
        "events": len(cards),
    }


def without_repeats(documents: Sequence[DocumentRecord]) -> list[DocumentRecord]:
    """The database keeps one copy of each text per owner; count the same way."""
    kept: dict[tuple[str, str], DocumentRecord] = {}
    for document in documents:
        kept.setdefault((document.tenant_id, document.content_sha256), document)
    return list(kept.values())


def read_sample(chunker: TokenChunker) -> tuple[list[dict[str, Any]], list[DocumentRecord]]:
    """The slice in data/sample: some news events, and some documents of both companies."""
    lines = (SAMPLE / "events.jsonl").read_text(encoding="utf-8").splitlines()
    chosen = set((SAMPLE / "documents.txt").read_text(encoding="utf-8").split())
    owned = load_tenant_document_records(DOCUMENTS, chunker)
    return [json.loads(line) for line in lines], [d for d in owned if str(d.doc_id) in chosen]


def read_stories() -> list[dict[str, Any]]:
    """The news of the demo: the picked stories and nothing else.

    The events of the sample are for the automatic checks. They were in here too, unpicked, and a
    protest in Philadelphia came up as news from Gaza.
    """
    lines = gzip.decompress(STORIES.read_bytes()).decode("utf-8").splitlines()
    return [json.loads(line) for line in lines]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--demo", action="store_true", help="what the demo knows")
    size.add_argument("--sample", action="store_true", help="a small slice, for the checks")
    parser.add_argument(
        "--database", default=None, help="defaults to the demo or the evaluation database"
    )
    args = parser.parse_args(argv)
    settings = Settings()
    embedder = FastEmbedder(
        model_name=settings.embedding_model,
        cache_dir=settings.fastembed_cache_dir,
        dim=settings.embedding_dim,
    )
    chunker = TokenChunker(embedder.get_tokenizer())
    small = args.sample or args.demo

    if small:
        cards, owned = read_sample(chunker)
        if args.demo:
            cards = read_stories()
    else:
        owned = load_tenant_document_records(DOCUMENTS, chunker)
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        window = manifest["windows"]["full_window"]
        first, last = (dt.date.fromisoformat(window[k]) for k in ("from", "to"))
        cards = [event_card(c) for c in asyncio.run(collect_events(first, last))]

    documents = without_repeats([*(event_document(c, chunker) for c in cards), *owned])
    vectors = embed_all(
        [c.text for d in documents for c in d.chunks],
        settings,
        ready_made(VECTORS) if args.demo else None,
    )
    default = settings.database_url if small else settings.eval_database_url
    database = args.database or urlparse(default.get_secret_value()).path.lstrip("/")
    if not re.fullmatch(r"\w+", database):
        parser.error("--database takes a plain name")
    writer = urlparse(settings.database_url_writer.get_secret_value())
    dsn = urlunparse(writer._replace(path=f"/{database}"))
    counts = asyncio.run(load(dsn, cards, documents, vectors, settings.embedding_model))
    print(f"{database}: {counts}")

    if not small:
        expected = {k: manifest["table_counts"][k] for k in counts}
        if counts != expected:
            print(f"This is not the data the results were measured on: expected {expected}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
