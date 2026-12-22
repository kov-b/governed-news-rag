#!/usr/bin/env python3
"""Record idle Docker container RAM statistics into reports/env/phase0_container_stats.json."""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import re
import subprocess

UNIT_TO_MIB = {
    "b": 1.0 / (1024.0 * 1024.0),
    "kib": 1.0 / 1024.0,
    "kb": 1000.0 / (1024.0 * 1024.0),
    "mib": 1.0,
    "mb": 1000.0 * 1000.0 / (1024.0 * 1024.0),
    "gib": 1024.0,
    "gb": 1000.0 * 1000.0 * 1000.0 / (1024.0 * 1024.0),
}
MEM_RE = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]+)$")


def _parse_mib(raw: str) -> float:
    token = raw.split("/")[0].strip()
    match = MEM_RE.match(token)
    if not match:
        raise ValueError(f"Unrecognized memory usage token: {token!r}")
    value = float(match.group(1))
    unit = match.group(2).lower()
    if unit not in UNIT_TO_MIB:
        raise ValueError(f"Unrecognized memory unit: {unit!r}")
    return round(value * UNIT_TO_MIB[unit], 2)


def main() -> int:
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    docker_bin = "/Applications/Docker.app/Contents/Resources/bin/docker"
    if not os.path.exists(docker_bin):
        docker_bin = "docker"

    raw_output = subprocess.check_output(
        [
            docker_bin,
            "stats",
            "--no-stream",
            "--format",
            "{{json .}}",
            "gdelt-intel-postgres",
            "gdelt-intel-redis",
        ],
        text=True,
    )

    containers: list[dict[str, object]] = []
    total_mib = 0.0
    for line in raw_output.strip().splitlines():
        row = json.loads(line)
        mem_mib = _parse_mib(row["MemUsage"])
        total_mib = round(total_mib + mem_mib, 2)
        containers.append(
            {
                "name": row["Name"],
                "mem_usage": row["MemUsage"],
                "mem_mib": mem_mib,
                "mem_perc": row["MemPerc"],
                "cpu_perc": row["CPUPerc"],
            }
        )

    payload = {
        "schema_version": "1.0",
        "kind": "env_snapshot",
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "containers": containers,
        "total_idle_ram_mib": total_mib,
    }

    out_path = repo_root / "reports" / "env" / "phase0_container_stats.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path.relative_to(repo_root)} (total_idle_ram_mib={total_mib})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
