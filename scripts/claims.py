#!/usr/bin/env python3
"""Verify, lint, and strip machine-checked numeric claims in Markdown documents."""

from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

# Matches <display>[src:<expr>] with optional single space before [src:...]; supports [i] indices.
# The tag may sit in an HTML comment, <display><!--[src:<expr>]-->, so a reader sees only the
# number.
CLAIM_RE = re.compile(
    r"(?P<display>"
    r"(?:[+\-\u2212]?\$\s*\d[\d,]*(?:\.\d+)?)"
    r"|"
    r"(?:[+\-\u2212]?\d[\d,]*(?:\.\d+)?(?:\s?(?:%|pp|ms|s|\u00d7))?)"
    r")\s?(?:<!--)?\[src:(?P<expr>(?:[^\[\]]|\[\d+\])+)\](?:-->)?"
)

SRC_TAG_RE = re.compile(r"(?:<!--)?\[src:(?:[^\[\]]|\[\d+\])+\](?:-->)?")

# Matches untagged numbers with units for `lint`
LINT_RE = re.compile(
    r"(?:"
    r"[+\-\u2212]?\$\s*\d[\d,]*(?:\.\d+)?"
    r"|"
    r"[+\-\u2212]?\d[\d,]*(?:\.\d+)?\s*(?:%|pp|ms|\u00d7)(?![A-Za-z])"
    r"|"
    r"[+\-\u2212]?\d[\d,]*(?:\.\d+)?\s+s(?![A-Za-z])"
    r")"
)

EXEMPT_LINT_RE = re.compile(
    r"^95%\s+(?:CI|upper bound|confidence)\b",
    re.IGNORECASE,
)

# A name may have spaces in it, such as "two lanes"
PATH_TOKEN_RE = re.compile(r"([A-Za-z0-9_+-]+(?: [A-Za-z0-9_+-]+)*)|\[(\d+)\]")
REL_EXPR_RE = re.compile(r"^rel\(\s*(?P<a>[^,]+?)\s*,\s*(?P<b>[^)]+?)\s*\)$")


def strip_ignored_regions(text: str) -> str:
    """Replace fenced/indented code, inline code, and claims:ignore blocks with spaces."""
    out_lines: list[str] = []
    in_fence = False
    fence_char = ""
    in_ignore = False

    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        if not in_ignore and (stripped.startswith("```") or stripped.startswith("~~~")):
            marker = stripped[:3]
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                out_lines.append(
                    " " * len(line.rstrip("\r\n")) + ("\n" if line.endswith("\n") else "")
                )
                continue
            if marker[0] == fence_char:
                in_fence = False
                fence_char = ""
                out_lines.append(
                    " " * len(line.rstrip("\r\n")) + ("\n" if line.endswith("\n") else "")
                )
                continue

        if in_fence:
            out_lines.append(" " * len(line.rstrip("\r\n")) + ("\n" if line.endswith("\n") else ""))
            continue

        if "<!-- claims:ignore -->" in line:
            in_ignore = True
            out_lines.append(" " * len(line.rstrip("\r\n")) + ("\n" if line.endswith("\n") else ""))
            continue
        if "<!-- /claims:ignore -->" in line:
            in_ignore = False
            out_lines.append(" " * len(line.rstrip("\r\n")) + ("\n" if line.endswith("\n") else ""))
            continue
        if in_ignore:
            out_lines.append(" " * len(line.rstrip("\r\n")) + ("\n" if line.endswith("\n") else ""))
            continue

        if line.startswith("    ") or line.startswith("\t"):
            out_lines.append(" " * len(line.rstrip("\r\n")) + ("\n" if line.endswith("\n") else ""))
            continue

        # Mask inline `code spans` while preserving string indices
        masked = re.sub(r"`[^`\n]+`", lambda m: " " * len(m.group(0)), line)
        out_lines.append(masked)

    return "".join(out_lines)


def resolve_json_path(root: Path, ref: str) -> Decimal:
    """Resolve `rel/path.json#a.b[0].c` into a Decimal."""
    if "#" not in ref:
        raise ValueError(f"Missing '#' JSON path separator in {ref!r}")
    file_part, json_part = ref.split("#", 1)
    json_file = root / file_part.strip()
    if not json_file.is_file():
        raise FileNotFoundError(f"Referenced JSON file not found: {file_part.strip()}")
    data: Any = json.loads(json_file.read_text(encoding="utf-8"))

    current: Any = data
    for segment in json_part.strip().split("."):
        if not segment:
            raise ValueError(f"Empty segment in JSON path {json_part!r}")
        for match in PATH_TOKEN_RE.finditer(segment):
            key_tok, idx_tok = match.groups()
            if key_tok is not None:
                if not isinstance(current, dict) or key_tok not in current:
                    raise KeyError(f"Key {key_tok!r} not found in {ref!r}")
                current = current[key_tok]
            elif idx_tok is not None:
                idx = int(idx_tok)
                if not isinstance(current, list) or idx >= len(current):
                    raise IndexError(f"Index [{idx}] out of range in {ref!r}")
                current = current[idx]

    if isinstance(current, bool) or not isinstance(current, (int, float, str)):
        raise ValueError(f"JSON value at {ref!r} is not numeric: {current!r}")
    try:
        return Decimal(str(current))
    except InvalidOperation as exc:
        raise ValueError(f"Non-numeric value at {ref!r}: {current!r}") from exc


def evaluate_expression(root: Path, expr: str) -> tuple[Decimal, str]:
    """Evaluate a claim expression and return (value, expr_kind)."""
    expr_s = expr.strip()
    rel_match = REL_EXPR_RE.match(expr_s)
    if rel_match:
        a = resolve_json_path(root, rel_match.group("a"))
        b = resolve_json_path(root, rel_match.group("b"))
        if b == 0:
            raise ZeroDivisionError(f"Division by zero in rel(): {expr_s}")
        return ((a - b) / b), "rel"

    # Support binary subtraction or division: `<ref1> - <ref2>` or `<ref1> / <ref2>`
    for op, kind in ((" - ", "diff"), (" / ", "ratio")):
        if op in expr_s:
            left_ref, right_ref = expr_s.split(op, 1)
            left = resolve_json_path(root, left_ref)
            right = resolve_json_path(root, right_ref)
            if kind == "diff":
                return (left - right), "diff"
            if right == 0:
                raise ZeroDivisionError(f"Division by zero in ratio: {expr_s}")
            return (left / right), "ratio"

    return resolve_json_path(root, expr_s), "value"


def parse_display(display: str) -> tuple[Decimal, int, str, str]:
    """Parse displayed claim into (numeric_value, decimal_places, unit, explicit_sign)."""
    raw = display.strip()
    sign = ""
    if raw.startswith("+"):
        sign = "+"
        raw = raw[1:].strip()
    elif raw.startswith("-") or raw.startswith("\u2212"):
        sign = "-"
        raw = raw[1:].strip()

    unit = ""
    if raw.startswith("$"):
        unit = "$"
        raw = raw[1:].strip()
    else:
        for suffix in ("pp", "ms", "%", "\u00d7", "s"):
            if raw.endswith(suffix):
                unit = suffix
                raw = raw[: -len(suffix)].strip()
                break

    cleaned = raw.replace(",", "")
    if "." in cleaned:
        decimals = len(cleaned.split(".", 1)[1])
    else:
        decimals = 0

    value = Decimal(cleaned)
    if sign == "-":
        value = -value
    return value, decimals, unit, sign


def verify_file(root: Path, md_path: Path) -> list[str]:
    """Verify all [src:...] claims in a Markdown file. Returns list of errors."""
    text = md_path.read_text(encoding="utf-8")
    masked = strip_ignored_regions(text)
    errors: list[str] = []

    for match in CLAIM_RE.finditer(masked):
        display = match.group("display")
        expr = match.group("expr")
        line_no = masked.count("\n", 0, match.start()) + 1

        try:
            disp_val, decimals, unit, sign = parse_display(display)
            stored_val, expr_kind = evaluate_expression(root, expr)
        except Exception as exc:
            errors.append(f"{md_path}:{line_no}: {display}[src:{expr}] -> {exc}")
            continue

        expected = stored_val
        if unit == "%":
            if expr_kind == "rel" or abs(stored_val) <= Decimal("1"):
                expected = stored_val * Decimal("100")
        elif unit == "pp":
            expected = stored_val * Decimal("100")

        quant = Decimal("1") if decimals == 0 else Decimal(f"1e-{decimals}")
        rounded_expected = expected.quantize(quant, rounding=ROUND_HALF_UP)

        if sign == "+" and rounded_expected < 0:
            errors.append(
                f"{md_path}:{line_no}: sign mismatch for {display}[src:{expr}] "
                f"(expected {rounded_expected})"
            )
            continue
        if sign == "-" and rounded_expected > 0:
            errors.append(
                f"{md_path}:{line_no}: sign mismatch for {display}[src:{expr}] "
                f"(expected {rounded_expected})"
            )
            continue

        if rounded_expected != disp_val:
            errors.append(
                f"{md_path}:{line_no}: mismatch {display}[src:{expr}] -> "
                f"displayed {disp_val}, stored {expected} (rounded {rounded_expected})"
            )

    # Also detect orphan [src:...] tags that lacked a valid numeric prefix
    claim_ends = {m.end() for m in CLAIM_RE.finditer(masked)}
    for tag_match in SRC_TAG_RE.finditer(masked):
        start = tag_match.start()
        if tag_match.end() not in claim_ends:
            line_no = masked.count("\n", 0, start) + 1
            errors.append(f"{md_path}:{line_no}: malformed claim before {tag_match.group(0)}")

    return errors


def lint_file(md_path: Path) -> list[str]:
    """Flag untagged numbers carrying units outside code and claims:ignore regions."""
    text = md_path.read_text(encoding="utf-8")
    masked = strip_ignored_regions(text)
    claimed_spans = [m.span() for m in CLAIM_RE.finditer(masked)]
    # Also mask out [src:...] tag bodies so contents inside tags are never linted
    tag_spans = [m.span() for m in SRC_TAG_RE.finditer(masked)]

    errors: list[str] = []
    for match in LINT_RE.finditer(masked):
        m_start, m_end = match.span()
        if any(cs <= m_start and m_end <= ce for cs, ce in claimed_spans):
            continue
        if any(ts <= m_start and m_end <= te for ts, te in tag_spans):
            continue
        snippet_after = masked[m_start : m_start + 40]
        if EXEMPT_LINT_RE.match(snippet_after):
            continue
        line_no = masked.count("\n", 0, m_start) + 1
        errors.append(f"{md_path}:{line_no}: untagged numeric measurement {match.group(0)!r}")
    return errors


def strip_file(root: Path, md_path: Path) -> str:
    """Verify claims in md_path and return text with [src:...] tags removed."""
    errors = verify_file(root, md_path)
    if errors:
        raise ValueError("\n".join(errors))
    text = md_path.read_text(encoding="utf-8")
    return re.sub(r"\s?(?:<!--)?\[src:(?:[^\[\]]|\[\d+\])+\](?:-->)?", "", text)


def _expand_files(raw_paths: list[str]) -> list[Path]:
    paths: list[Path] = []
    for item in raw_paths:
        p = Path(item)
        if p.is_file():
            paths.append(p)
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify, lint, and strip sourced Markdown claims.")
    parser.add_argument("command", choices=["verify", "lint", "strip"])
    parser.add_argument("files", nargs="+", help="Markdown file paths")
    parser.add_argument("--root", type=Path, default=Path("."), help="Repository root for paths")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    files = _expand_files(args.files)
    if not files:
        print("No matching files provided.", file=sys.stderr)
        return 1

    if args.command == "verify":
        all_errors: list[str] = []
        for path in files:
            all_errors.extend(verify_file(root, path))
        if all_errors:
            for err in all_errors:
                print(err, file=sys.stderr)
            return 1
        print(f"claims verify passed ({len(files)} file(s)).")
        return 0

    if args.command == "lint":
        all_errors = []
        for path in files:
            all_errors.extend(lint_file(path))
        if all_errors:
            for err in all_errors:
                print(err, file=sys.stderr)
            return 1
        print(f"claims lint passed ({len(files)} file(s)).")
        return 0

    # strip (single file)
    if len(files) != 1:
        print("strip expects exactly one Markdown file.", file=sys.stderr)
        return 1
    try:
        stripped = strip_file(root, files[0])
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(stripped, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
