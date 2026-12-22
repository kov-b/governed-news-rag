"""Execute the MCP security test suite and write a structured security report."""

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
    r"^(tests/security/test_mcp_security\.py::(?P<node>\S+))\s+(?P<status>PASSED|FAILED|SKIPPED|ERROR)\b"
)


def _categorize(test_name: str) -> str:
    prefix_match = re.match(r"^test_sec_(\d+)", test_name)
    if prefix_match is None:
        return "other"
    num = int(prefix_match.group(1))
    if num <= 7 or num == 35:
        return "auth_and_oauth"
    if 8 <= num <= 15:
        return "protocol_and_policy"
    if 16 <= num <= 22:
        return "input_validation_and_sqli"
    if 23 <= num <= 25:
        return "timeout_and_rate_limit"
    if 26 <= num <= 30:
        return "artifact_offload_and_manifest"
    return "audit_stateless_and_rbac"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run MCP security suite and emit JSON report.")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional explicit output path (default reports/security/mcp_suite_<ts>.json).",
    )
    args = parser.parse_args()

    ts = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = args.output or Path(f"reports/security/mcp_suite_{ts}.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "tests/security/test_mcp_security.py",
        "-v",
        "--tb=short",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)

    tests: list[dict[str, str]] = []
    for raw_line in proc.stdout.splitlines():
        match = _TEST_LINE_RE.match(raw_line.strip())
        if match is None:
            continue
        node_name = match.group("node")
        status = match.group("status").lower()
        tests.append(
            {
                "name": node_name,
                "category": _categorize(node_name),
                "status": status,
            }
        )

    categories: dict[str, dict[str, int]] = {
        "auth_and_oauth": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
        "protocol_and_policy": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
        "input_validation_and_sqli": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
        "timeout_and_rate_limit": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
        "artifact_offload_and_manifest": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
        "audit_stateless_and_rbac": {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
    }
    passed = 0
    failed = 0
    skipped = 0
    for item in tests:
        cat = item["category"]
        bucket = categories.setdefault(cat, {"total": 0, "passed": 0, "failed": 0, "skipped": 0})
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
        "phase": "P4",
        "protocol_version": "2026-07-28",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "suite": "tests/security/test_mcp_security.py",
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
            }
        )
    )
    if proc.returncode != 0 or total < 30 or failed != 0:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
