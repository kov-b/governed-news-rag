"""Show the part of a passage that fits the question, not simply its beginning.

A page of a company memo is about five times longer than what a tool result should carry. Cutting
it after the first few hundred characters often removed the very sentence that was asked for.
"""

from __future__ import annotations

import re

from gdelt_intel.retrieval.exact import extract_identifiers

_BREAK_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z*#|(\[])|\n+")
_WORD_RE = re.compile(r"[a-z0-9]{4,}")


def best_excerpt(text: str, query: str, *, limit: int) -> str:
    """Return up to `limit` characters around the sentence that has most in common with `query`."""
    if len(text) <= limit:
        return text
    pieces = [p for p in _BREAK_RE.split(text) if p and p.strip()]
    wanted = set(_WORD_RE.findall(query.lower()))
    identifiers = extract_identifiers(query)

    def score(piece: str) -> int:
        shared = len(wanted & set(_WORD_RE.findall(piece.lower())))
        return shared + 10 * sum(i in piece for i in identifiers)

    first = last = max(range(len(pieces)), key=lambda i: (score(pieces[i]), -i))
    size = len(pieces[first])
    while True:
        after = len(pieces[last + 1]) + 1 if last + 1 < len(pieces) else None
        before = len(pieces[first - 1]) + 1 if first > 0 else None
        if after is not None and size + after <= limit - 4:
            last, size = last + 1, size + after
        elif before is not None and size + before <= limit - 4:
            first, size = first - 1, size + before
        else:
            break
    excerpt = "\n".join(pieces[first : last + 1])[: limit - 4]
    start = "… " if first > 0 else ""
    end = " …" if last + 1 < len(pieces) else ""
    return f"{start}{excerpt}{end}"
