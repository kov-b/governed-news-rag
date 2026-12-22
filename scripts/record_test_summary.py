#!/usr/bin/env python3
"""Run pytest with coverage and record a sanitized JSON summary."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import tempfile
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record sanitized pytest coverage summary.")
    parser.add_argument("--phase", default="P0", help="Phase identifier (e.g. P0, P1)")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/env/phase0_test_summary.json"),
        help="Output JSON path relative to repo root",
    )
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory() as tmpdir:
        cov_json = Path(tmpdir) / "coverage.json"
        proc = subprocess.run(
            [
                "uv",
                "run",
                "--no-sync",
                "pytest",
                "--cov=gdelt_intel",
                f"--cov-report=json:{cov_json}",
                "-q",
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        )
        cov_data = json.loads(cov_json.read_text(encoding="utf-8"))

    match = re.search(r"(\d+)\s+passed", proc.stdout)
    tests_passed = int(match.group(1)) if match else 0
    totals = cov_data["totals"]
    covered_ratio = round(float(totals["percent_covered"]) / 100.0, 4)

    payload = {
        "schema_version": "1.0",
        "kind": "env_snapshot",
        "phase": args.phase,
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tests_passed": tests_passed,
        "coverage_ratio": covered_ratio,
        "coverage_percent": round(float(totals["percent_covered"]), 2),
        "num_statements": int(totals["num_statements"]),
        "num_branches": int(totals["num_branches"]),
    }

    out_path = args.output if args.output.is_absolute() else (repo_root / args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {out_path.relative_to(repo_root)} "
        f"(tests_passed={tests_passed}, coverage={payload['coverage_percent']}%)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
