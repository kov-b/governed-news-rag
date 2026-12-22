"""Lightweight PII detector and redactor for tenant document ingestion (§P7.8)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

PiiKind = Literal["email", "phone", "iban"]
PiiPolicy = Literal["flag", "redact", "reject"]

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,4})?\b")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}[\s.-]?(?:\(\d{2,4}\)[\s.-]?|\d{2,4}[\s.-]?)\d{3,4}[\s.-]?\d{4}"
    r"|(?:\(\d{3}\)\s*|\d{3}[\s.-])\d{3}[\s.-]\d{4})(?!\w)"
)

_REPLACEMENTS: dict[PiiKind, str] = {
    "email": "[REDACTED_EMAIL]",
    "phone": "[REDACTED_PHONE]",
    "iban": "[REDACTED_IBAN]",
}


@dataclass(frozen=True)
class PiiFinding:
    """Single detected PII occurrence without exposing full raw value in reports."""

    kind: PiiKind
    start: int
    end: int
    masked_preview: str


def _mask(raw: str) -> str:
    clean = raw.strip()
    if len(clean) <= 4:
        return "***"
    return f"{clean[:2]}***{clean[-2:]}"


def scan_pii(text: str) -> list[PiiFinding]:
    """Scan input text for email addresses, phone numbers, and IBAN-like identifiers."""
    findings: list[PiiFinding] = []
    patterns: tuple[tuple[PiiKind, re.Pattern[str]], ...] = (
        ("email", _EMAIL_RE),
        ("iban", _IBAN_RE),
        ("phone", _PHONE_RE),
    )
    for kind, pattern in patterns:
        for match in pattern.finditer(text):
            raw = match.group(0)
            if kind == "iban":
                compact = raw.replace(" ", "")
                if len(compact) < 15 or len(compact) > 34:
                    continue
            findings.append(
                PiiFinding(
                    kind=kind,
                    start=match.start(),
                    end=match.end(),
                    masked_preview=_mask(raw),
                )
            )
    findings.sort(key=lambda item: (item.start, item.end))
    return findings


def redact_pii(text: str) -> tuple[str, list[PiiFinding]]:
    """Replace detected email, phone, and IBAN occurrences with safe placeholders."""
    findings = scan_pii(text)
    if not findings:
        return text, []

    parts: list[str] = []
    cursor = 0
    for f in findings:
        if f.start < cursor:
            continue
        parts.append(text[cursor : f.start])
        parts.append(_REPLACEMENTS[f.kind])
        cursor = f.end
    parts.append(text[cursor:])
    return "".join(parts), findings
