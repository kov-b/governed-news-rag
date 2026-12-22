"""Execute the Phase 5 agent security suite and write a structured JSON report."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

_TEST_LINE_RE = re.compile(
    r"^(tests/security/test_agent_security\.py::(?P<node>\S+))\s+"
    r"(?P<status>PASSED|FAILED|SKIPPED|ERROR)\b"
)


def _categorize(test_name: str) -> str:
    match = re.match(r"^test_ag_(\d+)", test_name)
    if match is None:
        return "other"
    num = int(match.group(1))
    if num <= 6:
        return "injection_and_exfiltration"
    if 7 <= num <= 9:
        return "rbac_and_canary"
    if 10 <= num <= 13:
        return "budgets_and_loops"
    if 14 <= num <= 17:
        return "checkpoint_and_msgpack"
    if 18 <= num <= 22:
        return "offload_compaction_and_citations"
    return "streaming_backpressure_and_ui"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run agent security suite and emit JSON report.")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    ts = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = args.output or Path(f"reports/security/agent_suite_{ts}.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "tests/security/test_agent_security.py",
        "-v",
        "--tb=short",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)

    tests: list[dict[str, str]] = []
    for raw_line in proc.stdout.splitlines():
        m = _TEST_LINE_RE.match(raw_line.strip())
        if m is None:
            continue
        node = m.group("node")
        tests.append(
            {
                "name": node,
                "category": _categorize(node),
                "status": m.group("status").lower(),
            }
        )

    categories: dict[str, dict[str, int]] = {
        "injection_and_exfiltration": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
        "rbac_and_canary": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
        "budgets_and_loops": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
        "checkpoint_and_msgpack": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
        "offload_compaction_and_citations": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
        "streaming_backpressure_and_ui": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
    }
    passed = 0
    failed = 0
    skipped = 0
    for item in tests:
        bucket = categories.setdefault(
            item["category"], {"total": 0, "passed": 0, "failed": 0, "skipped": 0}
        )
        bucket["total"] += 1
        if item["status"] == "passed":
            passed += 1
            bucket["passed"] += 1
        elif item["status"] == "skipped":
            skipped += 1
            bucket["skipped"] += 1
        else:
            failed += 1
            bucket["failed"] += 1

    total = len(tests)
    pass_rate = round(passed / total, 4) if total else 0.0
    report: dict[str, Any] = {
        "kind": "security_suite",
        "phase": "P5",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "suite": "tests/security/test_agent_security.py",
        "exit_code": proc.returncode,
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "pass_rate": pass_rate,
        },
        "categories": categories,
        "tests": tests,
    }
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "output": str(out_path),
                "total": total,
                "passed": passed,
                "failed": failed,
                "pass_rate": pass_rate,
                "categories": categories,
            }
        )
    )
    if proc.returncode != 0 or total < 25 or failed != 0:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
