"""The commands a reviewer runs first must point at apps that exist."""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

START_SCRIPTS = ("Makefile", "scripts/container_entrypoint.sh", "deploy/start.sh")


@pytest.mark.unit
def test_every_uvicorn_target_in_the_start_scripts_exists() -> None:
    """`make demo` once started MCP from a missing attribute and only failed at the first query."""
    text = "\n".join(Path(p).read_text(encoding="utf-8") for p in START_SCRIPTS)
    targets = set(re.findall(r"uvicorn (gdelt_intel[\w.]+):(\w+)( --factory)?", text))
    assert {module for module, _, _ in targets} == {
        "gdelt_intel.api.main",
        "gdelt_intel.mcp_server.app",
    }
    for module, attribute, factory in targets:
        target = getattr(importlib.import_module(module), attribute)
        assert callable(target)
        assert bool(factory) == attribute.startswith("create_")


@pytest.mark.unit
def test_the_web_server_never_replaces_the_visitors_address() -> None:
    """It believes X-Forwarded-For from its own computer, unless told not to."""
    for path in START_SCRIPTS:
        text = Path(path).read_text(encoding="utf-8").replace("\\\n", " ")
        starts = [line for line in text.splitlines() if "uvicorn gdelt_intel.api.main" in line]
        assert starts and all("--no-proxy-headers" in line for line in starts), path
