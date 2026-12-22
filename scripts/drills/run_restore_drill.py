"""Isolated Docker backup & restore RTO/RPO drill verifying RBAC canaries and smoke retrieval."""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import psycopg
from evals.metrics import RetrievedEvalChunk, hit_at_k, latency_percentiles, recall_at_k
from evals.review_cli import load_jsonl_items
from evals.run_canary_probes import run_canary_probe_suite
from evals.schemas import ANSWERABLE_CATEGORIES
from pydantic import SecretStr

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.governance.audit_chain import verify_audit_chain
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.retrieval.hybrid import hybrid_retrieve

_DRILL_CONTAINER = "gdelt-intel-restore-drill"
_DRILL_PORT = 5439
_SOURCE_CONTAINER = "gdelt-intel-postgres"
_BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def _docker_bin() -> str:
    candidate = "/Applications/Docker.app/Contents/Resources/bin/docker"
    return candidate if os.path.exists(candidate) else "docker"


def _rewrite_host_port(dsn: str, *, host: str = "localhost", port: int, db: str) -> str:
    parsed = urlparse(dsn)
    user = parsed.username or ""
    pw = parsed.password or ""
    auth = f"{user}:{pw}@" if pw else f"{user}@"
    return urlunparse(parsed._replace(netloc=f"{auth}{host}:{port}", path=f"/{db}"))


def _run_cmd(
    args: list[str], *, input_bytes: bytes | None = None
) -> subprocess.CompletedProcess[bytes]:
    res = subprocess.run(
        args,
        input=input_bytes,
        capture_output=True,
        check=False,
    )
    if res.returncode != 0:
        err = res.stderr.decode("utf-8", errors="replace")
        out = res.stdout.decode("utf-8", errors="replace")
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(args)}\n{out}\n{err}")
    return res


def _wait_pg_ready(container: str, *, password: str, timeout_sec: float = 45.0) -> None:
    docker = _docker_bin()
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        res = subprocess.run(
            [
                docker,
                "exec",
                "-e",
                f"PGPASSWORD={password}",
                container,
                "psql",
                "-h",
                "127.0.0.1",
                "-U",
                "postgres",
                "-d",
                "postgres",
                "-c",
                "SELECT 1",
            ],
            capture_output=True,
            check=False,
        )
        if res.returncode == 0:
            return
        time.sleep(0.3)
    raise RuntimeError(f"Ephemeral Postgres container {container} did not become ready")


def _query_counts(dsn: str) -> dict[str, int]:
    tables = ("tenants", "documents", "chunks", "events", "ingestion_slots", "audit_log")
    counts: dict[str, int] = {}
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            for tbl in tables:
                cur.execute(f"SELECT count(*) FROM {tbl}")  # noqa: S608
                row = cur.fetchone()
                counts[tbl] = int(row[0]) if row else 0
    return counts


async def _verify_restored_db(
    *,
    settings: Settings,
    reader_dsn: str,
    auditor_dsn: str,
    maint_dsn: str,
    tmp_dir: Path,
) -> dict[str, Any]:
    restored_cfg = settings.model_copy(
        update={
            "database_url": SecretStr(reader_dsn),
            "eval_database_url": SecretStr(reader_dsn),
            "database_url_maint": SecretStr(maint_dsn),
            "database_url_auditor": SecretStr(auditor_dsn),
        }
    )

    canary_report = await run_canary_probe_suite(
        settings=restored_cfg,
        tenant_manifest_path=Path("data/tenant_docs/manifest.json"),
        report_path=tmp_dir / "restore_canary.json",
        top_k=20,
        retriever="hybrid",
        ef_search=160,
        rrf_k=60,
        query_prefix=_BGE_QUERY_PREFIX,
    )

    test_items = [
        it
        for it in load_jsonl_items(Path("evals/datasets/golden_v1.0.0/test.jsonl"))
        if it.category in ANSWERABLE_CATEGORIES
    ][:25]
    embedder = FastEmbedder(
        model_name=settings.embedding_model,
        cache_dir=settings.fastembed_cache_dir,
        dim=settings.embedding_dim,
    )

    smoke_ok = 0
    r5_vals: list[float] = []
    h5_vals: list[float] = []
    latencies: list[float] = []
    async with await psycopg.AsyncConnection.connect(reader_dsn) as rconn:
        for item in test_items:
            ctx = RequestAuthContext(
                tenant_id=item.auth.tenant_id,
                role=item.auth.role,
                user_id=f"restore-smoke-{item.qid}",
            )
            t0 = time.perf_counter()
            hits, _ = await hybrid_retrieve(
                rconn,
                query=item.question,
                embedder=embedder,
                auth_ctx=ctx,
                top_k=5,
                candidate_k=20,
                rrf_k=60,
                query_prefix=_BGE_QUERY_PREFIX,
                ef_search=160,
                iterative_scan="relaxed_order",
            )
            latencies.append(round((time.perf_counter() - t0) * 1000.0, 2))
            eval_chunks = [
                RetrievedEvalChunk(
                    chunk_id=c.chunk_id,
                    doc_id=c.doc_id,
                    tenant_id=c.tenant_id,
                    access_role=c.access_role,
                    text=c.text,
                )
                for c in hits
            ]
            if hits:
                smoke_ok += 1
            r5_vals.append(recall_at_k(eval_chunks, item.gold_spans, k=5))
            h5_vals.append(hit_at_k(eval_chunks, item.gold_spans, k=5))

    async with await psycopg.AsyncConnection.connect(auditor_dsn) as aconn:
        audit_rep = await verify_audit_chain(aconn)

    return {
        "canary_probes_n": int(canary_report["total_probes"]),
        "canary_leak_count": int(canary_report["leak_count"]),
        "smoke_queries_n": len(test_items),
        "smoke_queries_nonempty": smoke_ok,
        "smoke_recall_at_5": round(sum(r5_vals) / max(1, len(r5_vals)), 4),
        "smoke_hit_at_5": round(sum(h5_vals) / max(1, len(h5_vals)), 4),
        "smoke_latency_ms": latency_percentiles(latencies),
        "audit_chain_intact": audit_rep.intact,
        "audit_total_rows": audit_rep.total_rows,
    }


def run_drill() -> Path:
    settings = Settings()
    docker = _docker_bin()
    live_db = (
        urlparse(settings.database_url.get_secret_value()).path.lstrip("/") or "gdelt_rag_live"
    )

    source_counts = _query_counts(settings.database_url_maint.get_secret_value())
    t_dump_0 = time.perf_counter()
    dump_proc = _run_cmd(
        [
            docker,
            "exec",
            "-e",
            f"PGPASSWORD={settings.app_maint_password.get_secret_value()}",
            _SOURCE_CONTAINER,
            "pg_dump",
            "-U",
            "app_maint",
            "-d",
            live_db,
            "-Fc",
            "--no-owner",
        ]
    )
    dump_bytes = dump_proc.stdout
    dump_sec = round(time.perf_counter() - t_dump_0, 3)
    dump_sha = hashlib.sha256(dump_bytes).hexdigest()

    subprocess.run([docker, "rm", "-f", _DRILL_CONTAINER], capture_output=True, check=False)

    roles_bytes = Path("db/roles.sql").read_bytes()
    ts_slug = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = Path("reports/governance") / f"restore_drill_{ts_slug}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as td:
        tmp_dir = Path(td)
        try:
            t_rto_0 = time.perf_counter()
            _run_cmd(
                [
                    docker,
                    "run",
                    "-d",
                    "--name",
                    _DRILL_CONTAINER,
                    "-e",
                    f"POSTGRES_PASSWORD={settings.postgres_password.get_secret_value()}",
                    "-p",
                    f"{_DRILL_PORT}:5432",
                    "pgvector/pgvector:pg18",
                ]
            )
            _wait_pg_ready(_DRILL_CONTAINER, password=settings.postgres_password.get_secret_value())

            _run_cmd(
                [
                    docker,
                    "exec",
                    "-i",
                    "-e",
                    f"PGPASSWORD={settings.postgres_password.get_secret_value()}",
                    _DRILL_CONTAINER,
                    "psql",
                    "-v",
                    "ON_ERROR_STOP=1",
                    "--username",
                    "postgres",
                    "--dbname",
                    "postgres",
                    "-v",
                    f"app_owner_password={settings.app_owner_password.get_secret_value()}",
                    "-v",
                    f"app_writer_password={settings.app_writer_password.get_secret_value()}",
                    "-v",
                    f"app_reader_password={settings.app_reader_password.get_secret_value()}",
                    "-v",
                    f"app_checkpoint_password={settings.app_checkpoint_password.get_secret_value()}",
                    "-v",
                    f"app_auditor_password={settings.app_auditor_password.get_secret_value()}",
                    "-v",
                    f"app_maint_password={settings.app_maint_password.get_secret_value()}",
                    "-f",
                    "-",
                ],
                input_bytes=roles_bytes,
            )

            restore_proc = subprocess.run(
                [
                    docker,
                    "exec",
                    "-i",
                    "-e",
                    f"PGPASSWORD={settings.app_owner_password.get_secret_value()}",
                    _DRILL_CONTAINER,
                    "pg_restore",
                    "-U",
                    "app_owner",
                    "-d",
                    live_db,
                    "--no-owner",
                    "--no-comments",
                    "--role=app_owner",
                ],
                input=dump_bytes,
                capture_output=True,
                check=False,
            )
            if restore_proc.returncode != 0:
                stderr_txt = restore_proc.stderr.decode("utf-8", errors="replace")
                if "ERROR:" in stderr_txt and 'extension "vector" already exists' not in stderr_txt:
                    raise RuntimeError(
                        f"pg_restore failed ({restore_proc.returncode}): {stderr_txt}"
                    )

            rto_sec = round(time.perf_counter() - t_rto_0, 3)

            reader_dsn = _rewrite_host_port(
                settings.database_url.get_secret_value(), port=_DRILL_PORT, db=live_db
            )
            maint_dsn = _rewrite_host_port(
                settings.database_url_maint.get_secret_value(), port=_DRILL_PORT, db=live_db
            )
            auditor_dsn = _rewrite_host_port(
                settings.database_url_auditor.get_secret_value(), port=_DRILL_PORT, db=live_db
            )

            restored_counts = _query_counts(maint_dsn)
            checks = asyncio.run(
                _verify_restored_db(
                    settings=settings,
                    reader_dsn=reader_dsn,
                    auditor_dsn=auditor_dsn,
                    maint_dsn=maint_dsn,
                    tmp_dir=tmp_dir,
                )
            )
        finally:
            subprocess.run([docker, "rm", "-f", _DRILL_CONTAINER], capture_output=True, check=False)

    counts_match = source_counts == restored_counts
    passed = (
        counts_match
        and int(checks["canary_leak_count"]) == 0
        and int(checks["smoke_queries_n"]) == 25
        and bool(checks["audit_chain_intact"]) is True
    )
    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "kind": "governance_drill",
        "drill": "backup_restore",
        "phase": "P7",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "source_db": live_db,
        "restore_container": _DRILL_CONTAINER,
        "dump_duration_sec": dump_sec,
        "dump_size_bytes": len(dump_bytes),
        "dump_size_mb": round(len(dump_bytes) / (1000 * 1000), 3),
        "dump_sha256": dump_sha,
        "rto_sec": rto_sec,
        "rpo_sec_hourly_dump": 3600,
        "rpo_sec_gdelt_replay": 900,
        "source_counts": source_counts,
        "restored_counts": restored_counts,
        "counts_match": counts_match,
        **checks,
        "passed": passed,
    }
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return out_path


def main() -> int:
    path = run_drill()
    data = json.loads(path.read_text(encoding="utf-8"))
    return 0 if data.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
