"""One question from the door to the reply: the limits, the conversation, then the agent."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Annotated, Any

import psycopg
import psycopg_pool
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from starlette.datastructures import State
from starlette.types import Receive, Scope, Send

from gdelt_intel.agent.checkpoint import (
    create_thread,
    filter_history_summary_for_role,
    filter_turns_for_role,
    verify_and_touch_thread,
)
from gdelt_intel.agent.state import AgentDeps, AgentState
from gdelt_intel.agent.steps.common import elapsed_ms
from gdelt_intel.api.agui_stream import stream_agent_run
from gdelt_intel.api.dependencies import extract_raw_bearer, get_auth_context
from gdelt_intel.api.models import Answer, QueryRequest, QueryResponse, Totals
from gdelt_intel.api.rate_limit import extract_client_ip
from gdelt_intel.api.usage_trace import append_redacted_usage_trace
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.exchange import exchange_api_to_mcp_token
from gdelt_intel.config import Settings
from gdelt_intel.llm.factory import llm_client_for_people
from gdelt_intel.logging import get_logger
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.observability.metrics import record_rbac_denial
from gdelt_intel.observability.telemetry import get_tracer

_logger = get_logger("gdelt_intel.api")
router = APIRouter()
Sink = Callable[[dict[str, Any]], Coroutine[Any, Any, None]]


class HeldStream(StreamingResponse):
    """A stream that gives its place back however it ends.

    If the visitor is gone before the first byte, the generator never starts, and then the
    `finally` inside it never runs either. A few of those would close the service for everyone.
    """

    def __init__(self, content: AsyncIterator[str], *, release: Callable[[], None]) -> None:
        super().__init__(
            content,
            media_type="text/event-stream",
            headers={
                "X-Accel-Buffering": "no",
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )
        self._release = release

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._release()


@router.post("/query", response_model=QueryResponse)
async def query_endpoint(
    request: Request,
    body: QueryRequest,
    ctx: Annotated[RequestAuthContext, Depends(get_auth_context)],
    authorization: Annotated[str | None, Header()] = None,
) -> QueryResponse:
    """The whole answer at once."""
    run, release = await _open(request, body, ctx, authorization)
    try:
        result = await run.ask()
        answer = Answer.model_validate(result.get("answer") or {})
        flags = dict(result.get("flags") or {})
        return QueryResponse(
            run_id=run.run_id,
            thread_id=run.thread_id,
            answer=answer,
            abstained=bool(result.get("abstained", False)),
            abstain_reason=str(result.get("abstain_reason", "")),
            abstain_reason_type=str(flags.get("abstain_reason_type", "")),
            data_as_of=str(result.get("data_as_of", "")),
            stale_warning=answer.stale_warning,
            stale_reason=answer.stale_reason,
            budgets=Totals.model_validate(result.get("budgets") or {}),
            retrieved=list(result.get("retrieved") or []),
            artifact_handles=list(result.get("artifact_handles") or []),
            flags=flags,
        )
    finally:
        release()


@router.post("/stream")
async def stream_endpoint(
    request: Request,
    body: QueryRequest,
    ctx: Annotated[RequestAuthContext, Depends(get_auth_context)],
    authorization: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    """The same, as events: each step when it begins and ends, and the checked answer."""
    run, release = await _open(request, body, ctx, authorization)
    events = stream_agent_run(
        request=request,
        thread_id=run.thread_id,
        run_id=run.run_id,
        run_coro_factory=run.ask,
        release_slot=release,
        keepalive_interval_sec=float(request.app.state.keepalive_interval_sec),
    )
    return HeldStream(events, release=release)


async def _open(
    request: Request, body: QueryRequest, ctx: RequestAuthContext, authorization: str | None
) -> tuple[Run, Callable[[], None]]:
    state = request.app.state
    if state.settings.kill_switch_disable_cache_and_tools:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service in incident containment mode",
        )
    if body.own_document is not None and not state.settings.own_document_enabled:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This server takes no documents of your own. Leave out own_document.",
        )
    token = extract_raw_bearer(authorization)
    thread_id, release = await _admit(request, body, ctx)
    return Run(state, body, ctx, token, thread_id), release


async def _admit(
    request: Request, body: QueryRequest, ctx: RequestAuthContext
) -> tuple[str, Callable[[], None]]:
    """Check every limit, then open the conversation. Returns its ID and the way out.

    A visitor's own limits come first, so that whoever is over them can't use up what is there
    for everybody. Nothing is written to the database before the last check.
    """
    state = request.app.state
    visitor = extract_client_ip(request, state.settings.api_trusted_proxies)
    await state.spend_kill_switch.check_allowed()
    await state.ip_bucket.consume(visitor)
    await state.visitor_cap.consume(visitor)
    await state.identity_bucket.consume(f"{ctx.tenant_id}:{ctx.user_id}")
    await state.tenant_bucket.consume(ctx.tenant_id)
    await state.daily_cap.consume()

    def one_more() -> None:
        state.active_runs = int(state.active_runs) + 1

    def one_less() -> None:
        state.active_runs = max(0, int(state.active_runs) - 1)

    try:
        release: Callable[[], None] = await state.concurrency_gate.acquire(
            active_override=int(state.active_runs), on_acquire=one_more, on_release=one_less
        )
    except HTTPException:  # no room, which isn't the visitor's doing
        await state.visitor_cap.give_back(visitor)
        await state.daily_cap.give_back()
        raise
    try:
        thread_id = await _conversation(state, body, ctx)
        await state.spend_kill_switch.reserve()
    except BaseException:
        release()
        raise
    return thread_id, release


async def _conversation(state: State, body: QueryRequest, ctx: RequestAuthContext) -> str:
    """The ID of the person's own conversation, or of a new one. Somebody else's doesn't exist."""
    if not state.settings.save_conversations:
        if body.thread_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Thread not found")
        return str(uuid.uuid4())
    if body.earlier_questions:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This server keeps conversations. Send thread_id instead.",
        )
    pools = state.db_pools
    if not body.thread_id:
        async with pools.writer.connection() as conn:
            return await create_thread(conn, ctx)
    async with pools.reader.connection() as rconn, pools.writer.connection() as wconn:
        owned = await verify_and_touch_thread(rconn, wconn, thread_id=body.thread_id, auth_ctx=ctx)
    if not owned:
        record_rbac_denial("thread")
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Thread not found")
    return body.thread_id


#: Seconds that a question gets to end by itself, with a reason, when its time is over.
GRACE_SEC = 5.0


class Run:
    """One question on its way through the agent."""

    def __init__(
        self,
        state: State,
        body: QueryRequest,
        ctx: RequestAuthContext,
        token: str,
        thread_id: str,
    ) -> None:
        self.state, self.body, self.ctx, self.token = state, body, ctx, token
        self.thread_id = thread_id
        self.run_id = f"run_{uuid.uuid4().hex[:12]}"

    async def ask(self, event_sink: Sink | None = None) -> AgentState:
        state, cfg = self.state, self.state.settings
        if state.llm_client is None:
            state.llm_client = llm_client_for_people(cfg)
        ours = state.mcp_client_factory is None
        tools = self._tools(cfg) if ours else state.mcp_client_factory(self.token, self.ctx)
        deps = AgentDeps(
            auth_ctx=self.ctx,
            mcp_client=tools,
            pools=state.db_pools,
            llm_client=state.llm_client,
            reranker=state.reranker,
            semantic_cache=state.semantic_cache,
            reference_date=state.reference_date,
            clock=state.clock,
            settings=cfg,
            event_sink=event_sink,
            own_document=self.body.own_document,
        )
        try:
            # each step has a limit of its own; this one is for a part that hangs between them
            async with asyncio.timeout(cfg.harness_run_timeout_sec + GRACE_SEC):
                begin = await self._begin()
                result = await self._through_the_agent(begin, deps)
            if self.body.own_document is None:  # that file has the beginning of each answer in it
                await append_redacted_usage_trace(
                    cfg,
                    run_id=self.run_id,
                    session_tag=self.body.session_tag,
                    ctx=self.ctx,
                    question=self.body.question,
                    result=result,
                )
            spent_usd = float((result.get("budgets") or {}).get("cost_usd", 0.0) or 0.0)
            await state.spend_kill_switch.settle(spent_usd)
            return result
        except (psycopg.Error, psycopg_pool.PoolTimeout, OSError) as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database temporarily unavailable.",
            ) from exc
        finally:
            self._say_what_was_slow(deps)
            if ours:
                await tools.aclose()

    def _say_what_was_slow(self, deps: AgentDeps) -> None:
        """An alarm that answers are slow is no help without the step that was. No question, no
        answer and no name in it: only times."""
        took = elapsed_ms(deps)
        if took < deps.settings.slow_answer_sec * 1000:
            return
        _logger.warning(
            "slow_answer",
            run_id=self.run_id,
            took_ms=round(took),
            steps_ms=dict(deps.step_ms),
            claude_ms=list(deps.claude_ms),
            unfinished=sorted(deps.step_began),
        )

    def _tools(self, cfg: Settings) -> MCPClient:
        """The person's token is exchanged for one that only the tool server accepts (S4)."""
        token, _, _ = exchange_api_to_mcp_token(
            api_token=self.token, settings=cfg, api_verifier=self.state.token_verifier
        )
        return MCPClient(
            bearer_token=token,
            base_url=str(cfg.mcp_server_url).removesuffix("/mcp").rstrip("/"),
            timeout_sec=cfg.mcp_tool_timeout_sec,
            use_google_id_token=cfg.mcp_use_google_id_token,
        )

    async def _begin(self) -> AgentState:
        """The question and what was said before, as far as this role may still see it."""
        turns: list[dict[str, Any]] = []
        summary: dict[str, Any] = {}
        saver = self.state.active_checkpointer or self.state.checkpointer
        if saver is not None:
            kept = await saver.aget_tuple({"configurable": {"thread_id": self.thread_id}})
            if kept is not None:
                values = kept.checkpoint.get("channel_values") or {}
                role = self.ctx.role
                turns = filter_turns_for_role(list(values.get("recent_turns") or []), role)
                summary = filter_history_summary_for_role(
                    dict(values.get("history_summary") or {}), role
                )
        earlier = self.body.earlier_questions or [
            str(turn.get("content", "")) for turn in turns if turn.get("role") == "user"
        ]
        replies = self.body.earlier_replies or [
            str(turn.get("content", "")) for turn in turns if turn.get("role") == "assistant"
        ]
        turns.append(
            {
                "role": "user",
                "content": self.body.question,
                "role_at_time": self.ctx.role,
                "max_evidence_role": "public",
                "cited_chunk_ids": [],
            }
        )
        return {
            "thread_id": self.thread_id,
            "run_id": self.run_id,
            "question": self.body.question,
            "earlier_questions": earlier[-3:],
            "earlier_replies": replies[-3:] if self.state.settings.free_lane_enabled else [],
            "history_summary": summary,
            "recent_turns": turns,
        }

    async def _through_the_agent(self, begin: AgentState, deps: AgentDeps) -> AgentState:
        tracer = get_tracer("gdelt_intel.api")
        with tracer.start_as_current_span("invoke_agent gdelt_intel_agent") as span:
            span.set_attribute("gen_ai.operation.name", "invoke_agent")
            span.set_attribute("gen_ai.agent.name", "gdelt_intel_agent")
            span.set_attribute("gdelt.tenant_id", self.ctx.tenant_id)
            span.set_attribute("gdelt.role", self.ctx.role)
            result = await self.state.compiled_graph.ainvoke(
                begin, config={"configurable": {"thread_id": self.thread_id, "deps": deps}}
            )
            cached = bool((result.get("flags") or {}).get("cache_hit", False))
            span.set_attribute("gdelt.cache_hit", cached)
            span.set_attribute("gdelt.abstained", bool(result.get("abstained", False)))
        finished: AgentState = dict(result)  # type: ignore[assignment]
        return finished
