"""Async psycopg 3 connection pools managed via FastAPI application lifespan."""

from __future__ import annotations

from psycopg_pool import AsyncConnectionPool

from gdelt_intel.config import Settings


class DatabasePools:
    """Holds separate least-privilege reader and writer async connection pools."""

    def __init__(self, settings: Settings) -> None:
        timeout_opt = f"-c statement_timeout={settings.db_statement_timeout_ms}"
        conn_kwargs = {"options": timeout_opt}
        self.reader: AsyncConnectionPool = AsyncConnectionPool(
            conninfo=settings.database_url.get_secret_value(),
            min_size=settings.db_pool_min,
            max_size=settings.db_pool_max,
            timeout=settings.db_pool_timeout_sec,
            open=False,
            kwargs=conn_kwargs,
        )
        self.writer: AsyncConnectionPool = AsyncConnectionPool(
            conninfo=settings.database_url_writer.get_secret_value(),
            min_size=settings.db_pool_min,
            max_size=settings.db_pool_max,
            timeout=settings.db_pool_timeout_sec,
            open=False,
            kwargs=conn_kwargs,
        )

    async def open(self) -> None:
        """Open both async pools (called strictly inside app lifespan startup)."""
        await self.reader.open(wait=True)
        await self.writer.open(wait=True)

    async def close(self) -> None:
        """Close both async pools (called strictly inside app lifespan shutdown)."""
        await self.reader.close()
        await self.writer.close()
