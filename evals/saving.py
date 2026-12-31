"""Where a result is written, and when it isn't.

A result names the commit it was made with. With changes that nobody has committed, that name is
wrong: whoever checks out the commit runs other code and gets other numbers. It happened with
`by_number__test__2026-12-27T18-10-15Z`, which names a commit that didn't have the script yet.
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from gdelt_intel.config_hash import get_git_sha

ROOT = Path(__file__).parents[1]
RESULTS = ROOT / "evals" / "results"
#: What a number can depend on. Words in a document don't change one.
_COUNTS = ("src/", "evals/", "scripts/", "config/", "data/", "db/", "pyproject.toml", "uv.lock")


def uncommitted(root: Path = ROOT) -> list[str]:
    """Files that a number can depend on and that differ from the commit, new ones too."""
    said = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    paths = [line[3:].split(" -> ")[-1].strip('"') for line in said.splitlines()]
    return [p for p in paths if p.startswith(_COUNTS) and not p.startswith("evals/results/")]


def save_result(
    name: str, result: dict[str, Any], *, folder: Path = RESULTS, made_by_it: str = ""
) -> Path:
    """Write a new results file and show it. Refuses while there are uncommitted changes.

    `made_by_it`: a file that this very run has written, such as the people it invented. Without it
    a finished test of 192 answers wasn't saved, and had to be put together from its records."""
    now = dt.datetime.now(dt.UTC)
    whole = {
        "schema_version": "1.0",
        "run_id": f"{name}__{now:%Y-%m-%dT%H-%M-%SZ}",
        "created_at": f"{now:%Y-%m-%dT%H:%M:%SZ}",
        "git_sha": get_git_sha(),
        **result,
    }
    text = json.dumps(whole, indent=2, ensure_ascii=False)
    print(text)
    if changed := [path for path in uncommitted() if path != made_by_it]:
        sys.exit(
            f"Not saved. These aren't committed: {', '.join(changed[:5])}. "
            "A result has to name the code it was made with, so commit first and run it again."
        )
    path = folder / f"{whole['run_id']}.json"
    with path.open("x", encoding="utf-8") as file:  # never over an earlier one
        file.write(text + "\n")
    print(f"Saved: {path}")
    return path
