"""Try the two tools and the Skill in your own Claude Code. Needs Python and nothing else.

    python3 examples/claude_code/try_it.py
    cd news-in-claude-code && claude

It makes one new folder with the tool server (`.mcp.json`) and the Skill in it, and changes nothing
in your own settings. The server is the public demo, and you sign in as somebody invented. Their
company and role stand in the signed token, so asking differently doesn't change them.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import urllib.request
from pathlib import Path

#: For your own copy: `make demo`, then NEWS_URL=http://localhost:8000
URL = os.environ.get("NEWS_URL", "https://governed-news-rag-rhlixkdzga-uw.a.run.app")
SKILL = Path(__file__).parents[2] / "skills" / "gdelt-event-research"


def _post(path: str, body: dict[str, str], token: str = "") -> str:
    headers = {"content-type": "application/json", "user-agent": "try-it"}
    if token:
        headers["authorization"] = f"Bearer {token}"
    request = urllib.request.Request(URL + path, json.dumps(body).encode(), headers)  # noqa: S310
    with urllib.request.urlopen(request, timeout=90) as reply:  # noqa: S310
        return str(json.loads(reply.read())["access_token"])


def make_folder(folder: Path, token: str) -> None:
    """The server and the Skill, where Claude Code looks for them in a project."""
    folder.mkdir(parents=True, exist_ok=True)
    server = {"type": "http", "url": f"{URL}/mcp", "headers": {"Authorization": f"Bearer {token}"}}
    settings = folder / ".mcp.json"
    settings.write_text(json.dumps({"mcpServers": {"news": server}}, indent=2) + "\n", "utf-8")
    settings.chmod(0o600)
    shutil.copytree(SKILL, folder / ".claude" / "skills" / SKILL.name, dirs_exist_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--as",
        dest="who",
        default="acme_corp:analyst",
        help="acme_corp or beta_bank, and public, analyst or restricted",
    )
    parser.add_argument("--folder", type=Path, default=Path("news-in-claude-code"))
    args = parser.parse_args()
    signed_in = _post("/demo/token", {"identity": args.who})
    make_folder(args.folder, _post("/demo/tool-token", {}, signed_in))
    print(f"""You are {args.who} for the next hour. Now:

  cd {args.folder} && claude

Claude Code asks whether it may use the server "news": say yes. Then ask, for example:

  What ceiling does record ACM-2032 set, and what was in the news in Singapore that week?

Then try it as the other company, and see that the record isn't there for you:

  python3 {Path(__file__)} --as beta_bank:analyst --folder {args.folder}-beta""")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
