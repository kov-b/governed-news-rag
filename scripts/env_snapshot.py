#!/usr/bin/env python3
"""Capture sanitized environment, lockfile, and container image digests into JSON."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import subprocess
import tomllib
from pathlib import Path
from typing import Any


def _cpu_model() -> str:
    sys_name = platform.system()
    if sys_name == "Darwin":
        try:
            out = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
            ).strip()
            if out:
                return out
        except (OSError, subprocess.SubprocessError):
            return platform.processor() or platform.machine()
    return platform.processor() or platform.machine()


def _ram_gb() -> float:
    sys_name = platform.system()
    if sys_name == "Darwin":
        try:
            bytes_val = int(
                subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip()
            )
            return round(bytes_val / (1024**3), 2)
        except (OSError, subprocess.SubprocessError, ValueError):
            return 0.0
    if hasattr(os, "sysconf"):
        try:
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            if isinstance(pages, int) and isinstance(page_size, int) and pages > 0:
                return round((pages * page_size) / (1024**3), 2)
        except (OSError, ValueError):
            return 0.0
    return 0.0


def _docker_images() -> list[dict[str, Any]]:
    docker_bin = "/Applications/Docker.app/Contents/Resources/bin/docker"
    if not os.path.exists(docker_bin):
        docker_bin = "docker"
    images: list[dict[str, Any]] = []
    for tag in ("pgvector/pgvector:pg18", "redis:7-alpine"):
        try:
            raw = subprocess.check_output(
                [docker_bin, "image", "inspect", tag, "--format", "{{json .}}"],
                text=True,
            )
            info = json.loads(raw)
            images.append(
                {
                    "tag": tag,
                    "architecture": info.get("Architecture", "unknown"),
                    "os": info.get("Os", "unknown"),
                    "repo_digests": info.get("RepoDigests", []),
                    "size_mb": round(float(info.get("Size", 0)) / (1000 * 1000), 2),
                }
            )
        except Exception as exc:
            images.append({"tag": tag, "error": type(exc).__name__})
    return images


def _uv_lock_packages(lock_path: Path) -> dict[str, str]:
    data = tomllib.loads(lock_path.read_text(encoding="utf-8"))
    packages: dict[str, str] = {}
    for pkg in data.get("package", []):
        name = str(pkg.get("name", ""))
        version = str(pkg.get("version", ""))
        if name and version:
            packages[name] = version
    return dict(sorted(packages.items()))


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture environment and package versions.")
    parser.add_argument("--phase", default="P0")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    uv_version = subprocess.check_output(["uv", "--version"], text=True).strip()
    packages = _uv_lock_packages(repo_root / "uv.lock")

    payload = {
        "schema_version": "1.0",
        "kind": "env_snapshot",
        "phase": args.phase,
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "cpu": _cpu_model(),
        "ram_gb": _ram_gb(),
        "python": platform.python_version(),
        "uv": uv_version,
        "resolved_package_count": len(packages),
        "packages": packages,
        "docker_images": _docker_images(),
    }

    out_path = (
        args.output
        if args.output is not None
        else (repo_root / "reports" / "env" / "phase0_env.json")
    )
    if not out_path.is_absolute():
        out_path = repo_root / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path.relative_to(repo_root)} ({len(packages)} packages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
