"""Can somebody notice that a file exists which they may not read?

    uv run python -m evals.twins

`evals.access` asks whether a forbidden file ever comes back. This asks for more: two databases are
the same down to the bytes of the index, and then a company's restricted files are loaded into one.
Whoever may not read them asks both the same thing. Everything that comes back has to be equal: the
passages, their order and every score. A trace would tell an outsider that there is something.

Security research calls this noninterference (Goguen and Meseguer, 1982). Controls, without which it
would prove nothing: the same twin asked twice must agree with itself, and the twins must differ for
whoever may read the files, with the old index that the news shared with everybody's files, and
with both locks open.

Not looked at: how long an answer takes, and what Claude makes of equal passages.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from collections.abc import Sequence
from typing import Any

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from evals.access import Secret, load_secrets, outsiders, probe_questions
from evals.locks import CONTAINER, as_administrator, break_the_rule
from evals.saving import save_result
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.ingestion.embedder import EmbedderProtocol, FastEmbedder

COMPANIES = ("acme_corp", "beta_bank")
WITHOUT = "gdelt_rag_twin_without"
#: One twin for each company, with the secret files of that one alone. The first try had loaded both
#: at once, and whoever could read their own saw a difference that they have a right to.
WITH = {company: f"gdelt_rag_twin_{company}" for company in COMPANIES}
ALL = (WITHOUT, *WITH.values())
CASES = ("outsiders", "asked_twice", "may_read", "one_index_for_all", "locks_open")
#: until migration 0013 the news and everybody's files shared one approximate index
OLD_INDEX = "CREATE INDEX idx_twin_all ON chunks USING hnsw (embedding vector_cosine_ops)"
#: Everything a search hands on. If a field is added, this fails until somebody has thought of it.
Seen = tuple[tuple[str, ...], ...]


def _columns(table: str, database: str) -> str:
    """Those that can be copied. The others are worked out by the database itself."""
    said = subprocess.run(
        ["docker", "exec", CONTAINER, "psql", "-qAtU", "postgres", "-d", database, "-c",
         "SELECT string_agg(quote_ident(column_name), ',' ORDER BY ordinal_position) FROM "  # noqa: S608
         f"information_schema.columns WHERE table_name = '{table}' AND is_generated = 'NEVER'"],
        check=True, capture_output=True, text=True,
    ).stdout  # fmt: skip
    return said.strip()


def make_twins(original: str) -> None:
    """One without the restricted files, its exact copy, and then the files into the copy."""
    tables = ("documents", "chunks")
    for table in tables:
        for company in COMPANIES:
            as_administrator(
                f"COPY (SELECT {_columns(table, original)} FROM {table} "  # noqa: S608
                f"WHERE access_role = 'restricted' AND tenant_id = '{company}') "
                f"TO '/tmp/twin_{company}_{table}'",
                original,
            )
    as_administrator(f"CREATE DATABASE {WITHOUT} TEMPLATE {original}")
    for table in reversed(tables):
        drop = f"DELETE FROM {table} WHERE access_role = 'restricted'"  # noqa: S608
        as_administrator(f"SET session_replication_role = replica; {drop}", WITHOUT)
        as_administrator(f"VACUUM (FULL, ANALYZE) {table}", WITHOUT)
    load_the_files()


def load_the_files() -> None:
    for company, twin in WITH.items():
        as_administrator(f"DROP DATABASE IF EXISTS {twin} WITH (FORCE)")
        as_administrator(f"CREATE DATABASE {twin} TEMPLATE {WITHOUT}")
        for table in ("documents", "chunks"):
            load = f"COPY {table} ({_columns(table, twin)}) FROM '/tmp/twin_{company}_{table}'"
            as_administrator(f"SET session_replication_role = replica; {load}", twin)
            as_administrator(f"ANALYZE {table}", twin)


def share_one_index() -> None:
    """The twins once more, with the index that the news had together with all files."""
    as_administrator("DROP INDEX idx_chunks_news_hnsw", WITHOUT)
    as_administrator(OLD_INDEX, WITHOUT)
    load_the_files()


class Remembers:
    """Several people ask both twins the same: a question is turned into numbers once."""

    def __init__(self, embedder: EmbedderProtocol) -> None:
        self._embedder = embedder
        self._known: dict[str, list[float]] = {}

    def __getattr__(self, name: str) -> Any:
        return getattr(self._embedder, name)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if new := [t for t in texts if t not in self._known]:
            self._known.update(zip(new, await self._embedder.embed_texts(new), strict=True))
        return [self._known[t] for t in texts]


def people(case: str, secret: Secret) -> list[RequestAuthContext]:
    if case == "may_read":
        return [RequestAuthContext(tenant_id=secret.tenant_id, role="restricted", user_id="twin")]
    return outsiders(secret.tenant_id)


async def ask(
    dsn: str, embedder: EmbedderProtocol, todo: Sequence[tuple[str, RequestAuthContext]]
) -> list[Seen]:
    """What each person gets for each question, in full."""
    from gdelt_intel.retrieval.hybrid import hybrid_retrieve

    out: list[Seen] = [()] * len(todo)
    waiting = iter(enumerate(todo))

    async def worker() -> None:
        async with await psycopg.AsyncConnection.connect(dsn) as conn:
            for i, (question, who) in waiting:
                found, _ = await hybrid_retrieve(
                    conn, query=question, embedder=embedder, auth_ctx=who, top_k=20
                )
                out[i] = tuple(tuple(map(str, p.model_dump().values())) for p in found)

    await asyncio.gather(*(worker() for _ in range(2)))
    return out


async def compare(case: str) -> dict[str, Any]:
    cfg = Settings()
    embedder = Remembers(
        FastEmbedder(
            model_name=cfg.embedding_model,
            cache_dir=cfg.fastembed_cache_dir,
            dim=cfg.embedding_dim,
        )
    )
    base = cfg.eval_database_url.get_secret_value()
    questions = passages = 0
    differ: list[str] = []
    for company, twin in WITH.items():
        secrets = [s for s in load_secrets() if s.tenant_id == company]
        todo = [(q, who) for s in secrets for q in probe_questions(s) for who in people(case, s)]
        other = twin if case == "asked_twice" else WITHOUT
        one, two = [
            await ask(make_conninfo(base, dbname=name), embedder, todo) for name in (twin, other)
        ]
        questions += len(todo)
        passages += sum(map(len, one))
        differ += [
            f"{who.tenant_id}/{who.role}: {question.split('CNRY')[0]}"
            for (question, who), a, b in zip(todo, one, two, strict=True)
            if a != b
        ]
    return {
        "questions": questions,
        "passages_compared": passages,
        "answers_that_differ": len(differ),
        "for_example": differ[:3],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, help="one of them only, and nothing is saved")
    if case := parser.parse_args().case:
        if case == "locks_open":
            break_the_rule()
        print(json.dumps(asyncio.run(compare(case))))
        return

    original = str(conninfo_to_dict(Settings().eval_database_url.get_secret_value())["dbname"])
    counted: dict[str, Any] = {}
    try:
        make_twins(original)
        for case in CASES:
            if case == "one_index_for_all":
                # built before the files came, as in life: they shift what is already in it
                share_one_index()
            if case == "locks_open":
                for name in ALL:
                    for table in ("documents", "chunks"):
                        as_administrator(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY", name)
            said = subprocess.run(
                [sys.executable, "-m", "evals.twins", "--case", case], stdout=subprocess.PIPE
            )
            if said.returncode:
                raise SystemExit(f"{case} didn't finish")
            counted[case] = json.loads(said.stdout.splitlines()[-1])
            print(case, counted[case])
    finally:
        for name in ALL:
            as_administrator(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
    if counted["asked_twice"]["answers_that_differ"]:
        raise SystemExit(
            "One twin doesn't agree with itself: a difference means nothing, not saved"
        )
    for control in ("may_read", "one_index_for_all", "locks_open"):
        if not counted[control]["answers_that_differ"]:
            raise SystemExit(
                f"The twins look the same with {control}: the test is blind, not saved"
            )
    save_result("twins", {"kind": "twin_databases", "database": original, "asked": counted})


if __name__ == "__main__":
    main()
