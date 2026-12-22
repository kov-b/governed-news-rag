"""Robots.txt-respecting URL list connector and folder role-map discovery."""

from __future__ import annotations

import ipaddress
import urllib.robotparser
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from gdelt_intel.auth.context import Role
from onboarding.parsers import SUPPORTED_EXTENSIONS, ParsedDocument, parse_bytes

DEFAULT_ROLE_MAP: dict[str, Role] = {
    "public": "public",
    "analyst": "analyst",
    "restricted": "restricted",
}


def is_safe_public_url(url: str) -> bool:
    """Reject non-HTTP(S) URLs and obvious loopback/private/link-local SSRF targets."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.strip().lower()
    if host == "localhost" or host.endswith((".local", ".internal", ".localhost")):
        return False
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_reserved
        or addr.is_multicast
    )


def _infer_url_filename(url: str, content_type: str) -> str:
    parsed = urlparse(url)
    name = Path(parsed.path).name
    if Path(name).suffix.lower() in SUPPORTED_EXTENSIONS:
        return name
    low_ct = content_type.lower()
    if "html" in low_ct:
        return f"{name or 'page'}.html"
    if "pdf" in low_ct:
        return f"{name or 'doc'}.pdf"
    if "markdown" in low_ct:
        return f"{name or 'doc'}.md"
    return f"{name or 'doc'}.txt"


class ConnectorFetchResult(BaseModel):
    """Outcome summary returned by `RobotsRespectingUrlConnector.fetch_urls`."""

    fetched: list[ParsedDocument] = Field(default_factory=list)
    skipped_robots: list[str] = Field(default_factory=list)
    skipped_unsafe: list[str] = Field(default_factory=list)
    errors: list[dict[str, str]] = Field(default_factory=list)


class RobotsRespectingUrlConnector:
    """Async URL list connector enforcing SSRF checks, byte caps, and `robots.txt`."""

    def __init__(
        self,
        *,
        user_agent: str = "GDELTIntelOnboardingBot/1.0",
        max_bytes: int = 65_536,
        timeout_sec: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._user_agent = user_agent
        self._max_bytes = max(1024, max_bytes)
        self._timeout_sec = timeout_sec
        self._transport = transport
        self._robots_cache: dict[str, urllib.robotparser.RobotFileParser] = {}

    async def _load_robots(
        self,
        client: httpx.AsyncClient,
        origin: str,
    ) -> urllib.robotparser.RobotFileParser:
        cached = self._robots_cache.get(origin)
        if cached is not None:
            return cached
        parser = urllib.robotparser.RobotFileParser()
        robots_url = f"{origin}/robots.txt"
        parser.set_url(robots_url)
        try:
            resp = await client.get(robots_url)
            if resp.status_code == 200:
                parser.parse(resp.text.splitlines())
            elif resp.status_code in {401, 403}:
                parser.parse(["User-agent: *", "Disallow: /"])
            else:
                parser.parse(["User-agent: *", "Allow: /"])
        except httpx.HTTPError:
            parser.parse(["User-agent: *", "Allow: /"])
        self._robots_cache[origin] = parser
        return parser

    async def fetch_urls(
        self,
        urls: Sequence[str],
        *,
        access_role: Role = "public",
    ) -> ConnectorFetchResult:
        """Fetch and parse allowed URLs while respecting each origin's `robots.txt`."""
        result = ConnectorFetchResult()
        client_kwargs: dict[str, Any] = {
            "timeout": self._timeout_sec,
            "follow_redirects": False,
            "headers": {"User-Agent": self._user_agent},
        }
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        async with httpx.AsyncClient(**client_kwargs) as client:
            for url in urls:
                if not is_safe_public_url(url):
                    result.skipped_unsafe.append(url)
                    continue
                parsed = urlparse(url)
                origin = f"{parsed.scheme}://{parsed.netloc}"
                rp = await self._load_robots(client, origin)
                if not rp.can_fetch(self._user_agent, url):
                    result.skipped_robots.append(url)
                    continue
                try:
                    resp = await client.get(url)
                    resp.raise_for_status()
                    raw = resp.content[: self._max_bytes]
                    fname = _infer_url_filename(url, resp.headers.get("content-type", "text/plain"))
                    doc = parse_bytes(
                        fname,
                        raw,
                        source_uri=url,
                        access_role=access_role,
                    )
                    result.fetched.append(doc)
                except (httpx.HTTPError, ValueError) as exc:
                    result.errors.append({"url": url, "error": str(exc)})
        return result


def discover_folder_documents(
    root: Path,
    *,
    default_role: Role = "analyst",
    role_map: dict[str, Role] | None = None,
) -> list[tuple[Path, Role]]:
    """Discover supported files under `root` mapped by folder-prefix ACL rules."""
    resolved_map: dict[str, Role] = {**DEFAULT_ROLE_MAP, **(role_map or {})}
    discovered: list[tuple[Path, Role]] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        rel_parts = path.relative_to(root).parts
        assigned: Role = default_role
        if len(rel_parts) >= 2:
            prefix = rel_parts[0].lower()
            assigned = resolved_map.get(prefix, default_role)
        discovered.append((path, assigned))
    return discovered
