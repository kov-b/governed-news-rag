"""Generate pinned canonical tool manifest lockfile `config/tools.lock.json` (§P4.4)."""

from __future__ import annotations

import json
from pathlib import Path

from gdelt_intel.mcp_server.tools import build_tool_manifest


def main() -> int:
    manifest = build_tool_manifest()
    out_path = Path("config/tools.lock.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} (manifest_sha256={manifest['manifest_sha256']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
