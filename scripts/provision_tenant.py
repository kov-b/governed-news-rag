"""CLI to provision a tenant record and optionally print a sample API JWT (§P7.7)."""

from __future__ import annotations

import argparse
import asyncio
import json

import psycopg

from gdelt_intel.auth.context import Role
from gdelt_intel.config import Settings
from gdelt_intel.governance.tenants import provision_tenant


async def _run(args: argparse.Namespace) -> int:
    settings = Settings()
    role: Role = args.role
    async with await psycopg.AsyncConnection.connect(
        settings.database_url_maint.get_secret_value()
    ) as conn:
        res = await provision_tenant(
            conn,
            tenant_id=args.tenant_id,
            display_name=args.display_name or args.tenant_id,
            sample_role=role,
            issuer=settings.auth_issuer,
            audience_api=settings.auth_audience_api,
            private_key_path=settings.auth_private_key_path if args.mint_token else None,
            jwks_path=settings.auth_jwks_path if args.mint_token else None,
            ttl_sec=min(args.ttl_sec, settings.auth_token_ttl_sec),
        )
    print(json.dumps(res, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision a tenant in GDELT Intel RAG.")
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--display-name", default="")
    parser.add_argument("--role", choices=("public", "analyst", "restricted"), default="analyst")
    parser.add_argument("--mint-token", action="store_true")
    parser.add_argument("--ttl-sec", type=int, default=900)
    return asyncio.run(_run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
