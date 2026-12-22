"""Unit tests for the Agent Skills catalog served over MCP (SEP-2640, Beta)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from gdelt_intel.mcp_server.skills import SkillLoadError, load_skill_catalog

REPO_SKILLS = Path(__file__).resolve().parents[2] / "skills"


def _skill(root: Path, name: str, front: str, extra: dict[str, str] | None = None) -> Path:
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\n{front}\n---\n\n# body\n", encoding="utf-8")
    for rel, text in (extra or {}).items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text, encoding="utf-8")
    return d


def test_repo_skill_meets_sep_2640_and_digests_match_bytes() -> None:
    catalog = load_skill_catalog(REPO_SKILLS)
    assert [s["uri"] for s in catalog.skills] == ["skill://gdelt-event-research/SKILL.md"]
    entry = catalog.skills[0]
    assert entry["frontmatter"]["name"] == "gdelt-event-research"
    assert 1 <= len(entry["frontmatter"]["description"]) <= 1024
    raw = (REPO_SKILLS / "gdelt-event-research" / "SKILL.md").read_bytes()
    assert entry["resources"] == [
        {
            "uri": entry["uri"],
            "digest": f"sha256:{hashlib.sha256(raw).hexdigest()}",
            "size": len(raw),
        }
    ]
    read = catalog.read(entry["uri"])
    assert read is not None and read["contents"][0]["mimeType"] == "text/markdown"


def test_lookups_are_exact_never_by_prefix_or_path(tmp_path: Path) -> None:
    _skill(tmp_path, "demo", "name: demo\ndescription: A demo.", {"ref/notes.txt": "n"})
    catalog = load_skill_catalog(tmp_path)
    assert catalog.read("skill://demo/ref/notes.txt") is not None
    for uri in ("skill://demo/../demo/SKILL.md", "skill://demo/", "skill://demo/SKILL.md?x=1"):
        assert catalog.read(uri) is None
    assert catalog.get("skill://demo/ref/notes.txt") is None


def test_missing_root_offers_no_skills(tmp_path: Path) -> None:
    assert load_skill_catalog(tmp_path / "absent").skills == ()


@pytest.mark.parametrize(
    ("name", "front", "match"),
    [
        ("Bad_Name", "name: Bad_Name\ndescription: x", "lowercase"),
        ("demo", "name: other\ndescription: x", "directory name"),
        ("demo", "name: demo\ndescription: ''", "1-1024"),
        ("demo", "name: demo\ndescription: " + "x" * 1025, "1-1024"),
    ],
)
def test_nonconforming_skills_refuse_to_load(
    tmp_path: Path, name: str, front: str, match: str
) -> None:
    _skill(tmp_path, name, front)
    with pytest.raises(SkillLoadError, match=match):
        load_skill_catalog(tmp_path)


def test_symlinks_are_never_served(tmp_path: Path) -> None:
    d = _skill(tmp_path / "skills", "demo", "name: demo\ndescription: A demo.")
    secret = tmp_path / "secret.txt"
    secret.write_text("do not serve", encoding="utf-8")
    (d / "link.txt").symlink_to(secret)
    with pytest.raises(SkillLoadError, match="symlinks"):
        load_skill_catalog(tmp_path / "skills")
