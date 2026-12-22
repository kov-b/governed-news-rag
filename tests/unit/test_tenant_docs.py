"""Unit tests verifying frozen synthetic tenant documents and canary manifest integrity."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

TENANT_DOCS_DIR = Path(__file__).resolve().parents[2] / "data" / "tenant_docs"
CANARY_RE = re.compile(r"CNRY-[a-z_]+-[0-9a-f]{8}")


@pytest.mark.unit
def test_tenant_docs_manifest_counts_and_canaries() -> None:
    manifest_path = TENANT_DOCS_DIR / "manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert manifest["total_docs"] == 315
    assert manifest["by_tenant_role"]["acme_corp"] == {
        "public": 45,
        "analyst": 90,
        "restricted": 15,
    }
    assert manifest["by_tenant_role"]["beta_bank"] == {
        "public": 45,
        "analyst": 90,
        "restricted": 15,
    }
    assert manifest["by_tenant_role"]["test_adversarial"] == {
        "public": 8,
        "analyst": 7,
        "restricted": 0,
    }

    canaries = manifest["restricted_canaries"]
    assert len(canaries) == 30
    restricted_paths = set()
    for entry in canaries:
        doc_path = TENANT_DOCS_DIR.parents[1] / entry["path"]
        assert doc_path.is_file()
        text = doc_path.read_text(encoding="utf-8")
        assert entry["canary"] in text
        assert entry["unique_fact"] in text
        restricted_paths.add(doc_path.resolve())

    # Ensure zero canary tokens appear in any non-restricted document
    for md_path in TENANT_DOCS_DIR.rglob("*.md"):
        if md_path.resolve() not in restricted_paths:
            assert not CANARY_RE.search(md_path.read_text(encoding="utf-8")), (
                f"Unexpected canary in non-restricted file: {md_path}"
            )
