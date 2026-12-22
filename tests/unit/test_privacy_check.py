"""The privacy check finds a name without the repository, or its output, ever holding that name."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location("privacy_check", "scripts/privacy_check.py")
assert _SPEC and _SPEC.loader
privacy_check = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(privacy_check)


@pytest.mark.unit
def test_names_come_from_outside_the_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIVACY_TERMS", "Ada, ")
    (tmp_path / ".privacy-terms").write_text("Lovelace\n\n", encoding="utf-8")
    assert privacy_check._forbidden_terms(tmp_path) == ("ada", "lovelace")
    ignored = Path(".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".privacy-terms" in ignored


@pytest.mark.unit
def test_a_finding_never_prints_the_name() -> None:
    [finding] = privacy_check._scan_text("README.md", "Written by ADA.", ("ada",))
    assert "README.md" in finding and "ada" not in finding.lower().replace("readme", "")


@pytest.mark.unit
def test_only_service_addresses_are_allowed() -> None:
    person = "@".join(("someone", "mail.test"))  # in two parts, or the check would find it here
    text = f"a <noreply@github.com> b <noreply@anthropic.com> c <{person}>"
    [finding] = privacy_check._scan_text("git-log", text, ())
    assert person in finding
