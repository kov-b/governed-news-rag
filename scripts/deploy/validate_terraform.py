"""Validate GCP Terraform IaC (`fmt`, `validate`, `tflint`, `trivy config`, IAM/secret policy)."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
from pathlib import Path
from typing import Any


def _run(cmd: list[str]) -> tuple[int, str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    combined = (proc.stdout + "\n" + proc.stderr).strip()
    return proc.returncode, combined


def _check_static_policies(tf_root: Path) -> dict[str, Any]:
    tf_files = sorted(tf_root.rglob("*.tf"))
    forbidden_roles = ("roles/owner", "roles/editor")
    violations: list[str] = []

    for tf_path in tf_files:
        text = tf_path.read_text(encoding="utf-8")
        for line_no, raw in enumerate(text.splitlines(), start=1):
            stripped = raw.strip()
            if stripped.startswith("#") or stripped.startswith("//"):
                continue
            for role in forbidden_roles:
                if role in stripped:
                    violations.append(f"{tf_path}:{line_no} contains {role}")
            if "secret_data" in stripped or "google_secret_manager_secret_version" in stripped:
                violations.append(f"{tf_path}:{line_no} contains secret version/data")

    cloud_run_lines = [
        ln.strip()
        for ln in (tf_root / "cloud_run.tf").read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#") and not ln.strip().startswith("//")
    ]
    mcp_public = any("allUsers" in ln or "allAuthenticatedUsers" in ln for ln in cloud_run_lines)
    if mcp_public:
        violations.append("cloud_run.tf grants public invoker access")

    return {
        "tf_files_checked": len(tf_files),
        "no_owner_or_editor": not any("roles/" in v for v in violations),
        "no_secret_values": not any("secret" in v for v in violations),
        "no_public_mcp_invoker": not mcp_public,
        "violations": violations,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Terraform IaC read-only.")
    parser.add_argument("--tf-dir", type=Path, default=Path("infra/terraform"))
    args = parser.parse_args()

    tf_abs = args.tf_dir.resolve()
    tf_image = "hashicorp/terraform:1.10"
    tflint_image = "ghcr.io/terraform-linters/tflint:v0.54.0"

    rc_fmt, out_fmt = _run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{tf_abs}:/workspace",
            "-w",
            "/workspace",
            tf_image,
            "fmt",
            "-check",
            "-recursive",
        ]
    )
    rc_init_root, _out_init_root = _run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{tf_abs}:/workspace",
            "-w",
            "/workspace",
            tf_image,
            "init",
            "-backend=false",
            "-no-color",
        ]
    )
    rc_val_root, out_val_root = _run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{tf_abs}:/workspace",
            "-w",
            "/workspace",
            tf_image,
            "validate",
            "-no-color",
        ]
    )
    rc_init_boot, _out_init_boot = _run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{tf_abs}:/workspace",
            "-w",
            "/workspace/bootstrap",
            tf_image,
            "init",
            "-backend=false",
            "-no-color",
        ]
    )
    rc_val_boot, out_val_boot = _run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{tf_abs}:/workspace",
            "-w",
            "/workspace/bootstrap",
            tf_image,
            "validate",
            "-no-color",
        ]
    )
    rc_tflint_init, _ = _run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{tf_abs}:/workspace",
            "-w",
            "/workspace",
            tflint_image,
            "--init",
        ]
    )
    rc_tflint, out_tflint = _run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{tf_abs}:/workspace",
            "-w",
            "/workspace",
            tflint_image,
            "--recursive",
        ]
    )
    rc_trivy, out_trivy = _run(
        [
            "trivy",
            "config",
            "--quiet",
            "--severity",
            "HIGH,CRITICAL",
            "--exit-code",
            "1",
            str(args.tf_dir),
        ]
    )
    out_trivy = re.sub(r"/Users/[^/\s\"']+", "/HOME", out_trivy)
    policy = _check_static_policies(args.tf_dir)

    passed = (
        rc_fmt == 0
        and rc_init_root == 0
        and rc_val_root == 0
        and rc_init_boot == 0
        and rc_val_boot == 0
        and rc_tflint_init == 0
        and rc_tflint == 0
        and rc_trivy == 0
        and not policy["violations"]
    )

    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "kind": "terraform_validation",
        "phase": "P8",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "tf_dir": str(args.tf_dir),
        "checks": {
            "fmt_check": {"exit_code": rc_fmt, "output": out_fmt},
            "root_validate": {"exit_code": rc_val_root, "output": out_val_root},
            "bootstrap_validate": {"exit_code": rc_val_boot, "output": out_val_boot},
            "tflint": {"exit_code": rc_tflint, "output": out_tflint},
            "trivy_config_high_critical": {"exit_code": rc_trivy, "output": out_trivy},
            "static_policy": policy,
        },
        "root_init_exit_code": rc_init_root,
        "bootstrap_init_exit_code": rc_init_boot,
        "passed": passed,
    }
    ts_slug = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = Path("reports/deploy") / f"terraform_validation_{ts_slug}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} (passed={passed})")
    if not passed:
        print(json.dumps(payload, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
