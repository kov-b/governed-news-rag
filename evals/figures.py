"""How many sentences does the check of figures take out of saved answers? No model, no cost.

    uv run python -m evals.figures

The check got stricter on 27 December: it looks at timelines and at answers with a count too, at
small figures with a unit, and a denial excuses only its own part of a sentence. A strict check is
worth little if it removes what is right. So every saved answer of this app goes through it again,
with the passages that Claude had. Left out are answers from a count alone, whose passages were
never saved (`evals/count_check.py` looks at those), and those whose question isn't among the
practice or test questions.

Since 29 December a figure also has to belong to the record that the sentence names. So the other
direction is counted too: into every sentence with a figure goes the figure of another document that
was found beside it, and is that one noticed?
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from pydantic import ValidationError

from evals.replay import _passages, sentences
from evals.run import QUESTIONS, RESULTS
from evals.saving import save_result
from evals.schemas import Record, load_items
from gdelt_intel.agent.guardrails import (
    _ISO_DAY,
    facts_in,
    states_what_nobody_says,
    takes_it_from_the_question,
    what_belongs_to_another,
)
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools


def with_a_neighbours_figure(sentence: str, cited: list[str], texts: dict[str, str]) -> str | None:
    """The sentence with its first figure swapped for one from a document it doesn't point at."""

    def figures(text: str) -> set[str]:
        return {fact for fact in facts_in(text) if fact.isdigit()}

    own = {f for cid in cited for f in figures(texts.get(cid, ""))}
    beside = sorted(
        {f for cid, text in texts.items() if cid not in cited for f in figures(text)} - own
    )
    numbers = re.finditer(r"(?<![\w.,-])\d{3,}(?![\w]|[.,]\d)", sentence)
    first = next((n for n in numbers if n[0] in figures(sentence)), None)  # not a year
    if not beside or first is None:
        return None
    return f"{sentence[: first.start()]}{beside[0]}{sentence[first.end() :]}"


async def measure() -> dict[str, Any]:
    items = {i.qid: i for s in ("dev", "test") for i in load_items(QUESTIONS / f"{s}.jsonl")}
    settings = Settings()
    pools = DatabasePools(settings.model_copy(update={"database_url": settings.eval_database_url}))
    await pools.open()
    answers = said = swapped = 0
    noticed = {"stands_nowhere": 0, "or_with_another_record": 0}
    out: list[dict[str, Any]] = []
    runs: list[str] = []
    try:
        for path in sorted((RESULTS / "records").glob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    r = Record.model_validate_json(line)
                except ValidationError:  # a file of another kind
                    continue
                if r.system != "agent" or r.declined or r.error or r.qid not in items:
                    continue
                passages, texts = await _passages(pools, r)
                if not passages or any(c not in passages for c in r.cited):
                    continue
                answers += 1
                runs += [path.stem] if path.stem not in runs else []
                asked = items[r.qid].question
                for text, cited in sentences(r):
                    said += 1
                    sentence = text.strip()
                    timeline = sentence.startswith("- 20")
                    own = _ISO_DAY.sub("", sentence) if timeline else sentence
                    if (
                        takes_it_from_the_question(own, asked, passages, texts)
                        or states_what_nobody_says(sentence, asked, passages, texts)
                        or what_belongs_to_another(sentence, cited, passages, texts)
                    ):
                        out.append({"run": path.stem, "question": r.qid, "sentence": sentence})
                    if wrong := with_a_neighbours_figure(sentence, cited, texts):
                        swapped += 1
                        nowhere = states_what_nobody_says(wrong, asked, passages, texts)
                        noticed["stands_nowhere"] += nowhere
                        noticed["or_with_another_record"] += nowhere or bool(
                            what_belongs_to_another(wrong, cited, passages, texts)
                        )
    finally:
        await pools.close()
    return {
        "runs": runs,
        "answers": answers,
        "sentences": said,
        "taken_out": len(out),
        "swapped_for_a_neighbours_figure": swapped,
        "noticed_as": noticed,
        "which": out,
    }


def main() -> int:
    save_result("figures", asyncio.run(measure()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
