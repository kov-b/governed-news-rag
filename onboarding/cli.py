"""Bring a new customer on board: create them, load their documents, check it works on them.

    uv run python -m onboarding.cli demo-folder --out-dir /tmp/fintech
    uv run python -m onboarding.cli ingest --tenant-id fintech --display-name Fintech \\
        --source-dir /tmp/fintech
    uv run python -m onboarding.cli check --tenant-id fintech --questions /tmp/fintech/questions.csv
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.governance.pii import PiiPolicy
from gdelt_intel.ingestion.embedder import FastEmbedder
from onboarding.check import Outcome, as_report, read_questions, run_check
from onboarding.connector import discover_folder_documents
from onboarding.kit import (
    generate_demo_onboarding_fixture,
    onboard_documents_offline,
    onboard_documents_to_db,
    upsert_tenant_record,
)
from onboarding.parsers import parse_file


async def _run_create_tenant(tenant_id: str, display_name: str) -> None:
    cfg = Settings()
    pools = DatabasePools(cfg)
    await pools.open()
    try:
        async with pools.writer.connection() as wconn:
            await upsert_tenant_record(wconn, tenant_id=tenant_id, display_name=display_name)
    finally:
        await pools.close()


async def _run_ingest(
    *,
    tenant_id: str,
    display_name: str,
    source_dir: Path,
    pii_policy: PiiPolicy,
) -> dict[str, Any]:
    discovered = discover_folder_documents(source_dir)
    docs = [parse_file(p, access_role=role, root_dir=source_dir) for p, role in discovered]

    cfg = Settings()
    pools = DatabasePools(cfg)
    await pools.open()
    try:
        embedder = FastEmbedder(
            model_name=cfg.embedding_model,
            cache_dir=cfg.fastembed_cache_dir,
            dim=cfg.embedding_dim,
        )
        ctx = RequestAuthContext(
            tenant_id=tenant_id,
            role="restricted",
            user_id="onboarding-admin",
        )
        async with (
            pools.writer.connection() as wconn,
            pools.reader.connection() as rconn,
        ):
            report = await onboard_documents_to_db(
                wconn,
                rconn,
                auth_ctx=ctx,
                display_name=display_name,
                docs=docs,
                embedder=embedder,
                embed_version=cfg.embedding_index_version,
                pii_policy=pii_policy,
            )
    finally:
        await pools.close()

    return report.model_dump(mode="json")


async def _run_check(tenant_id: str, questions: Path) -> list[Outcome]:
    cfg = Settings()
    pools = DatabasePools(cfg)
    await pools.open()
    try:
        embedder = FastEmbedder(
            model_name=cfg.embedding_model,
            cache_dir=cfg.fastembed_cache_dir,
            dim=cfg.embedding_dim,
        )
        async with pools.reader.connection() as conn:
            return await run_check(conn, embedder, tenant_id, read_questions(questions))
    finally:
        await pools.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    demo = sub.add_parser("demo-folder", help="make a folder of invented documents to try with")
    demo.add_argument("--out-dir", type=Path, required=True)
    demo.add_argument("--count", type=int, default=30)

    tenant = sub.add_parser("create-tenant", help="add a customer")
    tenant.add_argument("--tenant-id", required=True)
    tenant.add_argument("--display-name", required=True)

    ingest = sub.add_parser("ingest", help="load a folder: subfolders public, analyst, restricted")
    ingest.add_argument("--tenant-id", required=True)
    ingest.add_argument("--display-name", required=True)
    ingest.add_argument("--source-dir", type=Path, required=True)
    ingest.add_argument("--pii-policy", choices=["flag", "redact", "reject"], default="redact")
    ingest.add_argument("--dry-run", action="store_true", help="read and screen, store nothing")

    check = sub.add_parser("check", help="try the customer's own questions on their documents")
    check.add_argument("--tenant-id", required=True)
    check.add_argument("--questions", type=Path, required=True)
    check.add_argument("--report", type=Path, default=None, help="write the report to a file")

    args = parser.parse_args(argv)
    if args.cmd == "demo-folder":
        print(generate_demo_onboarding_fixture(args.out_dir, count=args.count))
        return 0
    if args.cmd == "create-tenant":
        asyncio.run(_run_create_tenant(args.tenant_id, args.display_name))
        return 0
    if args.cmd == "ingest":
        if args.dry_run:
            docs = [
                parse_file(path, access_role=role, root_dir=args.source_dir)
                for path, role in discover_folder_documents(args.source_dir)
            ]
            result = onboard_documents_offline(
                tenant_id=args.tenant_id,
                display_name=args.display_name,
                docs=docs,
                pii_policy=args.pii_policy,
            ).model_dump(mode="json")
        else:
            result = asyncio.run(
                _run_ingest(
                    tenant_id=args.tenant_id,
                    display_name=args.display_name,
                    source_dir=args.source_dir,
                    pii_policy=args.pii_policy,
                )
            )
        result.pop("doc_records", None)
        print(json.dumps(result, indent=2))
        return 0

    outcomes = asyncio.run(_run_check(args.tenant_id, args.questions))
    report = as_report(args.tenant_id, outcomes)
    print(report)
    if args.report:
        args.report.write_text(report, encoding="utf-8")
    if any(o.result == "LEAKED" for o in outcomes):
        print("Someone was shown a document they may not see.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
