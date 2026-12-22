#!/usr/bin/env python3
"""Verify that no forbidden personal names or personal emails exist in repo files or git log.

The names themselves are personal, so they are never written here: they come from the environment
(``PRIVACY_TERMS``, comma-separated; a repository secret in CI) or from ``.privacy-terms``, a
git-ignored file with one per line. With neither, the run says that names were not checked.
"""

from __future__ import annotations

import os
import pathlib
import re
import subprocess
import sys

ALLOWED_EMAIL_DOMAINS = frozenset(
    {
        "users.noreply.github.com",
        "example.com",
        "gdelt-intel.dev",
        "local.gdelt-intel.dev",
    }
)
# Exact non-personal addresses allowed anywhere, including git history: the AI co-author trailer
# ("Co-Authored-By: Claude ... <noreply@anthropic.com>") on commits made with Claude Code, and
# GitHub's own address as the committer of a merged pull request. Not whole domains.
ALLOWED_EMAILS = frozenset({"noreply@anthropic.com", "noreply@github.com"})
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
TERMS_FILE = ".privacy-terms"


def _forbidden_terms(repo_root: pathlib.Path) -> tuple[str, ...]:
    listed = os.environ.get("PRIVACY_TERMS", "").split(",")
    path = repo_root / TERMS_FILE
    if path.is_file():
        listed += path.read_text(encoding="utf-8").splitlines()
    return tuple(sorted({term.strip().lower() for term in listed if term.strip()}))


def _scan_text(label: str, text: str, terms: tuple[str, ...]) -> list[str]:
    findings: list[str] = []
    lowered = text.lower()
    # the term is not printed: a CI log is public
    if any(term in lowered for term in terms):
        findings.append(f"{label}: contains a forbidden personal name")
    for match in EMAIL_RE.finditer(text):
        domain = match.group(1).lower()
        if match.group(0).lower() in ALLOWED_EMAILS:
            continue
        if domain not in ALLOWED_EMAIL_DOMAINS:
            findings.append(f"{label}: contains disallowed email {match.group(0)!r}")
    return findings


def main() -> int:
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    terms = _forbidden_terms(repo_root)
    findings: list[str] = []

    tracked = subprocess.check_output(
        ["git", "-C", str(repo_root), "ls-files", "-z"],
        text=False,
    )
    untracked = subprocess.check_output(
        ["git", "-C", str(repo_root), "ls-files", "--others", "--exclude-standard", "-z"],
        text=False,
    )
    candidates = {
        p.decode("utf-8", errors="replace")
        for p in tracked.split(b"\x00") + untracked.split(b"\x00")
        if p
    }

    for rel in sorted(candidates):
        path = repo_root / rel
        if not path.is_file() or path.is_symlink():
            continue
        raw = path.read_bytes()
        if b"\x00" in raw:
            continue
        findings.extend(_scan_text(rel, raw.decode("utf-8", errors="replace"), terms))

    head_check = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "--verify", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if head_check.returncode == 0:
        git_log = subprocess.check_output(
            ["git", "-C", str(repo_root), "log", "--all", "--format=%H %an <%ae> %cn <%ce>%n%B"],
            text=True,
            errors="replace",
        )
        findings.extend(_scan_text("git-log", git_log, terms))

    if findings:
        for item in findings:
            print(f"PRIVACY VIOLATION: {item}", file=sys.stderr)
        return 1

    names = (
        f"{len(terms)} names" if terms else f"names NOT checked: set PRIVACY_TERMS or {TERMS_FILE}"
    )
    print(f"Privacy check passed ({len(candidates)} candidate files scanned; {names}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
