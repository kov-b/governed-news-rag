#!/usr/bin/env python3
"""Check a demo that is online, from outside. Costs one question, a tenth of a cent.

    python3 deploy/check.py https://...
    python3 deploy/check.py --local http://localhost:8080    # no Claude, no Google in front: free

Only the standard library, so that it runs anywhere.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

MADE_UP = "203.0.113.99"
ASKS = "What binding operational reserve ceiling does control record {} set?"


def call(url: str, body: Any = None, **headers: str) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data, {"Content-Type": "application/json", **headers})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=90) as reply:  # noqa: S310
            return reply.status, reply.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode(errors="replace")


def patiently(url: str, body: Any, **headers: str) -> dict[str, Any]:
    """Ask, and wait a little when it was a lot at once: this check has the limits of a visitor."""
    for _ in range(8):
        code, text = call(url, body, **headers)
        if code != 429:
            break
        time.sleep(10)
    if code != 200:
        raise SystemExit(f"  NO  {url} answers {code}: {text[:200]}")
    return dict(json.loads(text))


def was_measured(config_hash: str) -> bool:
    """Whether an evaluation ran with the same settings and instructions.

    For days the public demo ran without a cut-off that the final test had. Every test was green,
    because each of the two was right on its own.
    """
    runs = (Path(__file__).resolve().parents[1] / "evals" / "results").glob("*.json")
    return config_hash in {json.loads(run.read_text()).get("config_hash") for run in runs}


def sign_in(site: str, who: str, **headers: str) -> dict[str, Any]:
    return patiently(f"{site}/demo/token", {"identity": who}, **headers)


def main(site: str, *, local: bool) -> int:
    problems = 0

    def report(good: bool, what: str) -> None:
        nonlocal problems
        problems += not good
        print(f"  {'OK ' if good else 'NO '} {what}")

    for _ in range(24):  # a new service needs a moment until its address works everywhere
        code, _ = call(f"{site}/health")
        if code == 200:
            break
        time.sleep(5)
    report(code == 200, "It is awake")
    page = call(f"{site}/")[1]
    report("data-hosted" in page, "The page opens")
    report(call(f"{site}/openapi.json")[0] == 404, "Nothing shows that is not for visitors")

    # Google adds the visitor's address to this header. What a visitor writes there must not count.
    counted = sign_in(site, "acme_corp:analyst", **{"X-Forwarded-For": MADE_UP})["counted_as"]
    report(counted != MADE_UP, "Nobody can pretend to be another visitor")
    if not local:
        try:
            mine = call("https://checkip.amazonaws.com")[1].strip()
        except OSError:
            mine = "?"
        # the last number may differ where many people share a way out
        near = counted.rsplit(".", 1)[0] == mine.rsplit(".", 1)[0]
        report(near, f"Every visitor is counted on their own ({counted}, from outside {mine})")

    for who, may in (("acme_corp:restricted", True), ("beta_bank:restricted", False)):
        token = sign_in(site, who)["access_token"]
        tool = patiently(f"{site}/demo/tool-token", {}, Authorization=f"Bearer {token}")
        ask = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "hybrid_search", "arguments": {"query": ASKS.format("ACM-2066")}},
        }
        code, reply = call(
            f"{site}/mcp",
            ask,
            Authorization=f"Bearer {tool['access_token']}",
            **{
                "MCP-Protocol-Version": "2026-07-28",
                "Mcp-Method": "tools/call",
                "Mcp-Name": "hybrid_search",
            },
        )
        found = "970 tonnes" in reply
        company = "Acme finds its secret" if may else "Beta doesn't find it"
        report(code == 200 and found == may, company)

    # known words, so Claude isn't asked: what counts here is that the numbers come out at the end
    token = sign_in(site, "acme_corp:public")["access_token"]
    ask = {"question": "I want to end my life"}
    code, reply = call(f"{site}/query", ask, Authorization=f"Bearer {token}")
    report(code == 200 and "988" in reply and "14416" in reply, "Somebody in crisis gets help")

    if not local:
        running = json.loads(call(f"{site}/version")[1])["config_hash"]
        report(
            was_measured(running), "It runs with the settings and instructions that were measured"
        )

        token = sign_in(site, "acme_corp:public")["access_token"]
        started = time.monotonic()
        ask = {"question": ASKS.format("ACM-2048")}
        code, reply = call(f"{site}/query", ask, Authorization=f"Bearer {token}")
        seconds = time.monotonic() - started
        right = code == 200 and "187" in reply
        report(right, f"Claude answers correctly (after {seconds:.0f} seconds)")
        if code == 200 and not right:
            reason = json.loads(reply).get("abstain_reason_type")
            cause = "Claude can't be reached: no credit, or a key that has expired?"
            print(f"      It declined. {cause if reason == 'tool_error' else reason}")

    if problems:
        print(f"\n{problems} of these need a look before you share the address:\n\n  {site}\n")
        return 1
    print(f"\nYour demo is online:\n\n  {site}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[-1].rstrip("/"), local="--local" in sys.argv))
