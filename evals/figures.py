"""How many sentences does the check of figures take out of saved answers? No model, no cost.

    uv run python -m evals.figures

The check got stricter on 27 December: it looks at timelines and at answers with a count too, at
small figures with a unit, and a denial excuses only its own part of a sentence. A strict check is
worth little if it removes what is right. So every saved answer of this app goes through it again,
with the passages that Claude had. Left out are answers from a count alone, whose passages were
never saved, and those whose question isn't among the practice or test questions.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
from typing import Any

from pydantic import ValidationError

from evals.replay import _passages, sentences
from evals.run import QUESTIONS, RESULTS
from evals.schemas import Record, load_items
from gdelt_intel.agent.guardrails import (
    _ISO_DAY,
    states_what_nobody_says,
    takes_it_from_the_question,
)
from gdelt_intel.config import Settings
from gdelt_intel.config_hash import get_git_sha
from gdelt_intel.db.pool import DatabasePools


async def measure() -> dict[str, Any]:
    items = {i.qid: i for s in ("dev", "test") for i in load_items(QUESTIONS / f"{s}.jsonl")}
    settings = Settings()
    pools = DatabasePools(settings.model_copy(update={"database_url": settings.eval_database_url}))
    await pools.open()
    answers = said = 0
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
                for text, _ in sentences(r):
                    said += 1
                    sentence = text.strip()
                    timeline = sentence.startswith("- 20")
                    own = _ISO_DAY.sub("", sentence) if timeline else sentence
                    if takes_it_from_the_question(
                        own, asked, passages, texts
                    ) or states_what_nobody_says(sentence, asked, passages, texts):
                        out.append({"run": path.stem, "question": r.qid, "sentence": sentence})
    finally:
        await pools.close()
    return {
        "runs": runs,
        "answers": answers,
        "sentences": said,
        "taken_out": len(out),
        "which": out,
    }


def main() -> int:
    now = dt.datetime.now(dt.UTC)
    result = {
        "schema_version": "1.0",
        "run_id": f"figures__{now:%Y-%m-%dT%H-%M-%SZ}",
        "created_at": f"{now:%Y-%m-%dT%H:%M:%SZ}",
        "git_sha": get_git_sha(),
        **asyncio.run(measure()),
    }
    text = json.dumps(result, indent=2, ensure_ascii=False)
    (RESULTS / f"{result['run_id']}.json").write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
