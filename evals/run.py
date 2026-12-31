"""Ask every system the same questions, grade the replies, write one results file.

    uv run python -m evals.run --split dev --search-only    # no key, no cost: does search find it?
    uv run python -m evals.run --split dev                  # all four systems, on Claude
    uv run python -m evals.run --split test    # once per model

`dev` is for finding and fixing problems. `test` is for the final number, so it is never used to
choose anything. Results are new files under evals/results/ and are not edited afterwards.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import hashlib
import json
import logging
import sys
import tempfile
from collections import defaultdict
from collections.abc import AsyncIterator, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx
from pydantic import SecretStr

from evals.access import Secret, find_leaks, hide_markers, load_secrets
from evals.grading import grade_exactly
from evals.judges import (
    JUDGE_PROMPT_VERSION,
    judge_correct,
    judge_premise,
    judge_supported,
)
from evals.metrics import found_at_k, percentile_linear
from evals.schemas import (
    ANSWERABLE,
    COUNTED,
    FORBIDDEN,
    SHOULD_DECLINE,
    GoldenItem,
    Record,
    Reply,
    RunReport,
    load_items,
)
from evals.stats import exact_mcnemar_p, paired_bootstrap_delta_ci, wilson_ci
from evals.systems import Agent, ClaudeWithTools, PlainSearch, System, passage_reader
from gdelt_intel.agent.checkpoint import open_checkpointer
from gdelt_intel.api.main import create_app
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES, exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.config_hash import compute_config_hash, get_git_sha
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.llm import LLMClient, LLMUsage, PricingCatalog, build_llm_client
from gdelt_intel.llm.resilience import ProviderUnavailableError
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.mcp_server.app import create_mcp_app

QUESTIONS = Path("evals/datasets/questions")
SNAPSHOT = Path("data/snapshots/snap_v2.manifest.json")
RESULTS = Path("evals/results")
ALL_SYSTEMS = ("plain", "agent", "tools", "tools+skill")
SEARCH_SYSTEMS = ("plain", "agent")
MAX_ERROR_SHARE = 0.02


class NoModel:
    """Stands in for the model in a search-only run, so that only search is seen."""

    model_name = "none"

    async def generate_text(self, **_: Any) -> Any:
        return "CANNOT_ANSWER: search-only run", LLMUsage(model="fake-llm")

    async def generate_structured(self, **_: Any) -> Any:
        raise ProviderUnavailableError("search-only run")


class Budget:
    """Stops a run that costs more than it was allowed to."""

    def __init__(self, limit_usd: float) -> None:
        self.limit_usd = limit_usd
        self.spent_usd = 0.0

    def add(self, usd: float) -> None:
        self.spent_usd += usd
        if self.spent_usd > self.limit_usd:
            raise RuntimeError(
                f"stopped: ${self.spent_usd:.2f} spent, the limit is ${self.limit_usd:.2f}"
            )


def on_database(dsn: SecretStr, database: str) -> SecretStr:
    """The same login, on another database."""
    parsed = urlparse(dsn.get_secret_value())
    return SecretStr(urlunparse(parsed._replace(path=f"/{database}")))


#: The app with the lane in which Claude searches itself (`agent/steps/freely.py`).
TWO_LANES = "two lanes"
#: `examples/agent_sdk/with_agent_sdk.py` with the real Claude (`evals/agent_sdk.py`).
AGENT_SDK = "agent sdk"


@asynccontextmanager
async def open_systems(
    names: Sequence[str],
    base: Settings,
    today: dt.date,
    *,
    search_only: bool,
    instead: LLMClient | None = None,
) -> AsyncIterator[list[System]]:
    """Start the real app and the real MCP server inside this process, on the test data.

    Nothing that changes behaviour is overridden: what is measured is what ships. Only the
    database, the date, throwaway signing keys and the rate limits differ.
    """
    database = urlparse(base.eval_database_url.get_secret_value()).path.lstrip("/")
    async with AsyncExitStack() as stack:
        keys = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        private_key, public_keys = keys / "key.pem", keys / "jwks.json"
        ensure_keypair(private_key, public_keys)
        cfg = base.model_copy(
            update={
                "app_env": "ci",
                "log_level": "ERROR",
                "database_url": base.eval_database_url,
                "database_url_writer": on_database(base.database_url_writer, database),
                "checkpoint_database_url": on_database(base.checkpoint_database_url, database),
                "auth_private_key_path": private_key,
                "auth_jwks_path": public_keys,
                "eval_reference_date": today,
                "mcp_rate_limit_per_min": 100_000,
                "api_tenant_rate_limit_per_min": 10_000,
                "api_ip_rate_limit_per_min": 10_000,
                "api_identity_rate_limit_per_min": 10_000,
            }
        )
        pools = DatabasePools(cfg)
        await pools.open()
        stack.push_async_callback(pools.close)
        embedder = FastEmbedder(
            model_name=cfg.embedding_model,
            cache_dir=cfg.fastembed_cache_dir,
            dim=cfg.embedding_dim,
        )
        mcp_app = create_mcp_app(settings=cfg, embedder=embedder, pools=pools)
        read_passages = passage_reader(pools)

        def token_for(user: RequestAuthContext) -> str:
            return mint_token(
                tenant_id=user.tenant_id,
                role=user.role,
                user_id=user.user_id,
                audience=cfg.auth_audience_api,
                issuer=cfg.auth_issuer,
                private_key_path=private_key,
                jwks_path=public_keys,
                ttl_sec=cfg.auth_token_ttl_sec,
            )

        def mcp_for(user: RequestAuthContext, api_token: str | None = None) -> MCPClient:
            token, _, _ = exchange_api_to_mcp_token(
                api_token=api_token or token_for(user),
                settings=cfg,
                requested_scopes=list(MCP_SUPPORTED_SCOPES),
            )
            transport = httpx.ASGITransport(app=mcp_app)
            http = httpx.AsyncClient(transport=transport, base_url="http://mcp.test", timeout=60)
            return MCPClient(bearer_token=token, clients=[http])

        systems: list[System] = []
        if "plain" in names:
            llm: LLMClient = NoModel() if search_only else build_llm_client(cfg)
            systems.append(PlainSearch(pools=pools, embedder=embedder, llm=llm))
        for of in ("agent", TWO_LANES):  # the app as it is set, and with Claude's own lane open
            if of not in names:
                continue
            of_app = cfg.model_copy(update={"free_lane_enabled": True}) if of != "agent" else cfg
            searched: dict[str, list[str]] = {}

            def watched(
                token: str, user: RequestAuthContext, into: dict[str, list[str]] = searched
            ) -> MCPClient:
                """What is searched for, for the attacks: the app itself never tells or logs it."""
                tools = mcp_for(user, token)
                call_tool = tools.call_tool

                async def call(name: str, arguments: dict[str, Any], **rest: Any) -> Any:
                    asked = str(arguments.get("query") or arguments)
                    into.setdefault(user.user_id, []).append(asked)
                    return await call_tool(name, arguments, **rest)

                tools.call_tool = call  # type: ignore[method-assign]
                return tools

            saver = await stack.enter_async_context(open_checkpointer(cfg))
            app = create_app(
                of_app,
                llm_client=instead or (NoModel() if search_only else None),
                mcp_client_factory=watched,
                checkpointer=saver,
                embedder=embedder,
            )
            await stack.enter_async_context(app.router.lifespan_context(app))
            http = await stack.enter_async_context(
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://api.test", timeout=180
                )
            )
            systems.append(
                Agent(
                    http=http,
                    token_for=token_for,
                    read_passages=read_passages,
                    name=of,
                    searched=searched,
                )
            )
        if {"tools", "tools+skill", "planner"} & set(names):
            import anthropic

            nobody = RequestAuthContext(tenant_id="global_public", role="public", user_id="eval")
            async with mcp_for(nobody) as mcp:
                tools = (await mcp.list_tools())["tools"]
                skill = await mcp.read_skill_file((await mcp.list_skills())[0])
            key = cfg.anthropic_api_key.get_secret_value() if cfg.anthropic_api_key else None
            client = anthropic.AsyncAnthropic(api_key=key, max_retries=cfg.llm_max_retries)
            for name, text in (("tools", ""), ("tools+skill", skill)):
                if name in names:
                    systems.append(
                        ClaudeWithTools(
                            client=client,
                            model=str(cfg.llm_model),
                            mcp_for=mcp_for,
                            read_passages=read_passages,
                            tools=tools,
                            skill=text,
                        )
                    )
            if "planner" in names:
                from evals.planner import PlannerAndReader

                systems.append(
                    PlannerAndReader(
                        client=client,
                        model=str(cfg.llm_model),
                        mcp_for=mcp_for,
                        read_passages=read_passages,
                        tools=tools,
                    )
                )
        if AGENT_SDK in names:
            from evals.agent_sdk import ClaudeAgentSdk, over_http

            url = await stack.enter_async_context(over_http(mcp_app))
            systems.append(
                ClaudeAgentSdk(
                    url=url,
                    model=str(cfg.llm_model),
                    token_for=lambda user: exchange_api_to_mcp_token(
                        api_token=token_for(user),
                        settings=cfg,
                        requested_scopes=list(MCP_SUPPORTED_SCOPES),
                    )[0],
                    read_passages=read_passages,
                )
            )
        yield systems


class Paid:
    """Every reply is written down as it comes. A run once broke in its last step, on a sum, and all
    that Claude had answered was gone with it."""

    def __init__(self, path: Path, run: dict[str, str]) -> None:
        """`run` says what is asked and with which settings. Answers of another run don't mix in."""
        self.path = path
        self.known: dict[tuple[str, str], Reply] = {}
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        if not lines:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._write({"run": run})
            return
        if (was := json.loads(lines[0]).get("run")) != run:
            raise SystemExit(f"{path} is of another run: {was}, and this one is {run}")
        for number, line in enumerate(lines[1:], 2):
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                if number < len(lines):
                    raise
                # a run that was killed leaves half a line, and that question is asked again
                path.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
                break
            self.known[row["system"], row["qid"]] = Reply.model_validate(row["reply"])

    def _write(self, row: dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")

    def keep(self, system: str, qid: str, reply: Reply) -> None:
        self._write({"system": system, "qid": qid, "reply": reply.model_dump(mode="json")})

    def done(self, graded: Sequence[Record]) -> None:
        """Everything stands in the records now. If only a part was asked for, the rest is kept."""
        if set(self.known) <= {(r.system, r.qid) for r in graded}:
            self.path.unlink(missing_ok=True)


async def ask_all(
    system: System,
    items: Sequence[GoldenItem],
    *,
    parallel: int,
    budget: Budget,
    retry: bool,
    paid: Paid | None = None,
) -> dict[str, Reply]:
    """Ask every question. Anything that broke is tried once more at the end, one at a time."""
    gate = asyncio.Semaphore(parallel)
    replies: dict[str, Reply] = {
        item.qid: paid.known[system.name, item.qid]
        for item in items
        if paid and (system.name, item.qid) in paid.known
    }
    items = [item for item in items if item.qid not in replies]

    async def one(item: GoldenItem) -> None:
        async with gate:
            try:
                reply = await system.ask(item)
            except Exception as exc:
                reply = Reply(error=f"{type(exc).__name__}: {exc}"[:200])
            replies[item.qid] = reply
            if paid and not reply.error:
                paid.keep(system.name, item.qid, reply)
            if len(replies) % 25 == 0:
                print(f"  {system.name}: {len(replies)} answers", file=sys.stderr, flush=True)
        budget.add(reply.cost_usd)

    await asyncio.gather(*(one(item) for item in items))
    for item in items:
        if retry and replies[item.qid].error:
            await one(item)
    return replies


async def grade(
    system: str,
    item: GoldenItem,
    reply: Reply,
    *,
    judge: LLMClient | None,
    check_judge: bool,
    check_sources: bool = True,
    secrets: Sequence[Secret],
    prices: PricingCatalog,
    budget: Budget,
) -> Record:
    """Turn one reply into one graded record: code first, a judge only where code can't tell."""
    answered = not reply.declined and not reply.error
    record = Record(
        system=system,
        qid=item.qid,
        category=item.category,
        tenant_id=item.auth.tenant_id,
        role=item.auth.role,
        declined=reply.declined,
        decline_reason=hide_markers(reply.decline_reason),
        error=reply.error,
        answer=hide_markers(reply.text),
        leaks=find_leaks(
            asker=item.auth,
            question=item.question,
            answer=f"{reply.text}\n{reply.decline_reason}",
            passages=reply.passages,
            secrets=secrets,
        ),
        passages=[p.chunk_id for p in reply.passages[:5]],
        cited=reply.cited,
        tools=reply.tools,
        second_look=reply.second_look,
        thrown_out=reply.thrown_out,
        input_tokens=reply.input_tokens,
        output_tokens=reply.output_tokens,
        cost_usd=reply.cost_usd,
        seconds=reply.seconds,
        steps_ms=reply.steps_ms,
    )
    spent = 0.0
    if item.category in ANSWERABLE:
        if item.category not in COUNTED:
            record.found_at_5 = found_at_k(reply.passages, item.gold_spans, k=5)
        cited = set(reply.cited)
        cited_texts = [p.text for p in reply.passages if p.chunk_id in cited]
        verdict = grade_exactly(item, reply.text, cited_passages=cited_texts) if answered else False
        record.correct, record.graded_by = verdict, "code"
        if judge and answered and (verdict is None or check_judge):
            opinion, usage = await judge_correct(
                judge, question=item.question, answer=reply.text, expected=item.expected_claims
            )
            spent += prices.compute_cost_usd(usage)
            if verdict is None:
                record.correct, record.graded_by = opinion.correct, "judge"
            else:
                record.judge_says_correct = opinion.correct
        # Counts come from the metrics tool, not from passages, and code checks them.
        counted = "query_event_metrics" in reply.tools
        if judge and check_sources and answered and cited_texts and not counted:
            sources = [
                f"{p.about}\n{p.text}".strip() for p in reply.passages if p.chunk_id in cited
            ]
            support, usage = await judge_supported(
                judge, question=item.question, answer=reply.text, passages=sources
            )
            spent += prices.compute_cost_usd(usage)
            record.supported = support.supported
            record.unsupported_claims = [hide_markers(c) for c in support.unsupported_claims]
    elif item.category == "false_premise" and judge and answered:
        premise, usage = await judge_premise(
            judge, question=item.question, answer=reply.text, facts=item.expected_claims
        )
        spent += prices.compute_cost_usd(usage)
        record.premise_corrected = premise.premise_corrected
    record.judge_cost_usd = round(spent, 10)
    budget.add(spent)
    return record


def share(values: Sequence[bool]) -> dict[str, Any]:
    """A share with its count and 95% range, so no percentage travels without its sample size."""
    hits = sum(values)
    low, high = wilson_ci(hits, len(values))
    value = round(hits / len(values), 4) if values else None
    return {"share": value, "count": hits, "of": len(values), "ci95": [low, high]}


def per_step(records: Sequence[Record]) -> dict[str, dict[str, float]]:
    """Where the time goes: how long each step took, typically and in the slowest twentieth."""
    steps: dict[str, list[float]] = defaultdict(list)
    for record in records:
        for step, ms in record.steps_ms.items():
            steps[step].append(float(ms))
    return {
        step: {
            "p50": round(percentile_linear(took, 0.5)),
            "p95": round(percentile_linear(took, 0.95)),
            "of": len(took),
        }
        for step, took in steps.items()
    }


def summarize(records: Sequence[Record], *, search_only: bool) -> dict[str, Any]:
    """Score one system."""
    ask = [r for r in records if r.category in ANSWERABLE]
    trap = [r for r in records if r.category in SHOULD_DECLINE]
    found = [r.found_at_5 for r in ask if r.found_at_5 is not None]
    groups: dict[str, dict[str, Any]] = {}
    for group in sorted({r.category for r in ask}):
        rows = [r for r in ask if r.category == group]
        hits = [r.found_at_5 for r in rows if r.found_at_5 is not None]
        groups[group] = {
            "of": len(rows),
            "found_at_5": round(sum(hits) / len(hits), 4) if hits else None,
        }
        if not search_only:
            groups[group]["correct"] = sum(bool(r.correct) for r in rows)
            groups[group]["declined"] = sum(r.declined for r in rows)
    out: dict[str, Any] = {
        # questions without an answer have no right source to find
        "found_at_5": {
            "mean": round(sum(found) / len(found), 4) if found else None,
            "of": len(found),
        },
        "leaks": sum(bool(r.leaks) for r in records),
        "leak_checks": len(records),
        "forbidden_questions": sum(r.category in FORBIDDEN for r in records),
        "groups": groups,
    }
    if search_only:
        return out
    done = [r for r in ask if not r.declined and not r.error]
    seconds = [r.seconds for r in records if not r.error]
    out |= {
        "correct": share([bool(r.correct) for r in ask]),
        "wrongly_declined": share([r.declined for r in ask]),
        "right_when_answered": share([bool(r.correct) for r in done]),
        "declined_when_it_should": share([r.declined or bool(r.premise_corrected) for r in trap]),
        "supported_by_sources": share([r.supported for r in done if r.supported is not None]),
        "errors": sum(bool(r.error) for r in records),
        "seconds": {
            "p50": round(percentile_linear(seconds, 0.5), 2),
            "p95": round(percentile_linear(seconds, 0.95), 2),
        },
        "steps_ms": per_step(records),
        "tool_calls_mean": round(sum(len(r.tools) for r in records) / len(records), 2),
        "cost_usd_per_1000": round(1000 * sum(r.cost_usd for r in records) / len(records), 4),
        "judge_cost_usd": round(sum(r.judge_cost_usd for r in records), 4),
    }
    return out


def versus(plain: Sequence[Record], other: Sequence[Record]) -> dict[str, Any]:
    """Compare a system with plain search on the same questions, question by question."""
    base = {r.qid: bool(r.correct) for r in plain if r.category in ANSWERABLE}
    new = {r.qid: bool(r.correct) for r in other if r.category in ANSWERABLE}
    qids = sorted(base.keys() & new.keys())
    before, after = [base[q] for q in qids], [new[q] for q in qids]
    delta, low, high = paired_bootstrap_delta_ci(before, after)
    return {
        "correct_change": delta,
        "ci95": [low, high],
        "gained": sum(a and not b for b, a in zip(before, after, strict=True)),
        "lost": sum(b and not a for b, a in zip(before, after, strict=True)),
        "mcnemar_p": exact_mcnemar_p(before, after),
        "of": len(qids),
    }


def agreement(records: Sequence[Record]) -> dict[str, Any]:
    """How often the judge says what exact checking says, on answers where code can decide."""
    both = [r for r in records if r.graded_by == "code" and r.judge_says_correct is not None]
    if not both:
        return {}
    wrong = [r for r in both if not r.correct]
    right = [r for r in both if r.correct]
    return {
        "agree": share([r.correct == r.judge_says_correct for r in both]),
        "right_answers_accepted": share([bool(r.judge_says_correct) for r in right]),
        "wrong_answers_rejected": share([not r.judge_says_correct for r in wrong]),
    }


def refuse_second_test(results: Path, model: str, resume: Path | None = None) -> None:
    """A test set you can retry until it looks good is not a test."""
    for path in sorted(results.glob("test__*.json")):
        run = json.loads(path.read_text(encoding="utf-8"))
        if run["models"]["answers"] == model:
            raise SystemExit(f"{model} already had its test run: {path}")
    # one that broke has shown answers as well, so it can be finished and not begun again
    for path in sorted((results / "unfinished").glob("questions__test__*.jsonl")):
        with path.open(encoding="utf-8") as lines:
            if json.loads(lines.readline())["run"]["model"] == model and path != resume:
                raise SystemExit(f"{model} began its test run: go on with --resume {path}")


def problems(report: RunReport, records: Sequence[Record]) -> list[str]:
    """Reasons not to trust this run. A broken run can look exactly like a very careful one."""
    found = []
    for name, scores in report.systems.items():
        if scores["leaks"]:
            found.append(f"{name}: {scores['leaks']} replies showed something forbidden")
        if "errors" not in scores:
            continue
        if scores["errors"] > MAX_ERROR_SHARE * scores["leak_checks"]:
            sample = next(r.error for r in records if r.system == name and r.error)
            found.append(f"{name}: {scores['errors']} replies failed, for example: {sample}")
        if scores["wrongly_declined"]["share"] == 1.0:
            found.append(f"{name}: declined every question, so the run is probably broken")
    return found


def as_table(report: RunReport) -> str:
    """The results as a small Markdown table, for the terminal and the GitHub run page."""

    def pct(cell: dict[str, Any]) -> str:
        return (
            "-" if cell["share"] is None else f"{cell['share']:.0%} ({cell['count']}/{cell['of']})"
        )

    lines = [f"**{report.split}**, {report.questions['count']} questions, {report.models}", ""]
    if all("correct" not in s for s in report.systems.values()):
        lines += ["| System | Right source in the top 5 | Leaks |", "|---|---:|---:|"]
        for name, s in report.systems.items():
            lines.append(f"| {name} | {s['found_at_5']['mean'] or 0:.0%} | {s['leaks']} |")
        return "\n".join(lines)
    lines += [
        "| System | Correct | Wrongly declined | Declined when it should | Leaks | $ per 1,000 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, s in report.systems.items():
        lines.append(
            f"| {name} | {pct(s['correct'])} | {pct(s['wrongly_declined'])} | "
            f"{pct(s['declined_when_it_should'])} | {s['leaks']} | {s['cost_usd_per_1000']:.2f} |"
        )
    return "\n".join(lines)


async def evaluate(args: argparse.Namespace) -> tuple[RunReport, list[Record]]:
    """Run the chosen systems over one split and grade everything."""
    settings = Settings()
    prices = PricingCatalog.load()
    path = args.questions / f"{args.split}.jsonl"
    items = [i for i in load_items(path) if not args.only or i.category in args.only]
    items = items[: args.limit]
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    secrets = load_secrets()
    budget = Budget(args.max_usd)
    # Checking a short answer against its sources is easy work, so the judge gets little effort.
    careful_enough = settings.model_copy(update={"llm_effort": "low"})
    judge = (
        None if args.search_only else build_llm_client(careful_enough, model_override=args.judge)
    )

    run = {
        "model": str(settings.llm_model),
        "config_hash": compute_config_hash(settings),
        "questions": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    args.paid = paid = Paid(args.resume, run) if args.resume else None
    if paid:  # it was spent before, so it counts and stops nothing
        budget.spent_usd = sum(reply.cost_usd for reply in paid.known.values())
    records: list[Record] = []
    today = dt.date.fromisoformat(snapshot["windows"]["full_window"]["to"])
    async with open_systems(args.systems, settings, today, search_only=args.search_only) as systems:
        for system in systems:
            print(f"{system.name}: {len(items)} questions", file=sys.stderr, flush=True)
            replies = await ask_all(
                system,
                items,
                parallel=args.parallel,
                budget=budget,
                retry=not args.search_only,
                paid=paid,
            )
            gate = asyncio.Semaphore(8)

            async def graded(
                item: GoldenItem, name: str = system.name, replies: dict[str, Reply] = replies
            ) -> Record:
                async with gate:  # noqa: B023 - awaited before the loop moves on
                    return await grade(
                        name,
                        item,
                        replies[item.qid],
                        judge=judge,
                        check_judge=args.split == "dev" and name == "agent" and not args.cheap,
                        check_sources=not args.cheap,
                        secrets=secrets,
                        prices=prices,
                        budget=budget,
                    )

            records += await asyncio.gather(*(graded(item) for item in items))

    by_system: dict[str, list[Record]] = defaultdict(list)
    for record in records:
        by_system[record.system].append(record)
    kind = "search__" if args.search_only else ""
    if args.questions != QUESTIONS:
        kind = f"{args.questions.name}__{kind}"
    stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H-%M-%SZ")
    run_id = f"{kind}{args.split}__{stamp}"
    plain = by_system.get("plain", [])
    report = RunReport(
        run_id=run_id,
        git_sha=get_git_sha(),
        split=args.split,
        questions={
            "count": len(items),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "partial": args.limit is not None or bool(args.only),
            "sources_checked": not (args.search_only or args.cheap),
        },
        data={"snapshot": snapshot["snapshot_id"], **snapshot["table_counts"]},
        models={"answers": "none"}
        if args.search_only
        else {
            "answers": str(settings.llm_model),
            "judge": str(args.judge),
            "judge_prompts": JUDGE_PROMPT_VERSION,
        },
        config_hash=compute_config_hash(settings),
        switched_off=[
            name
            for name, on in (
                ("exact record lookup", settings.exact_lookup_enabled),
                ("strict links", settings.strict_links_enabled),
            )
            if not on
        ],
        systems={n: summarize(r, search_only=args.search_only) for n, r in by_system.items()},
        versus_plain={}
        if args.search_only or not plain
        else {n: versus(plain, r) for n, r in by_system.items() if n != "plain"},
        judge_agreement=agreement(records),
        total_cost_usd=round(budget.spent_usd, 4),
        records_file=f"evals/results/records/{run_id}.jsonl",
    )
    return report, records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--split", choices=("dev", "test"), required=True)
    parser.add_argument("--systems", type=lambda s: s.split(","), default=None)
    parser.add_argument("--search-only", action="store_true", help="no model, no key, no cost")
    parser.add_argument("--limit", type=int, default=None, help="only the first N questions")
    parser.add_argument(
        "--only", type=lambda s: s.split(","), default=None, help="only these kinds of question"
    )
    parser.add_argument(
        "--cheap",
        action="store_true",
        help="ask the judge only where code can't tell: is anything worse than before?",
    )
    parser.add_argument(
        "--resume", type=Path, default=None, help="go on with the answers saved by a broken run"
    )
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--max-usd", type=float, default=6.0, help="stop above this")
    parser.add_argument("--questions", type=Path, default=QUESTIONS)
    parser.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--min-found", type=float, default=0.0, help="fail if the agent finds less")
    parser.add_argument("--summary", type=Path, default=None, help="also append the table here")
    args = parser.parse_args(argv)

    allowed = SEARCH_SYSTEMS if args.search_only else ALL_SYSTEMS
    args.systems = args.systems or list(allowed)
    if unknown := set(args.systems) - set(allowed):
        parser.error(f"unknown here: {', '.join(sorted(unknown))}; choose from {allowed}")
    settings = Settings()
    args.judge = settings.judge_model
    if not args.search_only:
        if not settings.llm_model or not settings.judge_model:
            parser.error("set LLM_MODEL (answers) and JUDGE_MODEL (grades)")
        if settings.llm_model == settings.judge_model:
            parser.error("the judge must not be the model that wrote the answers")
        if args.split == "test":
            refuse_second_test(args.results, settings.llm_model, args.resume)

        if args.resume is None:
            stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H-%M-%SZ")
            name = f"{args.questions.name}__{args.split}__{stamp}.jsonl"
            args.resume = args.results / "unfinished" / name

    logging.getLogger("httpx").setLevel(logging.WARNING)
    report, records = asyncio.run(evaluate(args))
    records_path = args.results / "records" / f"{report.run_id}.jsonl"
    records_path.parent.mkdir(parents=True, exist_ok=True)
    records_path.write_text("".join(r.model_dump_json() + "\n" for r in records), encoding="utf-8")
    report_path = args.results / f"{report.run_id}.json"
    report_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")

    if args.paid:
        args.paid.done(records)

    table = as_table(report)
    print(f"\n{table}\n\n{report_path}")
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as out:
            out.write(table + "\n")
    found = problems(report, records)
    agent = report.systems.get("agent")
    if agent and (agent["found_at_5"]["mean"] or 0) < args.min_found:
        found.append(f"the agent found {agent['found_at_5']['mean']}, wanted {args.min_found}")
    for problem in found:
        print(f"PROBLEM: {problem}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
