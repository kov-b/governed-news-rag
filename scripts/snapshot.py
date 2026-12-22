#!/usr/bin/env python3
"""Create and restore frozen PostgreSQL evaluation snapshots using `app_maint` (BYPASSRLS)."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import psycopg

from gdelt_intel.config import Settings


def _docker_bin() -> str:
    candidate = "/Applications/Docker.app/Contents/Resources/bin/docker"
    return candidate if os.path.exists(candidate) else "docker"


def _db_name_from_url(url: str, fallback: str) -> str:
    name = urlparse(url).path.lstrip("/")
    return name or fallback


def _eval_maint_url(settings: Settings) -> str:
    maint_url = settings.database_url_maint.get_secret_value()
    parsed = urlparse(maint_url)
    eval_db = _db_name_from_url(settings.eval_database_url.get_secret_value(), "gdelt_rag_eval")
    return urlunparse(parsed._replace(path=f"/{eval_db}"))


def _query_counts(maint_url: str) -> tuple[dict[str, int], dict[str, dict[str, int]]]:
    tables = ("tenants", "documents", "chunks", "events", "ingestion_slots", "ingestion_runs")
    table_counts: dict[str, int] = {}
    by_tenant_role: dict[str, dict[str, int]] = {}
    with psycopg.connect(maint_url) as conn:
        with conn.cursor() as cur:
            for tbl in tables:
                cur.execute(f"SELECT count(*) FROM {tbl}")  # noqa: S608
                row = cur.fetchone()
                table_counts[tbl] = int(row[0]) if row else 0
            cur.execute(
                """
                SELECT tenant_id, access_role, count(*)
                FROM documents
                WHERE deleted_at IS NULL
                GROUP BY tenant_id, access_role
                ORDER BY tenant_id, access_role
                """
            )
            for tenant_id, role, cnt in cur.fetchall():
                by_tenant_role.setdefault(str(tenant_id), {})[str(role)] = int(cnt)
    return table_counts, by_tenant_role


def create_snapshot(
    snap_id: str,
    *,
    settings: Settings,
    snap_dir: Path,
    container_name: str = "gdelt-intel-postgres",
) -> Path:
    """Dump `gdelt_rag_live` as `app_maint` and write a committed SHA-256 manifest."""
    snap_dir.mkdir(parents=True, exist_ok=True)
    dump_path = snap_dir / f"{snap_id}.dump"
    manifest_path = snap_dir / f"{snap_id}.manifest.json"
    live_db = _db_name_from_url(settings.database_url.get_secret_value(), "gdelt_rag_live")

    cmd = [
        _docker_bin(),
        "exec",
        "-e",
        f"PGPASSWORD={settings.app_maint_password.get_secret_value()}",
        container_name,
        "pg_dump",
        "-U",
        "app_maint",
        "-d",
        live_db,
        "-Fc",
        "--no-owner",
    ]
    dump_bytes = subprocess.check_output(cmd)
    dump_path.write_bytes(dump_bytes)
    dump_sha = hashlib.sha256(dump_bytes).hexdigest()

    table_counts, by_tenant_role = _query_counts(settings.database_url_maint.get_secret_value())
    git_sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()

    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "kind": "ingest_run",
        "mode": "snapshot",
        "snapshot_id": snap_id,
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_sha": git_sha,
        "source_db": live_db,
        "dump_sha256": dump_sha,
        "dump_size_bytes": len(dump_bytes),
        "dump_size_mb": round(len(dump_bytes) / (1000 * 1000), 3),
        "table_counts": table_counts,
        "by_tenant_role": by_tenant_role,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest_path


def restore_snapshot(
    snap_id: str,
    *,
    settings: Settings,
    snap_dir: Path,
    container_name: str = "gdelt-intel-postgres",
) -> dict[str, Any]:
    """Verify SHA-256 and restore `snap_id` cleanly into `gdelt_rag_eval`."""
    dump_path = snap_dir / f"{snap_id}.dump"
    manifest_path = snap_dir / f"{snap_id}.manifest.json"
    if not dump_path.is_file() or not manifest_path.is_file():
        raise FileNotFoundError(f"Snapshot files missing for {snap_id} under {snap_dir}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    dump_bytes = dump_path.read_bytes()
    actual_sha = hashlib.sha256(dump_bytes).hexdigest()
    if actual_sha != manifest["dump_sha256"]:
        raise RuntimeError(
            f"Snapshot checksum mismatch: expected {manifest['dump_sha256']}, got {actual_sha}"
        )

    eval_db = _db_name_from_url(settings.eval_database_url.get_secret_value(), "gdelt_rag_eval")
    reset_sql = (
        "DROP SCHEMA IF EXISTS public CASCADE; "
        "CREATE SCHEMA public AUTHORIZATION app_owner; "
        "CREATE EXTENSION IF NOT EXISTS vector; "
        "REVOKE CREATE ON SCHEMA public FROM PUBLIC; "
        "GRANT USAGE ON SCHEMA public TO "
        "app_writer, app_reader, app_checkpoint, app_auditor, app_maint; "
        "GRANT CREATE ON SCHEMA public TO app_owner;"
    )
    subprocess.run(
        [
            _docker_bin(),
            "exec",
            "-e",
            f"PGPASSWORD={settings.postgres_password.get_secret_value()}",
            container_name,
            "psql",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            eval_db,
            "-c",
            reset_sql,
        ],
        check=True,
    )

    restore_proc = subprocess.run(
        [
            _docker_bin(),
            "exec",
            "-i",
            "-e",
            f"PGPASSWORD={settings.app_owner_password.get_secret_value()}",
            container_name,
            "pg_restore",
            "-U",
            "app_owner",
            "-d",
            eval_db,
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
        # Ignore benign extension-exists notice if any; raise on real SQL errors
        if "ERROR:" in stderr_txt and 'extension "vector" already exists' not in stderr_txt:
            raise RuntimeError(f"pg_restore failed ({restore_proc.returncode}): {stderr_txt}")

    restored_counts, restored_roles = _query_counts(_eval_maint_url(settings))
    if restored_counts != manifest["table_counts"]:
        raise RuntimeError(
            f"Restored table counts {restored_counts} != manifest {manifest['table_counts']}"
        )
    return {
        "snapshot_id": snap_id,
        "eval_db": eval_db,
        "verified_sha256": actual_sha,
        "table_counts": restored_counts,
        "by_tenant_role": restored_roles,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create or restore frozen evaluation snapshots.")
    parser.add_argument("action", choices=["create", "restore"])
    parser.add_argument("snapshot_id")
    parser.add_argument("--snap-dir", type=Path, default=Path("data/snapshots"))
    args = parser.parse_args(argv)

    settings = Settings()
    if args.action == "create":
        manifest_path = create_snapshot(args.snapshot_id, settings=settings, snap_dir=args.snap_dir)
        print(manifest_path.read_text(encoding="utf-8"))
    else:
        res = restore_snapshot(args.snapshot_id, settings=settings, snap_dir=args.snap_dir)
        print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
