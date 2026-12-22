"""15-minute GDELT UTC slot arithmetic and PostgreSQL slot-ledger persistence."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any, Literal, Protocol

import psycopg

SlotStatus = Literal["ok", "missing_retry", "missing_permanent"]
SLOT_INTERVAL = dt.timedelta(minutes=15)
GAP_EXPIRY = dt.timedelta(hours=24)


@dataclass(frozen=True, slots=True)
class SlotEntry:
    """Tracked ingestion state for a single 15-minute GDELT slot."""

    slot_ts: dt.datetime
    status: SlotStatus
    attempts: int = 1
    bytes_downloaded: int = 0
    md5_ok: bool = False
    rows: int = 0


def floor_to_slot(ts: dt.datetime) -> dt.datetime:
    """Floor an aware UTC timestamp to the nearest 15-minute GDELT boundary."""
    utc_ts = ts.astimezone(dt.UTC)
    floored_min = (utc_ts.minute // 15) * 15
    return utc_ts.replace(minute=floored_min, second=0, microsecond=0)


def parse_slot_ts(token: str) -> dt.datetime:
    """Parse a `YYYYMMDDHHMMSS` GDELT timestamp into an aware UTC datetime."""
    cleaned = token.strip()
    if len(cleaned) != 14 or not cleaned.isdigit():
        raise ValueError(f"Invalid GDELT slot timestamp: {token!r}")
    parsed = dt.datetime.strptime(cleaned, "%Y%m%d%H%M%S").replace(tzinfo=dt.UTC)
    return parsed


def format_slot_ts(ts: dt.datetime) -> str:
    """Format an aware UTC datetime as `YYYYMMDDHHMMSS`."""
    return ts.astimezone(dt.UTC).strftime("%Y%m%d%H%M%S")


def iter_backfill_slots(anchor_ts: dt.datetime, *, hours: int) -> list[dt.datetime]:
    """Return 15-minute UTC slot timestamps newest-to-oldest spanning `hours`."""
    if hours <= 0:
        raise ValueError("hours must be positive")
    start = floor_to_slot(anchor_ts)
    count = (hours * 60) // 15
    return [start - (i * SLOT_INTERVAL) for i in range(count)]


def build_slot_url(
    base_url: str, slot_ts: dt.datetime, feed: Literal["export", "mentions", "gkg"]
) -> str:
    """Build the canonical GDELT 2.0 archive URL respecting `.CSV.zip` vs `.csv.zip` casing."""
    base = base_url.rstrip("/") + "/"
    stamp = format_slot_ts(slot_ts)
    if feed == "gkg":
        return f"{base}{stamp}.gkg.csv.zip"
    return f"{base}{stamp}.{feed}.CSV.zip"


class SlotLedgerProtocol(Protocol):
    """Persistence contract for tracking GDELT 15-minute slots."""

    async def get(self, slot_ts: dt.datetime) -> SlotEntry | None: ...

    async def upsert(
        self,
        *,
        slot_ts: dt.datetime,
        status: SlotStatus,
        bytes_downloaded: int,
        md5_ok: bool,
        rows: int,
    ) -> SlotEntry: ...

    async def list_missing_retry(self) -> list[SlotEntry]: ...


class InMemorySlotLedger:
    """In-memory slot ledger for unit tests."""

    def __init__(self) -> None:
        self._entries: dict[dt.datetime, SlotEntry] = {}

    async def get(self, slot_ts: dt.datetime) -> SlotEntry | None:
        return self._entries.get(slot_ts.astimezone(dt.UTC))

    async def upsert(
        self,
        *,
        slot_ts: dt.datetime,
        status: SlotStatus,
        bytes_downloaded: int,
        md5_ok: bool,
        rows: int,
    ) -> SlotEntry:
        key = slot_ts.astimezone(dt.UTC)
        prev = self._entries.get(key)
        attempts = (prev.attempts + 1) if prev is not None else 1
        entry = SlotEntry(
            slot_ts=key,
            status=status,
            attempts=attempts,
            bytes_downloaded=bytes_downloaded,
            md5_ok=md5_ok,
            rows=rows,
        )
        self._entries[key] = entry
        return entry

    async def list_missing_retry(self) -> list[SlotEntry]:
        return sorted(
            (e for e in self._entries.values() if e.status == "missing_retry"),
            key=lambda e: e.slot_ts,
            reverse=True,
        )


class PostgresSlotLedger:
    """PostgreSQL-backed slot ledger operating on `ingestion_slots` as `app_writer`."""

    def __init__(self, conn: psycopg.AsyncConnection[Any]) -> None:
        self._conn = conn

    async def get(self, slot_ts: dt.datetime) -> SlotEntry | None:
        async with self._conn.cursor() as cur:
            await cur.execute(
                """
                SELECT slot_ts, status, attempts, bytes, md5_ok, rows
                FROM ingestion_slots
                WHERE slot_ts = %s
                """,
                (slot_ts.astimezone(dt.UTC),),
            )
            row = await cur.fetchone()
        if row is None:
            return None
        return SlotEntry(
            slot_ts=row[0],
            status=row[1],
            attempts=int(row[2]),
            bytes_downloaded=int(row[3]),
            md5_ok=bool(row[4]),
            rows=int(row[5]),
        )

    async def upsert(
        self,
        *,
        slot_ts: dt.datetime,
        status: SlotStatus,
        bytes_downloaded: int,
        md5_ok: bool,
        rows: int,
    ) -> SlotEntry:
        utc_ts = slot_ts.astimezone(dt.UTC)
        async with self._conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO ingestion_slots (
                    slot_ts, status, attempts, bytes, md5_ok, rows, updated_at
                )
                VALUES (%s, %s, 1, %s, %s, %s, now())
                ON CONFLICT (slot_ts) DO UPDATE SET
                    status = EXCLUDED.status,
                    attempts = ingestion_slots.attempts + 1,
                    bytes = GREATEST(ingestion_slots.bytes, EXCLUDED.bytes),
                    md5_ok = EXCLUDED.md5_ok,
                    rows = GREATEST(ingestion_slots.rows, EXCLUDED.rows),
                    updated_at = now()
                RETURNING slot_ts, status, attempts, bytes, md5_ok, rows
                """,
                (utc_ts, status, bytes_downloaded, md5_ok, rows),
            )
            row = await cur.fetchone()
        if row is None:
            raise RuntimeError("UPSERT into ingestion_slots returned no row")
        return SlotEntry(
            slot_ts=row[0],
            status=row[1],
            attempts=int(row[2]),
            bytes_downloaded=int(row[3]),
            md5_ok=bool(row[4]),
            rows=int(row[5]),
        )

    async def list_missing_retry(self) -> list[SlotEntry]:
        async with self._conn.cursor() as cur:
            await cur.execute(
                """
                SELECT slot_ts, status, attempts, bytes, md5_ok, rows
                FROM ingestion_slots
                WHERE status = 'missing_retry'
                ORDER BY slot_ts DESC
                """
            )
            rows = await cur.fetchall()
        return [
            SlotEntry(
                slot_ts=r[0],
                status=r[1],
                attempts=int(r[2]),
                bytes_downloaded=int(r[3]),
                md5_ok=bool(r[4]),
                rows=int(r[5]),
            )
            for r in rows
        ]
