"""The commands a reviewer runs first must point at apps that exist."""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest


@pytest.mark.unit
def test_every_uvicorn_target_in_the_start_scripts_exists() -> None:
    """`make demo` once started MCP from a missing attribute and only failed at the first query."""
    text = "\n".join(
        Path(p).read_text(encoding="utf-8")
        for p in ("Makefile", "scripts/container_entrypoint.sh", "docs/runbooks/deploy.md")
    )
    targets = set(re.findall(r"uvicorn (gdelt_intel[\w.]+):(\w+)( --factory)?", text))
    assert {module for module, _, _ in targets} == {
        "gdelt_intel.api.main",
        "gdelt_intel.mcp_server.app",
    }
    for module, attribute, factory in targets:
        target = getattr(importlib.import_module(module), attribute)
        assert callable(target)
        assert bool(factory) == attribute.startswith("create_")
