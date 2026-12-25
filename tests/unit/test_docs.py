"""The documents may only point at things that exist."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit
PAGES = [
    Path("README.md"),
    Path("SECURITY.md"),
    Path("CLAUDE.md"),
    *sorted(Path("docs").glob("*.md")),
    *sorted(Path("examples").rglob("*.md")),
]


def test_every_test_named_in_the_documents_exists() -> None:
    code = "\n".join(p.read_text("utf-8") for p in Path("tests").rglob("test_*.py"))
    for page in PAGES:
        for name in re.findall(r"`(test_\w+)`", page.read_text("utf-8")):
            assert f"def {name}(" in code, f"{page} names {name}, which doesn't exist"


def test_every_link_to_a_file_works() -> None:
    for page in PAGES:
        for target in re.findall(r"\]\(([^)#\s]+)", page.read_text("utf-8")):
            if not target.startswith(("http://", "https://", "mailto:")):
                assert (page.parent / target).exists(), f"{page} links to {target}"


def test_no_date_is_left_in_the_source() -> None:
    """A forgotten test date once froze "the last 48 hours" in December 2026 (audit N1)."""
    names_of_mcp_versions = {'"2026-07-28"', '"2025-11-25"'}
    dated = re.compile(r"""["'](?:19|20)\d{2}-\d{2}-\d{2}["']|date\(\s*20\d{2}\s*,""")
    for path in Path("src").rglob("*.py"):
        found = dated.findall(path.read_text("utf-8"))
        assert not set(found) - names_of_mcp_versions, f"{path}: {found}"
