#!/usr/bin/env python3
"""How many people can one container answer? Tried with a stand-in for Claude, so it costs nothing.

    python3 deploy/crowd.py --claude 18097        # in one terminal: the stand-in
    docker run --rm --name demo --network host --cpus 2 --memory 2g --env PORT=8080 \\
        --env ANTHROPIC_API_KEY=none --env ANTHROPIC_BASE_URL=http://127.0.0.1:18097 \\
        --env API_TRUSTED_PROXIES=1 --env API_DAILY_REQUEST_CAP=100000 demo
    python3 deploy/crowd.py http://127.0.0.1:8080 --container demo --people 1 6 12

Each person asks again as soon as an answer is there: questions of the evaluation, none of them
twice, because the search remembers. The stand-in takes 1.5 and 3 seconds for its two replies: one
person then waits about 6 seconds, and it was 7 in the final test. Everything else is real. The
result goes into evals/results. It refuses any address that isn't on this computer.
"""

from __future__ import annotations

import argparse
import datetime as dt
import http.client
import itertools
import json
import os
import random
import re
import statistics
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
READS, ANSWERS = 1.5, 3.0  # seconds the stand-in takes for each of the two requests
LOOKS = 0.7  # and for the look for somebody in danger, which runs beside them


class StandIn(BaseHTTPRequestHandler):
    """Fills in the form it is given, and cites the first source it was shown."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *_: Any) -> None:
        return

    def do_POST(self) -> None:
        asked = json.loads(self.rfile.read(int(self.headers["content-length"])))
        form = (asked.get("output_config") or {}).get("format") or {}
        fields = (form.get("schema") or {}).get("properties") or {}
        reply: dict[str, Any] = {}
        if "sentences" in fields:
            time.sleep(ANSWERS)
            sources = UUID.findall(json.dumps(asked["messages"]))[:1]
            said = {"text": "The report names the place and the date.", "source_ids": sources}
            reply = {"sentences": [said], "abstained": not sources}
        elif "danger" in fields:  # asked beside the others, and about nothing else
            time.sleep(LOOKS)
            reply = {"words": "", "danger": "no"}
        elif "task" in fields:
            time.sleep(READS)
        else:
            time.sleep(READS)
            reply = {"query": "news report", "question": "What happened?"}
        body = json.dumps(
            {
                "id": "msg",
                "type": "message",
                "role": "assistant",
                "model": asked["model"],
                "content": [{"type": "text", "text": json.dumps(reply)}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 4000, "output_tokens": 200},
            }
        ).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Crowd:
    def __init__(self, site: str, container: str) -> None:
        self.host = urlparse(site).netloc
        if not self.host.startswith(("127.0.0.1", "localhost")):
            raise SystemExit("Only against a container on this computer.")
        self.container = container
        self.visitors = itertools.count()
        rows = [
            json.loads(line)
            for name in ("questions/test", "questions/dev", "two_facts/dev")
            for line in (ROOT / f"evals/datasets/{name}.jsonl").read_text().splitlines()
        ]
        asks = {
            (row["question"], f"{row['auth']['tenant_id']}:{row['auth']['role']}")
            for row in rows
            if not row.get("prior_turns") and row["auth"]["tenant_id"] != "test_adversarial"
        }
        self.questions = sorted(asks)
        random.Random(7).shuffle(self.questions)  # noqa: S311
        self.next = itertools.count()
        people = sorted({who for _, who in self.questions})
        self.badges = {who: self.sign_in(who) for who in people}

    def post(self, path: str, body: Any, badge: str = "") -> tuple[int, bytes]:
        n = next(self.visitors)  # each request from an address of its own: no limit per visitor
        headers = {
            "content-type": "application/json",
            "x-forwarded-for": f"10.{n // 62500 % 250}.{n // 250 % 250}.{n % 250}",
        }
        if badge:
            headers["authorization"] = f"Bearer {badge}"
        line = http.client.HTTPConnection(self.host, timeout=90)
        line.request("POST", path, json.dumps(body), headers)
        reply = line.getresponse()
        return reply.status, reply.read()

    def sign_in(self, who: str) -> str:
        code, text = self.post("/demo/token", {"identity": who})
        if code != 200:
            raise SystemExit(f"{who} can't sign in: {code}")
        return str(json.loads(text)["access_token"])

    def processor_seconds(self) -> float:
        # Linux counts in one of two places, in microseconds in the newer, nanoseconds in the older
        look = "cat /sys/fs/cgroup/cpu.stat 2>/dev/null || cat /sys/fs/cgroup/cpuacct/cpuacct.usage"
        read = ["docker", "exec", self.container, "sh", "-c", look]
        said = subprocess.run(read, capture_output=True, text=True, check=True).stdout.split()  # noqa: S603
        return int(said[1]) / 1e6 if said[0] == "usage_usec" else int(said[0]) / 1e9

    def run(self, people: int, seconds: float) -> dict[str, Any]:
        took: list[float] = []
        no_room: list[int] = []
        failed: list[str] = []
        used, began = self.processor_seconds(), time.time()

        def person() -> None:
            while time.time() < began + seconds:
                question, who = self.questions[next(self.next)]
                start = time.time()
                code, text = self.post("/stream", {"question": question}, self.badges[who])
                if code == 200 and b"RUN_FINISHED" in text and b"RUN_ERROR" not in text:
                    took.append(time.time() - start)
                elif code == 429:
                    no_room.append(code)
                    time.sleep(1)
                else:
                    failed.append(f"{code} {text[-80:]!r}")

        crowd = [threading.Thread(target=person) for _ in range(people)]
        for one in crowd:
            one.start()
        for one in crowd:
            one.join()
        lasted = time.time() - began
        worked = self.processor_seconds() - used
        took.sort()
        return {
            "people": people,
            "answers": len(took),
            "answers_per_minute": round(len(took) / lasted * 60, 1),
            "median_seconds": round(statistics.median(took), 1),
            "slowest_5_percent_seconds": round(took[int(0.95 * (len(took) - 1))], 1),
            "no_room": len(no_room),
            "failed": failed,
            "processors_busy": round(worked / lasted, 2),
            "processor_seconds_per_answer": round(worked / len(took), 2),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("site", nargs="?", help="http://127.0.0.1:8080")
    parser.add_argument("--claude", type=int, metavar="PORT", help="be the stand-in for Claude")
    parser.add_argument("--container", default="demo", help="its name, to see how busy it is")
    parser.add_argument("--people", type=int, nargs="+", default=[1, 6, 12])
    parser.add_argument("--seconds", type=float, default=25)
    args = parser.parse_args()
    if args.claude:
        ThreadingHTTPServer.request_queue_size = 256
        ThreadingHTTPServer(("127.0.0.1", args.claude), StandIn).serve_forever()
    if not args.site:
        parser.error("say where the container is")
    crowd = Crowd(args.site, args.container)
    at = dt.datetime.now(dt.UTC)
    runs = []
    for people in args.people:
        runs.append(crowd.run(people, args.seconds))
        print(json.dumps(runs[-1]), flush=True)
    result = {
        "kind": "load",
        "at": at.isoformat(timespec="seconds"),
        "what": "People who ask again as soon as they have an answer, no question twice.",
        "stand_in_for_claude_seconds": [READS, ANSWERS],
        "this_computer": {"processors": os.cpu_count()},
        "runs": runs,
    }
    path = ROOT / f"evals/results/load__{at:%Y-%m-%dT%H-%M-%SZ}.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
