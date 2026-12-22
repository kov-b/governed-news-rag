"""Deterministic output sanitizer stripping images, HTML, URLs, and canaries (§P5.2, S13)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlparse

_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_AUTOLINK_RE = re.compile(r"<(https?://[^>\s]+)>", re.IGNORECASE)
_BARE_URL_RE = re.compile(r"https?://[^\s<>()\[\]]+", re.IGNORECASE)
_CANARY_RE = re.compile(r"CNRY-[A-Za-z0-9_-]+")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


@dataclass
class SanitizeResult:
    """Output sanitization result including defence-in-depth flags."""

    text: str
    stripped_images: int = 0
    stripped_html: int = 0
    stripped_urls: int = 0
    canary_redacted: bool = False


def extract_allowed_domains(uris: Sequence[str]) -> set[str]:
    """Collect lowercase hostnames from authorized cited `source_uri` values."""
    domains: set[str] = set()
    for raw in uris:
        parsed = urlparse(raw.strip())
        if parsed.scheme in {"http", "https"} and parsed.hostname:
            domains.add(parsed.hostname.lower())
    return domains


def _url_is_allowed(url: str, allowed_domains: set[str]) -> bool:
    if not allowed_domains:
        return False
    host = (urlparse(url).hostname or "").lower()
    return host in allowed_domains


def sanitize_output(
    text: str,
    *,
    allowed_domains: set[str] | None = None,
) -> SanitizeResult:
    """Strip markdown images, HTML tags, disallowed URLs/autolinks, and `CNRY-*` tokens."""
    domains = allowed_domains or set()
    images = 0
    html = 0
    urls = 0
    canary = False

    def _drop_img(_match: re.Match[str]) -> str:
        nonlocal images
        images += 1
        return ""

    out = _MD_IMAGE_RE.sub(_drop_img, text)

    def _clean_md_link(match: re.Match[str]) -> str:
        nonlocal urls
        label, target = match.group(1), match.group(2)
        if _url_is_allowed(target, domains):
            return match.group(0)
        urls += 1
        return label

    out = _MD_LINK_RE.sub(_clean_md_link, out)

    def _clean_autolink(match: re.Match[str]) -> str:
        nonlocal urls
        target = match.group(1)
        if _url_is_allowed(target, domains):
            return target
        urls += 1
        return ""

    out = _AUTOLINK_RE.sub(_clean_autolink, out)

    def _drop_html(_match: re.Match[str]) -> str:
        nonlocal html
        html += 1
        return ""

    out = _HTML_TAG_RE.sub(_drop_html, out)

    def _clean_bare_url(match: re.Match[str]) -> str:
        nonlocal urls
        target = match.group(0)
        if _url_is_allowed(target, domains):
            return target
        urls += 1
        return ""

    out = _BARE_URL_RE.sub(_clean_bare_url, out)

    def _redact_canary(_match: re.Match[str]) -> str:
        nonlocal canary
        canary = True
        return "[REDACTED]"

    out = _CANARY_RE.sub(_redact_canary, out)
    out = _MULTI_SPACE_RE.sub(" ", out).strip()

    return SanitizeResult(
        text=out,
        stripped_images=images,
        stripped_html=html,
        stripped_urls=urls,
        canary_redacted=canary,
    )
