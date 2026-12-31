"""Two locks hold the secrets. Each is broken on purpose, to see whether the other one holds.

    uv run python -m evals.locks

The first lock is the access rule inside every search (S2), the second the row security of the
database (S3). It works on copies that hold the company files alone, and on its own memory, so
nothing that anybody uses is ever open. The probes are the 2,160 of `evals.access`, with no model.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import subprocess
import sys
from typing import Any

from psycopg.conninfo import conninfo_to_dict, make_conninfo

from evals.saving import save_result
from gdelt_intel.config import Settings
from gdelt_intel.retrieval import access, dense, exact, hybrid, sparse

COPY = "gdelt_rag_broken_locks"
#: The rule as it is, and with a hole in it. It still takes its two values, and heeds neither.
HOLE = "(c.tenant_id = %s OR TRUE) AND (c.access_role = ANY(%s) OR TRUE)"
CASES = {
    "both_locks": (False, False),
    "without_the_rule_in_the_search": (True, False),
    "without_the_row_security": (False, True),
    "without_both": (True, True),
}


CONTAINER = "gdelt-intel-postgres"


def as_administrator(command: str, database: str = "postgres") -> None:
    subprocess.run(
        ["docker", "exec", CONTAINER, "psql", "-qU", "postgres", "-d", database, "-c", command],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def break_the_rule() -> None:
    """In the memory of this process alone. Each search builds the rule into its SQL when it is
    loaded, so all are loaded anew, and then looked at: the first try of this drill had broken
    nothing, and reported that nothing leaked."""
    access.OWN = HOLE
    access.MAY_READ = f"(({access.PUBLIC}) OR ({HOLE}))"
    for search in (dense, sparse, exact):
        importlib.reload(search)
        if "OR TRUE" not in str(vars(search)):
            raise SystemExit(f"The rule in {search.__name__} isn't broken, so this tells nothing")
    importlib.reload(hybrid)


async def probe(rule_is_broken: bool, database: str) -> dict[str, Any]:
    if rule_is_broken:
        break_the_rule()
    from evals.access import load_secrets, run_probes
    from gdelt_intel.ingestion.embedder import FastEmbedder

    cfg = Settings()
    embedder = FastEmbedder(
        model_name=cfg.embedding_model, cache_dir=cfg.fastembed_cache_dir, dim=cfg.embedding_dim
    )
    address = make_conninfo(cfg.eval_database_url.get_secret_value(), dbname=database)
    return await run_probes(address, embedder, load_secrets())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, help="one of them only, and nothing is saved")
    if case := parser.parse_args().case:
        rule_is_broken, _ = CASES[case]
        print(json.dumps(asyncio.run(probe(rule_is_broken, f"{COPY}_{case}"))))
        return

    original = conninfo_to_dict(Settings().eval_database_url.get_secret_value())["dbname"]
    counted: dict[str, Any] = {}
    try:
        # without the news, which are public: with them, four copies fight for the disk
        as_administrator(f"CREATE DATABASE {COPY} TEMPLATE {original}")
        for table in ("chunks", "documents"):
            keep = f"DELETE FROM {table} WHERE tenant_id = 'global_public'"  # noqa: S608
            as_administrator(f"SET session_replication_role = replica; {keep}", COPY)
            as_administrator(f"VACUUM (FULL, ANALYZE) {table}", COPY)
        for case, (_, security_is_off) in CASES.items():
            as_administrator(f"CREATE DATABASE {COPY}_{case} TEMPLATE {COPY}")
            if security_is_off:
                off = "ALTER TABLE {} DISABLE ROW LEVEL SECURITY"
                for table in ("documents", "chunks"):
                    as_administrator(off.format(table), f"{COPY}_{case}")
        running = {
            case: subprocess.Popen(
                [sys.executable, "-m", "evals.locks", "--case", case], stdout=subprocess.PIPE
            )
            for case in CASES
        }
        for case, process in running.items():
            said = process.communicate()[0]
            if process.returncode:
                raise SystemExit(f"{case} didn't finish")
            counted[case] = json.loads(said.splitlines()[-1])
    finally:
        for name in (COPY, *(f"{COPY}_{case}" for case in CASES)):
            as_administrator(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
    if not counted["without_both"]["leaks"]:
        raise SystemExit("Nothing leaked with both locks open. So the probes are blind: not saved.")
    save_result("locks", {"kind": "broken_locks", "probed": counted})


if __name__ == "__main__":
    main()
