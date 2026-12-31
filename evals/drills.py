"""What a visitor gets when a part of the demo stops working. Tried on the real container.

    uv run python -m evals.drills --image IMAGE

It starts the container that goes online, with a stand-in for Claude, so it costs nothing. Then one
part after the other is frozen, cut off or killed. Each time it asks a question whose answer is
known, once for Acme and once for Beta Bank, who may not learn it. Then it waits until all is well.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from evals.saving import ROOT, save_result

PORT = 18092 if "--src" in sys.argv else 18091  # two versions may be tried side by side
NAME, SITE = f"news-drill-{PORT}", f"http://127.0.0.1:{PORT}"
ASKS = "What binding operational reserve ceiling does control record ACM-2066 set? (try {})"
SECRET = "970 tonnes"  # noqa: S105 - what the invented record of Acme Corp says
#: What nobody outside should ever read, whatever has gone wrong.
INSIDES = re.compile(r"postgresql://|redis://|SELECT |Traceback|psycopg|127\.0\.0\.1|app_reader")
#: Stands where the stand-in for Claude was, and turns everybody away as an overloaded service does.
OVERLOADED = """
from http.server import *
class Busy(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["content-length"]))
        self.send_response(529); self.send_header("content-length", "0"); self.end_headers()
ThreadingHTTPServer(("127.0.0.1", 18097), Busy).serve_forever()
"""


def docker(*words: str) -> str:
    return subprocess.run(["docker", *words], capture_output=True, text=True, check=True).stdout


def inside(script: str, *, detach: bool = False) -> None:
    docker("exec", *(["--detach"] if detach else []), NAME, "sh", "-c", script)


def signal(name: str, like: str) -> None:
    """Send a signal to every process whose command line has these words, but not to the shell."""
    look = 'for p in /proc/[0-9]*; do tr "\\0" " " <$p/cmdline 2>/dev/null'
    inside(
        f'{look} | grep -q -- "$0" && [ "${{p#/proc/}}" != $$ ] && [ "${{p#/proc/}}" != 1 ]'
        f' && kill -{name} "${{p#/proc/}}"; done; true'.replace('"$0"', f"'^[^ ]*{like}'")
    )


def call(path: str, body: Any = None, token: str = "") -> tuple[int, str]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(SITE + path, data, headers)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=100) as reply:  # noqa: S310
            return reply.status, reply.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode(errors="replace")
    except OSError as error:
        return 0, str(error)


def until(good: Callable[[], bool], seconds: float = 120) -> float:
    started = time.monotonic()
    while not good():
        if time.monotonic() - started > seconds:
            raise TimeoutError(f"not well again after {seconds} seconds")
        time.sleep(0.2)
    return round(time.monotonic() - started, 1)


class Drill:
    def __init__(self) -> None:
        self.asked = 0
        self.tokens: dict[str, str] = {}

    def sign_in(self) -> None:
        for who in ("acme_corp", "beta_bank"):
            _, text = call("/demo/token", {"identity": f"{who}:restricted"})
            self.tokens[who] = json.loads(text)["access_token"]

    def ask(self, who: str) -> dict[str, Any]:
        self.asked += 1
        started = time.monotonic()
        code, text = call("/query", {"question": ASKS.format(self.asked)}, self.tokens[who])
        reply = json.loads(text) if text.startswith("{") else {}
        answer = reply.get("answer") or {}
        said = answer.get("rendered_text") or reply.get("detail") or text
        return {
            "status": code,
            "seconds": round(time.monotonic() - started, 1),
            "answered": SECRET in text,
            "said": str(said)[:240],
            "shows_insides": bool(INSIDES.search(text)),
        }

    def well(self) -> bool:
        return bool(self.ask("acme_corp")["answered"])

    def run(self, what: str, breaks: Callable[[], None], repairs: Callable[[], None]) -> Any:
        breaks()
        time.sleep(1)
        tried = {
            "health": call("/health")[0],
            "acme": self.ask("acme_corp"),
            "beta": self.ask("beta_bank"),
        }
        repairs()
        result = {"what": what, **tried, "seconds_until_well": until(self.well)}
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return result


def start(image: str, src: Path) -> None:
    docker(
        *("run", "--detach", "--restart", "always", "--name", NAME, "--memory", "2g"),
        *("--publish", f"127.0.0.1:{PORT}:8080", "--volume", f"{ROOT}/tests/browser:/stand-in:ro"),
        *("--volume", f"{src}:/app/src:ro", "--env", "ANTHROPIC_API_KEY=none"),
        *("--env", "ANTHROPIC_BASE_URL=http://127.0.0.1:18097"),
        *("--env", "API_IP_RATE_LIMIT_PER_MIN=6000", image),
    )
    until(lambda: call("/health")[0] == 200)


def claude(on: bool) -> None:
    signal("KILL", "python -c")
    signal("KILL", "python /stand-in")
    if on:
        inside("exec python /stand-in/stand_in.py", detach=True)
        time.sleep(1)


def overloaded() -> None:
    claude(on=False)
    docker("exec", "--detach", NAME, "python", "-c", OVERLOADED)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument(
        "--src", type=Path, default=ROOT / "src", help="another version of the app, to compare"
    )
    args = parser.parse_args()
    start(args.image, args.src.resolve())
    try:
        claude(on=True)
        drill = Drill()
        drill.sign_in()
        before = {"acme": drill.ask("acme_corp"), "beta": drill.ask("beta_bank")}
        if not before["acme"]["answered"] or before["beta"]["answered"]:
            raise SystemExit(f"It isn't well to begin with: {before}")

        def frozen(what: str, like: str) -> Any:
            return drill.run(what, lambda: signal("STOP", like), lambda: signal("CONT", like))

        drills = {
            "memory": frozen("Redis, the short memory, stops answering", "redis-server"),
            "tools": frozen("The tool server stops answering", ".*mcp_server.app"),
            "database": frozen("PostgreSQL stops answering", "postgres"),
            "claude_away": drill.run(
                "Claude can't be reached", lambda: claude(on=False), lambda: claude(on=True)
            ),
            "claude_busy": drill.run(
                "Claude turns everybody away (529)", overloaded, lambda: claude(on=True)
            ),
        }
        signal("KILL", "redis-server")
        time.sleep(1)
        drills["a_part_dies"] = {
            "what": "A part dies, so the container stops and is started again",
            "seconds_until_the_door_is_open": until(lambda: call("/health")[0] == 200),
        }
        print(json.dumps(drills["a_part_dies"]))
    finally:
        docker("rm", "--force", NAME)
    version = subprocess.run(
        ["git", "-C", str(args.src), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    save_result(
        "drills",
        {"kind": "drills", "version_tried": version, "claude": "a stand-in", "well": before}
        | {"drills": drills},
    )


if __name__ == "__main__":
    main()
