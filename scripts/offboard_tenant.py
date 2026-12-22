"""CLI to offboard a tenant across Postgres, checkpoints, artifacts, and Redis (§P7.7)."""

from __future__ import annotations

import argparse
import asyncio
import json

import psycopg
import redis.asyncio as aioredis

from gdelt_intel.config import Settings
from gdelt_intel.governance.tenants import offboard_tenant


async def _run(args: argparse.Namespace) -> int:
    settings = Settings()
    redis_client = aioredis.from_url(settings.redis_url.get_secret_value(), decode_responses=True)
    try:
        async with await psycopg.AsyncConnection.connect(
            settings.database_url_maint.get_secret_value()
        ) as conn:
            res = await offboard_tenant(
                conn,
                tenant_id=args.tenant_id,
                redis_client=redis_client,
                delete_tenant_row=not args.keep_tenant_row,
            )
    finally:
        await redis_client.aclose()
    print(json.dumps(res, indent=2))
    return 0 if int(res["remaining_rows"]) == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Erase all data for a tenant (§P7.7).")
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--keep-tenant-row", action="store_true")
    return asyncio.run(_run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
