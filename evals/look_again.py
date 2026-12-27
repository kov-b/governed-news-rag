"""The questions that weren't helped, once more, for a person to read. Calls Claude, a few cents.

    uv run python -m evals.look_again visitors__third__2026-12-27T02-25-15Z

It says what a change does to the replies that went wrong, and it isn't a test: these questions are
known, and nothing here judges the replies. Each follow-up gets the earlier questions of its visitor
as the page would send them.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
from typing import Any

from evals.run import RESULTS, SNAPSHOT, Budget, open_systems
from evals.saving import save_result, uncommitted
from evals.systems import Agent, as_user
from evals.visitors import EARLIER, VISITORS, Turn, told
from gdelt_intel.config import Settings


async def look(run: str, max_usd: float) -> dict[str, Any]:
    saved = json.loads((RESULTS / f"{run}.json").read_text(encoding="utf-8"))
    turns = [Turn.model_validate(t) for t in saved["turns"]]
    who = {v.name: v for v in VISITORS}
    settings = Settings()
    settings = settings.model_copy(update={"eval_database_url": settings.database_url})
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    today = dt.date.fromisoformat(snapshot["windows"]["full_window"]["to"])
    budget = Budget(max_usd)
    replies: list[dict[str, Any]] = []
    async with open_systems(["agent"], settings, today, search_only=False) as systems:
        app = next(s for s in systems if isinstance(s, Agent))
        for t in turns:
            if t.helped and not t.error:
                continue
            earlier = [
                e.asked_in_full or e.question
                for e in turns
                if e.visitor == t.visitor and e.turn < t.turn
            ]
            context = {"earlier_questions": earlier[-EARLIER:]} if earlier else {}
            user = as_user(who[t.visitor].auth, f"visitor-{t.visitor.replace(' ', '-')}")
            reply, body = await app.say(t.question, user, context)
            budget.add(reply.cost_usd)
            flags = body.get("flags") or {}
            replies.append(
                {
                    "visitor": t.visitor,
                    "turn": t.turn,
                    "question": t.question,
                    "before": t.reply,
                    "why_it_did_not_help": t.reason,
                    "now": told(reply, body),
                    "declined": reply.declined,
                    "error": reply.error,
                    "failed_with": flags.get("failed_with", ""),
                    "asked_with_more_room": bool(flags.get("asked_with_more_room")),
                    "seconds": reply.seconds,
                    "cost_usd": reply.cost_usd,
                }
            )
            print(f"--- {t.visitor} {t.turn}\nQ: {t.question}\nA: {replies[-1]['now']}", flush=True)
    return {
        "of_run": run,
        "answered_by": str(settings.llm_model),
        "total_cost_usd": round(budget.spent_usd, 4),
        "replies": replies,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("run")
    parser.add_argument("--max-usd", type=float, default=0.15)
    args = parser.parse_args(argv)
    if changed := uncommitted():  # before any money is spent, not after
        raise SystemExit(f"Commit first: {', '.join(changed[:5])}")
    save_result("look_again", asyncio.run(look(args.run, args.max_usd)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
