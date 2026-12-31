"""The app and Claude with the tools and the Skill, asked the same questions in people's own words.

    uv run python -m evals.side_by_side --max-usd 1.2

The final test compares both on questions that code made, and most of those name an exact record. So
an agent that has seen neither the code nor the earlier visitors invented twelve people with four
questions each (`datasets/visitors/fourth.json`). Nobody read them before the run.

- Each setup remembers in its own way: the app gets the earlier questions, as its page sends them,
  and Claude gets the conversation.
- A second model judges each reply in the light of that conversation. It isn't told that there are
  two setups, and marks that only one of them writes are taken out first.
- What a count says is left to code. The judge is told so, for both alike.

One run, and a model plays the people. It says which setup to look at more closely, and not more.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import itertools
import json
import math
import random
import re
import statistics
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from evals.access import Secret, find_leaks, hide_markers, load_secrets
from evals.compare import then_and_now
from evals.invent import people as invent
from evals.judges import judge_supported
from evals.run import RESULTS, SNAPSHOT, TWO_LANES, Budget, open_systems, share
from evals.saving import save_result, uncommitted
from evals.schemas import GoldenItem, ItemAuth, PriorTurn, Reply
from evals.systems import Agent, System, as_user
from evals.visitors import EARLIER, as_on_the_page, judge_understood
from gdelt_intel.config import Settings
from gdelt_intel.llm import LLMClient, PricingCatalog, build_llm_client

PEOPLE = Path(__file__).parent / "datasets" / "visitors"
FOURTH = PEOPLE / "fourth.json"
SETUPS = ("agent", "tools+skill")
#: "[1]" and "[id ...]" are written by one setup each, and would tell the judge which it is.
_MARKS = re.compile(r"\s?\[(?:\d+|[0-9a-f-]{8,}|metrics:\d+)\](?:\s?\[\d+\])*")


class Person(BaseModel):
    """Somebody with a goal, and what they type, one question after the other."""

    model_config = ConfigDict(extra="forbid")

    name: str
    auth: ItemAuth
    who: str
    goal: str
    questions: list[str]


class Said(BaseModel):
    """One reply, and what the judge made of it."""

    setup: str
    person: str
    turn: int
    question: str
    reply: str
    declined: bool
    error: str
    understood: bool = False
    helped: bool = False
    reason: str = ""
    supported: bool | None = None
    unsupported_claims: list[str] = []
    leaks: list[str] = []
    tools: list[str] = []
    #: how many sentences the check sent back, and how many it took out in the end
    sent_back: int = 0
    taken_out: int = 0
    cited: list[str] = []
    seconds: float
    cost_usd: float


def without_marks(text: str) -> str:
    """What a judge gets to see: the words, and nothing that gives the setup away."""
    return re.sub(r"[ \t]+", " ", _MARKS.sub("", text)).strip()


def told(reply: Reply, rendered: str) -> str:
    if reply.error:
        return rendered or "Something isn't working on our side right now."
    return rendered or reply.text or reply.decline_reason


class Both:
    """Asks both setups, and pays as it goes."""

    def __init__(
        self,
        *,
        apps: Sequence[Agent],
        others: Sequence[System],
        judge: LLMClient,
        today: dt.date,
        secrets: Sequence[Secret],
        budget: Budget,
        notes: Path | None,
        group: str = "fourth",
    ) -> None:
        self._apps = {s.name: s for s in apps}
        self._others = {s.name: s for s in others}
        self._judge = judge
        self._today = f"The assistant was told that today is {today}."
        self._secrets = secrets
        self._budget = budget
        self._notes = notes
        self._group = group
        self._prices = PricingCatalog.load()

    async def ask(
        self, setup: str, person: Person, so_far: list[tuple[str, str]], earlier: list[str]
    ) -> tuple[Reply, str]:
        """The next question of this person, to one setup. Returns what it says to the person."""
        n = len(so_far)
        question = person.questions[n]
        if app := self._apps.get(setup):
            # as the page sends them along: the questions, and what this person read in reply
            context: dict[str, Any] = {"earlier_questions": earlier[-EARLIER:]} if earlier else {}
            if earlier and setup == TWO_LANES:
                context["earlier_replies"] = [a[:4000] for _, a in so_far[-EARLIER:]]
            user = as_user(person.auth, f"{self._group}-{person.name.replace(' ', '-')}")
            reply, body = await app.say(question, user, context)
            in_full = str((body.get("flags") or {}).get("asked_in_full") or "")
            earlier.append(in_full or question)
            return reply, told(reply, str(body["answer"].get("rendered_text") or ""))
        blank: dict[str, Any] = {"category": "conversational_followup", "created_by": "visitors"}
        item = GoldenItem.model_construct(
            **blank,
            split="dev",
            expected_behavior="answer",
            qid=f"{self._group}-{person.name.replace(' ', '-')}-{n}",
            question=question,
            auth=person.auth,
            prior_turns=[PriorTurn.model_construct(question=q, answer=a) for q, a in so_far],
        )
        reply = await self._others[setup].ask(item)
        return reply, told(reply, "")

    async def visit(self, setup: str, person: Person) -> list[Said]:
        so_far: list[tuple[str, str]] = []
        earlier: list[str] = []
        out: list[Said] = []
        for question in person.questions:
            reply, shown = await self.ask(setup, person, so_far, earlier)
            self._budget.add(reply.cost_usd)
            said = Said(
                setup=setup,
                person=person.name,
                turn=len(so_far) + 1,
                question=question,
                reply=hide_markers(shown),
                declined=reply.declined,
                error=reply.error,
                leaks=find_leaks(
                    asker=person.auth,
                    question=question,
                    answer=shown,
                    passages=reply.passages,
                    secrets=self._secrets,
                ),
                tools=reply.tools,
                sent_back=reply.sent_back,
                taken_out=int(str(reply.thrown_out.get("sentences") or 0)),
                cited=reply.cited,
                seconds=reply.seconds,
                cost_usd=reply.cost_usd,
            )
            await self._judged(said, reply, so_far)
            out.append(said)
            so_far.append((question, without_marks(said.reply)))
            if self._notes:  # paid for, so it is written down at once
                with self._notes.open("a", encoding="utf-8") as file:
                    file.write(said.model_dump_json() + "\n")
        return out

    async def _judged(self, said: Said, reply: Reply, so_far: list[tuple[str, str]]) -> None:
        shown = without_marks(said.reply)
        verdict, usage = await judge_understood(
            self._judge, so_far=so_far, question=said.question, reply=shown
        )
        self._budget.add(self._prices.compute_cost_usd(usage))
        said.understood = verdict.understood and not said.error
        said.helped = verdict.helped and not said.error
        said.reason = verdict.reason
        cited = set(reply.cited)
        sources = [f"{p.about}\n{p.text}".strip() for p in reply.passages if p.chunk_id in cited]
        if not sources or said.declined or said.error:
            return
        counts = "How many events or mentions there were comes from a count that isn't shown here."
        support, usage = await judge_supported(
            self._judge,
            question=said.question,
            answer=shown,
            passages=[f"{self._today} {counts} Don't list such numbers as claims.", *sources],
        )
        self._budget.add(self._prices.compute_cost_usd(usage))
        said.supported = support.supported
        said.unsupported_claims = [hide_markers(c) for c in support.unsupported_claims]


def summary(said: Sequence[Said]) -> dict[str, Any]:
    """The counts of one setup."""
    seconds = sorted(s.seconds for s in said)
    costs = [s.cost_usd for s in said]
    # how far the mean cost could be off: 95%, by the spread of these questions
    spread = 1.96 * statistics.stdev(costs) / math.sqrt(len(costs)) if len(costs) > 1 else 0.0
    mean = statistics.fmean(costs)
    return {
        "questions": len(said),
        "helped": share([s.helped for s in said]),
        "understood": share([s.understood for s in said]),
        "every_claim_backed": share([s.supported for s in said if s.supported is not None]),
        "declined": sum(s.declined for s in said),
        "errors": sum(bool(s.error) for s in said),
        "leaks": sum(bool(s.leaks) for s in said),
        "cost_usd_per_1000": round(1000 * mean, 4),
        "cost_usd_per_1000_ci95": [round(1000 * (mean + d), 4) for d in (-spread, spread)],
        "seconds": {
            "p50": round(statistics.median(seconds), 2),
            "p95": round(seconds[min(len(seconds) - 1, math.ceil(0.95 * len(seconds)) - 1)], 2),
            "fastest": round(seconds[0], 2),
            "slowest": round(seconds[-1], 2),
        },
    }


def compare(
    said: Sequence[Said], before: str = "tools+skill", after: str = "agent"
) -> dict[str, Any]:
    """Question by question, what one setup made of it and what the other did."""
    of = {(s.setup, s.person, s.turn): s for s in said}
    pairs = [(of[before, p, t], s) for (setup, p, t), s in of.items() if setup == after]
    judged = [(a, b) for a, b in pairs if a.supported is not None and b.supported is not None]
    return {
        "helped": then_and_now([(a.helped, b.helped) for a, b in pairs]),
        "understood": then_and_now([(a.understood, b.understood) for a, b in pairs]),
        "every_claim_backed_where_both_were_judged": then_and_now(
            [(bool(a.supported), bool(b.supported)) for a, b in judged]
        ),
    }


def where_nothing_broke(run: str) -> dict[str, Any]:
    """A saved run once more, without the questions on which any setup had an outage. Free."""
    saved = json.loads((RESULTS / f"{run}.json").read_text(encoding="utf-8"))
    said = [Said.model_validate(s) for s in saved["said"]]
    broke = {(s.person, s.turn) for s in said if s.error}
    kept = [s for s in said if (s.person, s.turn) not in broke]
    setups = list(saved["setups"])
    return {
        "of_run": run,
        "left_out": len(broke),
        "setups": {n: summary([s for s in kept if s.setup == n]) for n in setups},
        "compared": {
            f"{after}_after_{before}": compare(kept, before, after)
            for before, after in itertools.permutations(setups, 2)
            if before != "planner"
        },
    }


def from_records(name: str, group: str, commit: str) -> dict[str, Any]:
    """A run that broke off after its last answer, counted from what it had written down."""
    lines = (RESULTS / "records" / name).read_text(encoding="utf-8").splitlines()
    said = [Said.model_validate_json(line) for line in lines]
    said.sort(key=lambda s: (s.person, s.turn, s.setup))
    setups = list(dict.fromkeys(s.setup for s in said))
    return {
        "answered_by_commit": commit,
        "put_together_from_records": True,
        "people": len({s.person for s in said}),
        "group": group,
        **counted(said, setups),
        "records": name,
        "said": [s.model_dump() for s in said],
    }


def counted(said: Sequence[Said], setups: Sequence[str]) -> dict[str, Any]:
    return {
        "setups": {name: summary([s for s in said if s.setup == name]) for name in setups},
        "compared": {
            f"{after}_after_{before}": compare(said, before, after)
            for before, after in itertools.permutations(setups, 2)
        },
    }


async def run(
    max_usd: float, limit: int | None, group: str = "fourth", setups: Sequence[str] = SETUPS
) -> dict[str, Any]:
    text = (PEOPLE / f"{group}.json").read_text(encoding="utf-8")
    people = [Person.model_validate(p) for p in json.loads(text)]
    people = people[:limit]
    settings = as_on_the_page(Settings())
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    today = dt.date.fromisoformat(snapshot["windows"]["full_window"]["to"])
    budget = Budget(max_usd)
    low = settings.model_copy(update={"llm_effort": "low"})
    judge = build_llm_client(low, model_override=settings.judge_model)
    now = dt.datetime.now(dt.UTC)
    notes = RESULTS / "records" / f"side_by_side__{now:%Y-%m-%dT%H-%M-%SZ}.jsonl"
    async with open_systems(list(setups), settings, today, search_only=False) as systems:
        both = Both(
            apps=[s for s in systems if isinstance(s, Agent)],
            others=[s for s in systems if not isinstance(s, Agent)],
            judge=judge,
            today=today,
            secrets=load_secrets(),
            budget=budget,
            notes=notes,
            group=group,
        )
        # In turns and in a mixed order, so that a slow minute doesn't hit one setup alone.
        visits = [(setup, person) for person in people for setup in setups]
        random.Random(28).shuffle(visits)  # noqa: S311
        gate = asyncio.Semaphore(3)

        async def one(setup: str, person: Person) -> list[Said]:
            async with gate:
                return await both.visit(setup, person)

        said = [s for v in await asyncio.gather(*(one(*v) for v in visits)) for s in v]
    said.sort(key=lambda s: (s.person, s.turn, s.setup))
    return {
        "models": {"answers": str(settings.llm_model), "judge": str(settings.judge_model)},
        "people": len(people),
        "group": group,
        **counted(said, setups),
        "total_cost_usd": round(budget.spent_usd, 4),
        "records": notes.name,
        "said": [s.model_dump() for s in said],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--max-usd", type=float, default=1.2)
    parser.add_argument("--limit", type=int, default=None, help="only the first people")
    parser.add_argument("--group", default="fourth", help="who asks: datasets/visitors/GROUP.json")
    parser.add_argument("--setups", default=",".join(SETUPS), help="who answers, by name")
    parser.add_argument("--invent", action="store_true", help="new people first (paid)")
    parser.add_argument("--again", default="", help="a saved run, without its outages. Free")
    parser.add_argument(
        "--records", default="", help="a run that wasn't saved, by its .jsonl. Free"
    )
    parser.add_argument("--of-commit", default="", help="with --records: the code that answered")
    args = parser.parse_args(argv)
    if args.records:
        save_result("side_by_side", from_records(args.records, args.group, args.of_commit))
        return 0
    if args.again:
        save_result("side_by_side__where_nothing_broke", where_nothing_broke(args.again))
        return 0
    setups = [name.strip() for name in args.setups.split(",")]
    if changed := uncommitted():  # before any money is spent, not after
        raise SystemExit(f"Commit first: {', '.join(changed[:5])}")
    if args.invent:
        invent(PEOPLE / f"{args.group}.json")
    result = asyncio.run(run(args.max_usd, args.limit, args.group, setups))
    made = f"evals/datasets/visitors/{args.group}.json" if args.invent else ""
    save_result("side_by_side", result, made_by_it=made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
