"""How far can the AI judge be trusted? A page to check its verdicts by hand, without seeing them.

    uv run python -m evals.handcheck make side_by_side__... --number 40   # writes a page and a key
    open handcheck/index.html                                            # read, decide, download
    uv run python -m evals.handcheck read ~/Downloads/verdicts.json

No person has checked any verdict so far. The 40 of 24 December, which were called a person's,
came from other AI assistants. This takes answers to questions in people's own words. The page
doesn't say which setup wrote an answer, nor what the judge thought of it. That stands in
`handcheck/key.json`: don't open it before you are done. Git ignores the folder. What is saved in
the end is only what both said.
"""

from __future__ import annotations

import argparse
import asyncio
import html
import json
import random
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from evals.run import RESULTS, share
from evals.saving import save_result
from evals.schemas import ItemAuth
from evals.side_by_side import FOURTH, Said, without_marks
from evals.systems import as_user, passage_reader
from evals.visitors import as_on_the_page
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools

FOLDER = Path("handcheck")
PAGE = Path(__file__).parent / "handcheck.html"


def pick(said: Sequence[Said], number: int, seed: int = 28) -> list[Said]:
    """As many that the judge objects to as there are, up to half. The rest from those it accepts,
    and as evenly from both setups as they allow. Mixed, so that the order says nothing."""
    rng = random.Random(seed)  # noqa: S311
    judged = [s for s in said if s.supported is not None and s.cited]
    rng.shuffle(judged)
    no = [s for s in judged if not s.supported][: number // 2]
    yes = [s for s in judged if s.supported]
    by_setup = {
        name: [s for s in yes if s.setup == name] for name in sorted({s.setup for s in yes})
    }
    chosen = list(no)
    while len(chosen) < number and any(by_setup.values()):
        for rows in by_setup.values():
            if rows and len(chosen) < number:
                chosen.append(rows.pop())
    rng.shuffle(chosen)
    return chosen


async def _sources(chosen: Sequence[Said]) -> list[list[dict[str, str]]]:
    settings = as_on_the_page(Settings())
    who = {p["name"]: p["auth"] for p in json.loads(FOURTH.read_text(encoding="utf-8"))}
    pools = DatabasePools(settings.model_copy(update={"database_url": settings.eval_database_url}))
    await pools.open()
    try:
        read = passage_reader(pools)
        out = []
        for s in chosen:
            user = as_user(ItemAuth.model_validate(who[s.person]), "handcheck")
            passages = await read([{"chunk_id": c} for c in s.cited], user)
            out.append([{"about": p.about, "text": p.text} for p in passages if p.text])
        return out
    finally:
        await pools.close()


def make(run: str, number: int) -> int:
    saved = json.loads((RESULTS / f"{run}.json").read_text(encoding="utf-8"))
    chosen = pick([Said.model_validate(s) for s in saved["said"]], number)
    sources = asyncio.run(_sources(chosen))
    items, key = [], {"of_run": run, "answers": {}}
    for n, (s, shown) in enumerate(zip(chosen, sources, strict=True), start=1):
        name = f"a{n:02d}"
        items.append(
            {"id": name, "question": s.question, "answer": without_marks(s.reply), "sources": shown}
        )
        key["answers"][name] = {  # type: ignore[index]
            "setup": s.setup,
            "person": s.person,
            "turn": s.turn,
            "judge": s.supported,
        }
    FOLDER.mkdir(exist_ok=True)
    data = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    page = PAGE.read_text(encoding="utf-8").replace("__DATA__", data)
    (FOLDER / "index.html").write_text(page.replace("__RUN__", html.escape(run)), encoding="utf-8")
    (FOLDER / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(f"{len(items)} answers: open {FOLDER / 'index.html'}")
    return 0


def both_said(verdicts: dict[str, Any], key: dict[str, Any]) -> dict[str, Any]:
    """The person beside the judge. "Not sure" is counted apart and decides nothing."""
    rows = [
        {**about, "person_says": verdicts[name]["verdict"], "note": verdicts[name].get("note", "")}
        for name, about in key["answers"].items()
        if name in verdicts
    ]
    sure = [r for r in rows if r["person_says"] in {"yes", "no"}]

    def count(judge: bool, person: str) -> int:
        return sum(r["judge"] is judge and r["person_says"] == person for r in sure)

    return {
        "of_run": key["of_run"],
        "answers": len(rows),
        "not_sure": len(rows) - len(sure),
        "agree": share([r["judge"] is (r["person_says"] == "yes") for r in sure]),
        "both_yes": count(True, "yes"),
        "both_no": count(False, "no"),
        "only_the_judge_objects": count(False, "yes"),
        "only_the_person_objects": count(True, "no"),
        "verdicts": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("what", choices=("make", "read"))
    parser.add_argument("file", help="the name of a run, or the file that the page gave you")
    parser.add_argument("--number", type=int, default=40)
    args = parser.parse_args(argv)
    if args.what == "make":
        return make(args.file, args.number)
    key = json.loads((FOLDER / "key.json").read_text(encoding="utf-8"))
    verdicts = json.loads(Path(args.file).expanduser().read_text(encoding="utf-8"))
    save_result("handcheck__people", both_said(verdicts, key))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
