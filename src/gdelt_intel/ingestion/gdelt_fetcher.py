"""Async GDELT 2.0 downloader with MD5/size verification, backoff, walk-back, and gap filling."""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import random
import re
from dataclasses import dataclass, field
from typing import Literal

import httpx

from gdelt_intel.ingestion.slots import (
    GAP_EXPIRY,
    SLOT_INTERVAL,
    SlotLedgerProtocol,
    build_slot_url,
    parse_slot_ts,
)

FeedKind = Literal["export", "mentions", "gkg"]

_SLOT_URL_RE = re.compile(r"/(\d{14})\.(export|mentions|gkg)\.(?:CSV|csv)\.zip$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class LastUpdateEntry:
    """Single feed entry announced in GDELT `lastupdate.txt`."""

    size_bytes: int
    md5_hex: str
    url: str
    feed: FeedKind
    slot_ts: dt.datetime


@dataclass(frozen=True, slots=True)
class DownloadedFeed:
    """Verified raw zip payload for one slot feed."""

    slot_ts: dt.datetime
    feed: FeedKind
    url: str
    content: bytes
    md5_ok: bool


@dataclass(slots=True)
class FetchMetrics:
    """Aggregate download counters recorded into the ingestion funnel."""

    slots_attempted: int = 0
    slots_ok: int = 0
    slots_missing_retry: int = 0
    slots_missing_permanent: int = 0
    md5_failures: int = 0
    bytes_downloaded: int = 0
    walkbacks_triggered: int = 0
    downloaded: list[DownloadedFeed] = field(default_factory=list)


def parse_lastupdate(text: str) -> dict[FeedKind, LastUpdateEntry]:
    """Parse GDELT `lastupdate.txt` lines (`<size> <md5> <url>`)."""
    entries: dict[FeedKind, LastUpdateEntry] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 3:
            continue
        size_str, md5_hex, url = parts
        match = _SLOT_URL_RE.search(url)
        if not match:
            continue
        slot_ts = parse_slot_ts(match.group(1))
        feed_str = match.group(2).lower()
        feed: FeedKind
        if feed_str == "export":
            feed = "export"
        elif feed_str == "mentions":
            feed = "mentions"
        else:
            feed = "gkg"
        entries[feed] = LastUpdateEntry(
            size_bytes=int(size_str),
            md5_hex=md5_hex.lower(),
            url=url,
            feed=feed,
            slot_ts=slot_ts,
        )
    return entries


class Md5MismatchError(Exception):
    """Raised when downloaded payload size or MD5 differs from `lastupdate.txt`."""


class SlotUnavailableError(Exception):
    """Raised when a GDELT slot returns 404/5xx across all retry attempts."""


class GdeltFetcher:
    """Resilient async GDELT downloader handling CDN slot races and MD5 validation."""

    def __init__(
        self,
        *,
        client: httpx.AsyncClient,
        base_url: str,
        lastupdate_url: str,
        concurrency: int = 4,
        max_retries: int = 4,
        base_delay_sec: float = 2.0,
        jitter_ratio: float = 0.2,
    ) -> None:
        self._client = client
        self._base_url = base_url
        self._lastupdate_url = lastupdate_url
        self._sem = asyncio.Semaphore(concurrency)
        self._max_retries = max_retries
        self._base_delay_sec = base_delay_sec
        self._jitter_ratio = jitter_ratio

    async def fetch_lastupdate(self) -> dict[FeedKind, LastUpdateEntry]:
        """Download and parse `lastupdate.txt`."""
        resp = await self._client.get(self._lastupdate_url)
        resp.raise_for_status()
        return parse_lastupdate(resp.text)

    async def _download_with_retry(
        self,
        url: str,
        *,
        expected_size: int | None = None,
        expected_md5: str | None = None,
    ) -> bytes:
        for attempt in range(self._max_retries):
            try:
                async with self._sem:
                    resp = await self._client.get(url)
                if resp.status_code in (404, 429) or resp.status_code >= 500:
                    raise SlotUnavailableError(f"HTTP {resp.status_code} for {url}")
                resp.raise_for_status()
                data = resp.content
                if expected_size is not None and len(data) != expected_size:
                    raise Md5MismatchError(
                        f"Size mismatch for {url}: got {len(data)}, expected {expected_size}"
                    )
                if expected_md5 is not None:
                    actual_md5 = hashlib.md5(data, usedforsecurity=False).hexdigest().lower()
                    if actual_md5 != expected_md5.lower():
                        raise Md5MismatchError(
                            f"MD5 mismatch for {url}: got {actual_md5}, expected {expected_md5}"
                        )
                return data
            except (SlotUnavailableError, httpx.HTTPError) as exc:
                if attempt >= self._max_retries - 1:
                    raise SlotUnavailableError(str(exc)) from exc
                delay = self._base_delay_sec * (2**attempt)
                if self._jitter_ratio > 0:
                    delay += random.uniform(0.0, delay * self._jitter_ratio)  # noqa: S311
                await asyncio.sleep(delay)
        raise SlotUnavailableError(f"Exhausted retries for {url}")

    async def fetch_slot_export(
        self,
        *,
        slot_ts: dt.datetime,
        ledger: SlotLedgerProtocol,
        metrics: FetchMetrics,
        expected_size: int | None = None,
        expected_md5: str | None = None,
        url_override: str | None = None,
        walk_back_on_miss: bool = False,
    ) -> DownloadedFeed | None:
        """Fetch a slot's export zip, update `ledger`, and optionally walk back 15 minutes."""
        metrics.slots_attempted += 1
        url = url_override or build_slot_url(self._base_url, slot_ts, "export")
        try:
            content = await self._download_with_retry(
                url,
                expected_size=expected_size,
                expected_md5=expected_md5,
            )
            metrics.slots_ok += 1
            metrics.bytes_downloaded += len(content)
            feed = DownloadedFeed(
                slot_ts=slot_ts,
                feed="export",
                url=url,
                content=content,
                md5_ok=True,
            )
            metrics.downloaded.append(feed)
            await ledger.upsert(
                slot_ts=slot_ts,
                status="ok",
                bytes_downloaded=len(content),
                md5_ok=True,
                rows=0,
            )
            return feed
        except Md5MismatchError:
            metrics.md5_failures += 1
            metrics.slots_missing_retry += 1
            await ledger.upsert(
                slot_ts=slot_ts,
                status="missing_retry",
                bytes_downloaded=0,
                md5_ok=False,
                rows=0,
            )
            return None
        except SlotUnavailableError:
            metrics.slots_missing_retry += 1
            await ledger.upsert(
                slot_ts=slot_ts,
                status="missing_retry",
                bytes_downloaded=0,
                md5_ok=False,
                rows=0,
            )
            if walk_back_on_miss:
                prev_slot = slot_ts - SLOT_INTERVAL
                existing_prev = await ledger.get(prev_slot)
                if existing_prev is None or existing_prev.status != "ok":
                    metrics.walkbacks_triggered += 1
                    return await self.fetch_slot_export(
                        slot_ts=prev_slot,
                        ledger=ledger,
                        metrics=metrics,
                        walk_back_on_miss=False,
                    )
            return None

    async def fetch_optional_feed(
        self,
        *,
        slot_ts: dt.datetime,
        feed: Literal["mentions", "gkg"],
        expected_size: int | None = None,
        expected_md5: str | None = None,
        url_override: str | None = None,
    ) -> DownloadedFeed | None:
        """Fetch optional mentions or GKG payload for an already-selected slot."""
        url = url_override or build_slot_url(self._base_url, slot_ts, feed)
        try:
            content = await self._download_with_retry(
                url,
                expected_size=expected_size,
                expected_md5=expected_md5,
            )
            return DownloadedFeed(
                slot_ts=slot_ts,
                feed=feed,
                url=url,
                content=content,
                md5_ok=True,
            )
        except (Md5MismatchError, SlotUnavailableError):
            return None

    async def fill_gaps(
        self,
        *,
        ledger: SlotLedgerProtocol,
        metrics: FetchMetrics,
        now: dt.datetime | None = None,
    ) -> list[DownloadedFeed]:
        """Re-attempt `missing_retry` slots < 24 h old; expire older ones to `missing_permanent`."""
        current = (now or dt.datetime.now(dt.UTC)).astimezone(dt.UTC)
        pending = await ledger.list_missing_retry()
        recovered: list[DownloadedFeed] = []
        for entry in pending:
            if current - entry.slot_ts >= GAP_EXPIRY:
                metrics.slots_missing_permanent += 1
                await ledger.upsert(
                    slot_ts=entry.slot_ts,
                    status="missing_permanent",
                    bytes_downloaded=entry.bytes_downloaded,
                    md5_ok=entry.md5_ok,
                    rows=entry.rows,
                )
                continue
            feed = await self.fetch_slot_export(
                slot_ts=entry.slot_ts,
                ledger=ledger,
                metrics=metrics,
                walk_back_on_miss=False,
            )
            if feed is not None:
                recovered.append(feed)
        return recovered

    async def fetch_live(
        self,
        *,
        ledger: SlotLedgerProtocol,
        now: dt.datetime | None = None,
    ) -> FetchMetrics:
        """Process the latest announced slot (with walk-back) plus recoverable gaps."""
        metrics = FetchMetrics()
        latest = await self.fetch_lastupdate()
        export_entry = latest.get("export")
        if export_entry is not None:
            existing = await ledger.get(export_entry.slot_ts)
            if existing is None or existing.status != "ok":
                await self.fetch_slot_export(
                    slot_ts=export_entry.slot_ts,
                    ledger=ledger,
                    metrics=metrics,
                    expected_size=export_entry.size_bytes,
                    expected_md5=export_entry.md5_hex,
                    url_override=export_entry.url,
                    walk_back_on_miss=True,
                )
        await self.fill_gaps(ledger=ledger, metrics=metrics, now=now)
        return metrics
