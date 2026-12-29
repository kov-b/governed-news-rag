"""Several records in one question: does the page with each limit reach Claude? No model, no cost.

    uv run python -m evals.named_records

No question of the exams names two records, and on the live demo the second one got lost: "What
reserve limits do records ACM-2048 and ACM-2066 set?" (29 December 2026). This sends questions with
one to four real records of the demo through the real app. In Claude's place stands something that
only looks which of the limits it was given to read.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import random
import re
from typing import Any

import httpx
import psycopg

from evals.run import open_systems, share
from evals.saving import save_result
from evals.systems import Agent
from gdelt_intel.agent import CitationResponse, Intent
from gdelt_intel.agent.state import ReformulatedQuery
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.llm.resilience import ProviderUnavailableError
from gdelt_intel.logging import configure_logging

_LIMIT = re.compile(r"control record ([A-Z]{3}-\d{4}) [^.]*? ceiling of ([\d.,]*\d [^\s.]+)")
_DEMO = "gdelt_rag_demo"


class LooksWhatItWasGiven:
    """Stands in Claude's place and declines everything. With `parts` it reads a question the way
    Claude often does: one search for each of the first two records."""

    model_name = "none"

    def __init__(self) -> None:
        self.prompt, self.parts = "", list[str]()

    async def generate_text(self, **_: Any) -> Any:
        raise ProviderUnavailableError("nobody writes here")

    async def generate_structured(self, *, prompt: str, schema: Any, **_: Any) -> Any:
        usage = LLMUsage(model="fake-llm")
        if schema is Intent and self.parts:
            return Intent(task="compare", about="company files", sub_queries=self.parts), usage
        if schema is CitationResponse:
            self.prompt = prompt
            return CitationResponse(abstained=True, abstain_reason="Only here to look."), usage
        if schema is ReformulatedQuery:
            return ReformulatedQuery(query="other words"), usage
        raise ProviderUnavailableError("nobody reads here")


def _limits(settings: Settings) -> dict[str, str]:
    """Each record of the demo company, and the limit that its file sets."""
    dsn = settings.database_url_maint.get_secret_value()
    with psycopg.connect(dsn) as conn:
        texts = conn.execute(
            "SELECT text FROM chunks WHERE tenant_id = 'acme_corp' AND deleted_at IS NULL"
        ).fetchall()
    found = [_LIMIT.search(" ".join(str(t).split())) for (t,) in texts]
    return dict(sorted((m.group(1), m.group(2)) for m in found if m))


async def measure(questions: int, seed: int) -> dict[str, Any]:
    base = Settings()

    def in_the_demo(url: str) -> str:
        return url.rsplit("/", 1)[0] + f"/{_DEMO}"

    urls = {k: getattr(base, k) for k in ("eval_database_url", "database_url_maint")}
    base = base.model_copy(
        update={k: type(v)(in_the_demo(v.get_secret_value())) for k, v in urls.items()}
    )
    configure_logging("ERROR")
    limits = _limits(base)
    pick = random.Random(seed)  # noqa: S311 - a sample that can be drawn again, not a secret
    claude = LooksWhatItWasGiven()
    who = RequestAuthContext(tenant_id="acme_corp", role="restricted", user_id="named-records")
    out: dict[str, Any] = {}
    day = dt.date(2026, 12, 13)
    async with open_systems(["agent"], base, day, search_only=True, instead=claude) as systems:
        agent = next(s for s in systems if isinstance(s, Agent))
        for many in (1, 2, 3, 4):
            for searches in (1, 2)[: min(many, 2)]:
                read, whole = [], []
                for _ in range(questions):
                    named = pick.sample(list(limits), many)
                    claude.prompt = ""
                    claude.parts = (
                        [f"What reserve limit does record {n} set?" for n in named]
                        if searches == 2 == many
                        else [f"What limits do {' and '.join(named[i::2])} set?" for i in (0, 1)]
                        if searches == 2
                        else []
                    )
                    listed = " and ".join(filter(None, [", ".join(named[:-1]), named[-1]]))
                    try:
                        await agent.say(f"What reserve limits do records {listed} set?", who, {})
                    except httpx.HTTPError as exc:  # an answer that never came gave nothing
                        print(type(exc).__name__)
                    has = [limits[n] in claude.prompt for n in named]
                    read += has
                    whole.append(all(has))
                name = f"{many}_named_{searches}_{'search' if searches == 1 else 'searches'}"
                out[name] = {"limits_read": share(read), "questions_with_all": share(whole)}
                print(name, out[name]["limits_read"]["share"], out[name]["questions_with_all"])
    return {"records": len(limits), "seed": seed, "questions_each": questions, "by": out}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--questions", type=int, default=30, help="for each number of records")
    parser.add_argument("--seed", type=int, default=2066)
    args = parser.parse_args(argv)
    save_result("named_records", asyncio.run(measure(args.questions, args.seed)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
