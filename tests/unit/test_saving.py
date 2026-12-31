"""A result that names a commit must have been made with that commit (evals/saving.py)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from evals import by_number, figures, saving

pytestmark = pytest.mark.unit


def _git(folder: Path, *args: str) -> None:
    who = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run(["git", *who, *args], cwd=folder, check=True, capture_output=True)  # noqa: S603, S607


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    for name in ("src/app.py", "evals/results/old.json", "docs/words.md"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("1\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "first")
    return tmp_path


def test_what_counts_as_a_change(repo: Path) -> None:
    assert saving.uncommitted(repo) == []
    (repo / "docs/words.md").write_text("2\n")
    (repo / "evals/results/new.json").write_text("{}\n")
    assert saving.uncommitted(repo) == []  # no number depends on these
    (repo / "src/app.py").write_text("2\n")
    (repo / "evals/new_script.py").write_text("1\n")
    assert sorted(saving.uncommitted(repo)) == ["evals/new_script.py", "src/app.py"]


def test_nothing_is_saved_with_uncommitted_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(saving, "uncommitted", lambda: ["src/app.py"])
    with pytest.raises(SystemExit, match=r"Not saved.*src/app\.py"):
        saving.save_result("x", {"n": 1}, folder=tmp_path)
    assert list(tmp_path.iterdir()) == []
    monkeypatch.setattr(saving, "uncommitted", list)
    path = saving.save_result("x", {"n": 1}, folder=tmp_path)
    assert json.loads(path.read_text())["n"] == 1


@pytest.mark.parametrize("script", [by_number, figures])
def test_the_scripts_save_through_it(script: object) -> None:
    text = Path(str(getattr(script, "__file__", ""))).read_text()
    assert "save_result(" in text and "write_text" not in text


def test_what_a_run_has_written_itself_doesnt_keep_it_from_being_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """192 answers were paid for, and then not saved, because the run had invented who asks them."""
    people = "evals/datasets/visitors/new.json"
    monkeypatch.setattr(saving, "uncommitted", lambda: [people])
    assert saving.save_result("x", {"n": 1}, folder=tmp_path, made_by_it=people).exists()
    monkeypatch.setattr(saving, "uncommitted", lambda: [people, "src/app.py"])
    with pytest.raises(SystemExit, match=r"src/app\.py"):
        saving.save_result("y", {"n": 1}, folder=tmp_path, made_by_it=people)
