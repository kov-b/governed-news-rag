"""Stands in for Claude, so that the real container can be tried in a real browser for nothing.

It has no opinion and no memory. It looks through the passages it was given for the record, or else
the names, that the question mentions, and quotes what stands there. A question without either gets
the sentence that has most of its words. If nothing there mentions them it declines, as Claude
would. So what it says shows what this person's search has found, and Acme's secret can only come
out of it if the database handed the secret over.

Where it is given tools, it searches once for what was asked and then answers from what came back.

    docker exec --detach CONTAINER python /stand-in/stand_in.py
"""

from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

PORT = 18097
PASSAGE = re.compile(
    r'<untrusted_document id="([^"]+)"[^>]*? date="([^"]*)"([^>]*)>\n(.*?)\n</untrusted_document>',
    re.S,
)
RECORD = re.compile(r"\b[A-Z]{3}-\d{4}\b")
COUNT = "total_events"
NAME = re.compile(r"(?<=[a-z] )[A-Z][a-z]+")
WORD = re.compile(r"\b(?!(?:what|when|which|does|will|have|much|many)\b)[a-z0-9]{4,}", re.I)
MONTHS = "January February March April May June July August September October November December"


def quote(title: str, text: str, wanted: str) -> str | None:
    """A headline, a count, what a file says about a record, or how a file begins."""
    if wanted == COUNT:
        counted = re.search(rf'"{COUNT}":\s*(\d+)', text)
        return f"There were {counted[1]} events." if counted else None
    if headline := re.search(r'Headline: "(.+?)"\.', text):
        said = headline[1] if headline[1][-1] in ".!?" else f"{headline[1]}."
        return said if wanted in text else None
    about = rf"^[^.\n]*\brecord {wanted}\b[^.\n]*\."
    sentence = re.search(about if RECORD.match(wanted) else r"^[A-Z][^.\n]{40,}\.", text, re.M)
    return sentence[0] if sentence and wanted in f"{title} {text}" else None


def closest(question: str, text: str) -> str | None:
    """The sentence that has most words in common with the question. Fewer than three are chance."""
    asked = {word.lower() for word in WORD.findall(question)}
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    shared = [len(asked & {word.lower() for word in WORD.findall(s)}) for s in sentences]
    return sentences[shared.index(max(shared))] if max(shared) >= 3 else None


def answer(prompt: str, *, as_list: bool) -> dict[str, Any]:
    question, _, evidence = prompt.partition("\n\nEvidence:\n")
    question = question.partition("\n")[0]
    names = [name for name in NAME.findall(question) if name not in MONTHS]
    of_news = ["Headline"] if re.search(r"news|happen", question) else []
    wanted = RECORD.findall(question)[:1] or names[:1] or of_news
    if "How many" in question:
        wanted = [COUNT]
    said = [
        {"text": text, "date": day, "source_ids": [source]}
        for source, day, title, passage in PASSAGE.findall(evidence)
        if (text := quote(title, passage, wanted[0]) if wanted else closest(question, passage))
    ]
    if not said:
        reason = f"None of the documents I was given mentions {wanted[0] if wanted else 'that'}."
        return {"sentences": [], "abstained": True, "abstain_reason": reason}
    if as_list:
        return {"timeline_entries": said[:3]}
    return {"sentences": [{k: v for k, v in one.items() if k != "date"} for one in said[:2]]}


def with_tools(messages: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    """The free lane: first a search, and then sentences with the words that prove them."""
    asked = str(messages[0]["content"])
    question = asked.rpartition("\n\n")[2]
    before = re.findall(r"<earlier_question>(.*?)</", asked)
    follow_up = re.fullmatch(r"And in (\w+)\?", question)
    if follow_up and before:
        question = NAME.sub(follow_up[1], before[-1], count=1)
    results = [
        json.loads(block["content"])
        for message in messages[1:]
        if message["role"] == "user" and isinstance(message["content"], list)
        for block in message["content"]
        if block["type"] == "tool_result" and not block.get("is_error")
    ]
    names = [name for name in NAME.findall(question) if name not in MONTHS]
    if not results:  # as Claude would, by the places and not by the whole sentence
        return "hybrid_search", {"query": " ".join(names) or question}
    found = [p for result in results for p in result["passages"]]
    said = [
        {"text": f"{names[0]}: {text}" if names else text, "proofs": [_proof(p, text)]}
        for p in found
        if (
            text := quote(p["title"], p["text"], names[0])
            if names
            else closest(question, p["text"])
        )
    ]
    nothing = {"text": "I found nothing about that in the documents I can read.", "proofs": []}
    return "", {"sentences": said[:2] or [nothing]}


def _proof(passage: dict[str, Any], text: str) -> dict[str, str]:
    return {"source_id": passage["source_id"], "quote": text[:300]}


def fill_in(fields: dict[str, Any], prompt: str, instructions: str) -> dict[str, Any]:
    """Claude is always asked to fill in a form. Which one tells what the request is for."""
    if "sentences" in fields:
        return answer(prompt, as_list="ONLY timeline_entries" in instructions)
    if "danger" in fields:
        return {"words": "", "danger": "no"}
    if "task" in fields:  # code reads places, days and record numbers itself
        return {"task": "timeline" if "What happened" in prompt else "lookup"}
    asked = re.findall(r"<(?:earlier|last)_question>(.*?)</", prompt) or ["news"]
    follow_up = re.fullmatch(r"And in (\w+)\?", asked[-1])
    if follow_up and len(asked) > 1:
        asked.append(NAME.sub(follow_up[1], asked[-2], count=1))
    return {"question": asked[-1], "query": asked[-1]}


class StandIn(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_: Any) -> None:
        return

    def do_POST(self) -> None:
        asked = json.loads(self.rfile.read(int(self.headers["content-length"])))
        form = (asked.get("output_config") or {}).get("format") or {}
        fields = (form.get("schema") or {}).get("properties") or {}
        tool, reply = (
            with_tools(asked["messages"])
            if asked.get("tools")
            else ("", fill_in(fields, asked["messages"][-1]["content"], str(asked.get("system"))))
        )
        call = {"type": "tool_use", "id": "toolu_1", "name": tool, "input": reply}
        text = {"type": "text", "text": json.dumps(reply)}
        body = json.dumps(
            {
                "id": "msg",
                "type": "message",
                "role": "assistant",
                "model": asked["model"],
                "content": [call if tool else text],
                "stop_reason": "tool_use" if tool else "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            }
        ).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), StandIn).serve_forever()
