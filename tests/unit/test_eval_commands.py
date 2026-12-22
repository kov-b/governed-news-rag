"""The evaluation that costs money must start correctly, stop when it should, never repeat TEST."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from typing import Any

import pytest

_SPEC = importlib.util.spec_from_file_location("check_eval_run", "scripts/check_eval_run.py")
assert _SPEC and _SPEC.loader
check_eval_run = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(check_eval_run)

MODEL = "some-model"


def _save(results: Path, stamp: str, split: str = "dev", **metrics: Any) -> None:
    base = dict.fromkeys(check_eval_run.SHOWN, 0.9) | {"rbac_leak_count": 0}
    run = {
        "run_id": stamp,
        "created_at": stamp,
        "dataset": {"split": split},
        "config": {"models": {"llm_model": MODEL}},
        "metrics": base | {"false_abstention_rate": 0.4} | metrics,
    }
    (results / f"v0.3_{stamp}.json").write_text(json.dumps(run), encoding="utf-8")


def _check(results: Path, when: str, split: str = "dev") -> int:
    args = [when, "--split", split, "--model", MODEL, "--results", str(results)]
    return int(check_eval_run.main(args))


@pytest.mark.unit
def test_every_eval_command_uses_options_that_exist() -> None:
    """The nightly workflow once passed options its runner never had, so it could not have run."""
    files = [*Path(".github/workflows").glob("*.yml"), *Path("scripts").glob("*.sh")]
    seen = 0
    for file in files:
        text = file.read_text(encoding="utf-8").replace("\\\n", " ")
        for module, rest in re.findall(r"python -m (evals\.\w+)([^\n|;&]*)", text):
            source = Path(module.replace(".", "/") + ".py").read_text(encoding="utf-8")
            for option in re.findall(r"--[a-z][a-z-]*", rest):
                assert f'"{option}"' in source, f"{file}: {module} has no {option}"
            seen += 1
    assert seen >= 2


@pytest.mark.unit
def test_test_split_runs_once_per_model(tmp_path: Path) -> None:
    assert _check(tmp_path, "before", "test") == 0
    _save(tmp_path, "2026-01-01", "test")
    assert _check(tmp_path, "before", "test") == 1
    assert _check(tmp_path, "before", "dev") == 0


@pytest.mark.unit
@pytest.mark.parametrize(
    ("newest", "code"),
    [
        ({}, 0),
        ({"rbac_leak_count": 1}, 1),
        ({"false_abstention_rate": 1.0}, 1),
        ({"faithfulness_corrected": 0.88}, 0),
        ({"faithfulness_corrected": 0.86}, 1),
    ],
)
def test_a_bad_run_fails(tmp_path: Path, newest: dict[str, float], code: int) -> None:
    assert _check(tmp_path, "after") == 1  # nothing was written
    _save(tmp_path, "2026-01-01")
    _save(tmp_path, "2026-01-02", **newest)
    assert _check(tmp_path, "after") == code
