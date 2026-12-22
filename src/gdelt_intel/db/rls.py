"""Transaction-local PostgreSQL Row-Level Security context helper (§S3.2, Invariant S3)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg

from gdelt_intel.auth.context import RequestAuthContext, allowed_roles


@asynccontextmanager
async def tenant_tx(
    conn: psycopg.AsyncConnection[object],
    ctx: RequestAuthContext,
) -> AsyncIterator[psycopg.AsyncConnection[object]]:
    """Open a transaction and set transaction-local RLS GUCs with `set_config(..., true)`.

    Never uses session-level SET so pooled connections return clean across tenants.
    """
    roles_csv = ",".join(allowed_roles(ctx.role))
    async with conn.transaction():
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT set_config('app.tenant_id', %s, true), "
                "set_config('app.allowed_roles', %s, true)",
                (ctx.tenant_id, roles_csv),
            )
        yield conn
