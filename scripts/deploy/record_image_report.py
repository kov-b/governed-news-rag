"""Record container image metadata, security checks, and layer breakdown (§P8.1)."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
from pathlib import Path
from typing import Any

_SIZE_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([KMG]?B)\s*$", re.IGNORECASE)
_UNIT_MB = {"B": 1 / (1024 * 1024), "KB": 1 / 1024, "MB": 1.0, "GB": 1024.0}


def _run(cmd: list[str]) -> str:
    return subprocess.check_output(cmd, text=True).strip()


def _parse_size_mb(raw: str) -> float:
    m = _SIZE_RE.match(raw)
    if not m:
        return 0.0
    val = float(m.group(1))
    unit = m.group(2).upper()
    return val * _UNIT_MB.get(unit, 0.0)


def collect_image_report(image: str) -> dict[str, Any]:
    """Inspect Docker image sizes, non-root UID, zero PyTorch/CUDA, and offline models."""
    inspect_raw = json.loads(_run(["docker", "image", "inspect", image]))[0]
    containerd_disk_usage_bytes = int(inspect_raw["Size"])

    # Docker Desktop table reports DISK USAGE and CONTENT SIZE (OCI compressed transfer size).
    images_table = _run(["docker", "image", "ls", image])
    compressed_content_mb = 0.0
    lines = [ln.strip() for ln in images_table.splitlines() if ln.strip()]
    if len(lines) >= 2:
        cols = re.split(r"\s{2,}", lines[1])
        if len(cols) >= 4:
            compressed_content_mb = round(_parse_size_mb(cols[3]), 2)
    if compressed_content_mb == 0.0:
        compressed_content_mb = round(containerd_disk_usage_bytes / (1024 * 1024), 2)

    history_raw = _run(
        [
            "docker",
            "history",
            "--no-trunc",
            "--format",
            "{{.ID}}\t{{.Size}}\t{{.CreatedBy}}",
            image,
        ]
    )
    layers: list[dict[str, Any]] = []
    uncompressed_sum_mb = 0.0
    for line in history_raw.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            layer_mb = round(_parse_size_mb(parts[1]), 3)
            uncompressed_sum_mb += layer_mb
            created = re.sub(r"GPG_KEY=[A-Za-z0-9]+", "GPG_KEY=[PUBLIC_PGP_ID]", parts[2][:200])
            layers.append(
                {
                    "id": parts[0],
                    "size": parts[1],
                    "size_mb": layer_mb,
                    "created_by": created,
                }
            )

    uid = int(_run(["docker", "run", "--rm", image, "id", "-u"]))
    has_torch_str = _run(
        [
            "docker",
            "run",
            "--rm",
            image,
            "python",
            "-c",
            (
                "import importlib.util; "
                "print('true' if (importlib.util.find_spec('torch') "
                "or importlib.util.find_spec('nvidia')) else 'false')"
            ),
        ]
    )
    has_torch_or_cuda = has_torch_str == "true"

    offline_out = _run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "-e",
            "HF_HUB_OFFLINE=1",
            image,
            "python",
            "-c",
            (
                "from fastembed import TextEmbedding; "
                "from fastembed.rerank.cross_encoder import TextCrossEncoder; "
                "e = list(TextEmbedding(model_name='BAAI/bge-small-en-v1.5', "
                "cache_dir='/opt/fastembed_cache').embed(['probe'])); "
                "r = list(TextCrossEncoder(model_name='BAAI/bge-reranker-base', "
                "cache_dir='/opt/fastembed_cache').rerank('probe', ['doc'])); "
                "assert len(e[0]) == 384 and len(r) == 1; "
                "print('OFFLINE_MODELS_OK')"
            ),
        ]
    )
    models_baked_in = "OFFLINE_MODELS_OK" in offline_out

    return {
        "schema_version": "1.0",
        "kind": "deploy_image",
        "phase": "P8",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "image": image,
        "image_id": inspect_raw.get("Id", ""),
        "compressed_content_mb": compressed_content_mb,
        "uncompressed_layer_sum_mb": round(uncompressed_sum_mb, 2),
        "containerd_disk_usage_bytes": containerd_disk_usage_bytes,
        "containerd_disk_usage_mb": round(containerd_disk_usage_bytes / (1024 * 1024), 2),
        "uid": uid,
        "non_root": uid == 10001,
        "has_torch_or_cuda": has_torch_or_cuda,
        "models_baked_in": models_baked_in,
        "layer_count": len(layers),
        "layers": layers,
        "passed": (uid == 10001 and not has_torch_or_cuda and models_baked_in),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify & record container image metrics.")
    parser.add_argument("--image", default="gdelt-intel-rag:v1.0")
    args = parser.parse_args()

    payload = collect_image_report(args.image)
    ts_slug = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = Path("reports/deploy") / f"image_{ts_slug}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {out_path} (compressed_content_mb={payload['compressed_content_mb']}, "
        f"uncompressed_layer_sum_mb={payload['uncompressed_layer_sum_mb']}, "
        f"uid={payload['uid']}, passed={payload['passed']})"
    )
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
