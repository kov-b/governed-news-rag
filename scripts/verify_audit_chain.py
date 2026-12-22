"""Verify tamper-evident SHA-256 hash chain across `audit_log` via `app_auditor` (§P7.3)."""

from __future__ import annotations

import asyncio
import json

import psycopg

from gdelt_intel.config import Settings
from gdelt_intel.governance.audit_chain import verify_audit_chain


async def _run() -> int:
    settings = Settings()
    async with await psycopg.AsyncConnection.connect(
        settings.database_url_auditor.get_secret_value()
    ) as conn:
        report = await verify_audit_chain(conn)
    payload = {
        "intact": report.intact,
        "total_rows": report.total_rows,
        "hashed_rows": report.hashed_rows,
        "legacy_unhashed_rows": report.legacy_unhashed_rows,
        "broken_row_ids": report.broken_row_ids,
        "latest_row_id": report.latest_row_id,
        "latest_row_hash": report.latest_row_hash,
    }
    print(json.dumps(payload, indent=2))
    return 0 if report.intact else 1


def main() -> int:
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
