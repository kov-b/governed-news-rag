"""The fingerprint of the lane that was measured, so that the live check knows it (free).

    uv run python -m evals.lane_config RUN [RUN ...]

`deploy/check.py` asks the live app for the fingerprint of its settings and instructions, and looks
for it among the results. The runs of the free lane were made before it was part of that
fingerprint (`config_hash.py`). So this works it out afterwards, and only if nothing that shapes an
answer has changed since the commit that was asked.
"""

from __future__ import annotations

import json
import subprocess
import sys

from evals.saving import RESULTS, ROOT, save_result
from gdelt_intel.config import Settings
from gdelt_intel.config_hash import compute_config_hash

#: what an answer comes from, but not the file that only takes the fingerprint
SHAPES_AN_ANSWER = ("src", "skills", "db", ":!src/gdelt_intel/config_hash.py")


def changed_since(commit: str) -> list[str]:
    diff = ["git", "diff", "--name-only", commit, "--", *SHAPES_AN_ANSWER]
    done = subprocess.run(diff, cwd=ROOT, capture_output=True, text=True, check=True)
    return done.stdout.split()


def main(runs: list[str]) -> int:
    asked = {run: json.loads((RESULTS / f"{run}.json").read_text())["git_sha"] for run in runs}
    for run, commit in asked.items():
        if changed := changed_since(commit):
            raise SystemExit(f"Not what {run} was asked: {', '.join(changed[:5])}")
    on = Settings(_env_file=None, llm_provider="anthropic", llm_model="claude-haiku-5-5")
    lane = on.model_copy(update={"free_lane_enabled": True})
    save_result(
        "free_lane__measured",
        {
            "config_hash": compute_config_hash(lane),
            "config_hash_of_the_fixed_steps_alone": compute_config_hash(on),
            "of_runs": asked,
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
