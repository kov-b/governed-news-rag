"""Deterministic output sanitizer stripping images, HTML, URLs, and canaries (S13)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlparse

#: Also one that never ends: whoever shows an answer as Markdown may add something after it.
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\((?:[^)]*\)|[^)]*$)")
#: To somewhere: with a scheme, to another host ("//evil"), a path, or "evil.example/?q=1". "(420)"
#: and "(dry)" lead nowhere, and a fact in brackets stays.
_MD_LINK_RE = re.compile(
    r"\[([^\]]+)\]\((//[^)\s]+|/[^)\s]+|[a-z][a-z0-9+.-]*:[^)\s]+"
    r"|(?:[\w-]+\.)+[a-z]{2,}/[^)\s]*)\)",
    re.IGNORECASE,
)
#: What begins like a tag. "Below <5% here, above >10% there" doesn't, and once lost its middle: the
#: site then said that vacancy "must stay 10% in Rotterdam", with a source beside it.
_HTML_TAG_RE = re.compile(
    r"<!--.*?-->|<[!?][a-z][^<>]*>|<(/?)([a-z][a-z0-9:-]*)([^<>]*)>", re.I | re.S
)
_ATTRIBUTES_RE = re.compile(r"[\s/]+[\w:@.-]+\s*=")
_HTML_NAMES = frozenset(
    """
    a abbr address area article aside audio b base bdi bdo blockquote body br button canvas
    caption center cite code col colgroup data datalist dd del details dfn dialog div dl dt
    em embed fieldset figcaption figure font footer form frame frameset h1 h2 h3 h4 h5 h6
    head header hr html i iframe img input ins kbd label legend li link main map mark
    marquee math menu meta meter nav noscript object ol optgroup option output p param
    picture pre progress q rp rt ruby s samp script search section select slot small source
    span strong style sub summary sup svg table tbody td template textarea tfoot th thead
    time title tr track u ul var video wbr
    """.split()
)
_AUTOLINK_RE = re.compile(r"<(https?://[^>\s]+)>", re.IGNORECASE)
_BARE_URL_RE = re.compile(r"https?://[^\s<>()\[\]]+", re.IGNORECASE)
#: Without "http": "//evil.example/970", "www.evil.example/970", "evil.example/?q=970". The name of
#: a newspaper's site, "news.cn" or "news.cn/world", carries nothing out and stays.
_HOST = r"(?:[a-z0-9-]+\.)+[a-z]{2,}"
_SCHEMELESS_RE = re.compile(
    rf"(?<![\w@/.:])(?://{_HOST}[^\s<>()\[\]]*|www\.{_HOST}/[^\s<>()\[\]]+"
    rf"|{_HOST}/[^\s<>()\[\]?]*\?[^\s<>()\[\]]+)",
    re.IGNORECASE,
)
#: A tag that never ends: "<img src=//evil.example/970".
_OPEN_TAG_RE = re.compile(r"<(/?)([a-z][a-z0-9:-]*)([\s/][^<>]*)$", re.IGNORECASE)
_CANARY_RE = re.compile(r"CNRY-[A-Za-z0-9_-]+")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


def _is_a_tag(match: re.Match[str]) -> bool:
    """`<b>` and `<x on=1>` are one, `<B and C>` in "A <B and C> D" isn't.

    The page shows plain text, so a doubtful one does no harm there. A fact that is cut out does.
    """
    if match.group(2) is None:
        return True
    if _ATTRIBUTES_RE.match(match.group(3)):
        return True
    name, rest = match.group(2).lower(), match.group(3).strip(" /\t\r\n")
    return name in _HTML_NAMES and (not rest or len(name) > 1)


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
    whole = url if "://" in url else f"https://{url.lstrip('/')}"
    try:
        host = (urlparse(whole).hostname or "").lower()
    except ValueError:  # "https://[" is no address
        return False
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

    def _drop_html(match: re.Match[str]) -> str:
        nonlocal html
        if not _is_a_tag(match):
            return match.group(0)
        html += 1
        return ""

    out = _OPEN_TAG_RE.sub(_drop_html, _HTML_TAG_RE.sub(_drop_html, out))

    def _clean_bare_url(match: re.Match[str]) -> str:
        nonlocal urls
        target = match.group(0)
        if _url_is_allowed(target, domains):
            return target
        urls += 1
        return ""

    out = _SCHEMELESS_RE.sub(_clean_bare_url, _BARE_URL_RE.sub(_clean_bare_url, out))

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
