"""What `examples/claude_code/try_it.py` puts into its folder, without signing in anywhere."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest
from examples.claude_code.try_it import SKILL, URL, make_folder

pytestmark = pytest.mark.unit


def test_the_folder_has_the_server_and_the_skill_and_nothing_else(tmp_path: Path) -> None:
    folder = tmp_path / "news"
    make_folder(folder, "a-token")
    make_folder(folder, "a-newer-token")  # an hour later
    server = json.loads((folder / ".mcp.json").read_text())["mcpServers"]["news"]
    assert server["type"] == "http"
    assert server["url"] == f"{URL}/mcp"
    assert server["headers"] == {"Authorization": "Bearer a-newer-token"}
    assert (folder / ".mcp.json").stat().st_mode & 0o077 == 0  # the token is for one person
    skill = folder / ".claude" / "skills" / "gdelt-event-research" / "SKILL.md"
    assert skill.read_text() == (SKILL / "SKILL.md").read_text()
    files = {str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()}
    assert files == {".mcp.json", str(skill.relative_to(folder))}


def test_git_never_sees_the_token(tmp_path: Path) -> None:
    """The folder is made where the command is run, which is this repository for most people."""
    root = Path(__file__).parents[2]
    guide = (root / "examples/claude_code/README.md").read_text()
    script = (root / "examples/claude_code/try_it.py").read_text()
    folders = set(re.findall(r"\b(news-(?!rag)[\w-]+)", guide + script))
    assert folders == {"news-in-claude-code", "news-in-claude-code-beta"}  # one name for each
    for path in [f"{name}/.mcp.json" for name in folders] + ["my-own-name/.mcp.json"]:
        done = subprocess.run(["git", "check-ignore", "-q", path], cwd=root)  # noqa: S603, S607
        assert done.returncode == 0, path
