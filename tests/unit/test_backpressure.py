"""Unit tests for ConcurrencyGate, TenantTokenBucket, ResilientLLMClient, and MCP/LLM faults."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx
import pytest
import redis.asyncio as aioredis
from fastapi import HTTPException
from pydantic import BaseModel

from gdelt_intel.agent.graph import build_agent_graph
from gdelt_intel.agent.state import AgentDeps, CitationResponse, CitedSentence
from gdelt_intel.agent.steps.answer import generate_cited_answer_node
from gdelt_intel.agent.steps.tools import call_mcp_tools_node
from gdelt_intel.api.rate_limit import ConcurrencyGate, TenantTokenBucket
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.llm.claude import LLMRefusalError
from gdelt_intel.llm.resilience import ProviderUnavailableError, ResilientLLMClient


class _FakeEvalRedis:
    def __init__(self, *, allow_count: int | None = None, fail: bool = False) -> None:
        self.counts: dict[str, int] = {}
        self.allow_count = allow_count
        self.fail = fail

    async def eval(self, _script: str, _numkeys: int, *args: str) -> list[int]:
        if self.fail:
            raise aioredis.ConnectionError("redis unreachable")
        key = args[0]
        cur = self.counts.get(key, 0) + 1
        self.counts[key] = cur
        limit = self.allow_count if self.allow_count is not None else 10
        if cur <= limit:
            return [1, 0]
        return [0, 3]


class _FlakyLLM:
    model_name = "flaky-llm"

    def __init__(self, *, fail_times: int) -> None:
        self.fail_times = fail_times
        self.calls = 0

    async def generate_text(
        self,
        *,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[str, LLMUsage]:
        del prompt, system_instruction, temperature, max_output_tokens
        self.calls += 1
        if self.calls <= self.fail_times:
            raise TimeoutError("429 upstream timeout")
        return "recovered", LLMUsage(model=self.model_name, input_tokens=5, output_tokens=3)

    async def generate_structured[T: BaseModel](
        self,
        *,
        prompt: str,
        schema: type[T],
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[T, LLMUsage]:
        del prompt, system_instruction, temperature, max_output_tokens
        self.calls += 1
        if self.calls <= self.fail_times:
            raise TimeoutError("429 upstream timeout")
        assert schema is CitationResponse
        resp = CitationResponse(
            sentences=[CitedSentence(text="Ok [c1].", source_ids=["c1"])],
            abstained=False,
        )
        return resp, LLMUsage(model=self.model_name, input_tokens=10, output_tokens=5)  # type: ignore[return-value]


class _DownMCPClient:
    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        verify_lock: bool = True,
        resolve_offload: bool = False,
    ) -> dict[str, Any]:
        del name, arguments, verify_lock, resolve_offload
        raise httpx.ConnectError("connection refused")

    async def read_resource(self, uri: str) -> dict[str, Any]:
        del uri
        raise httpx.ConnectError("connection refused")


@pytest.mark.unit
async def test_concurrency_gate_queue_overflow_and_timeout_429() -> None:
    """Verify bounded queue rejects excess concurrency and slow waits with 429 Retry-After."""
    gate = ConcurrencyGate(max_concurrent=1, max_queue_depth=1, queue_timeout_sec=0.05)
    rel_1 = await gate.acquire()

    async def _wait_and_fail() -> HTTPException | None:
        try:
            rel_2 = await gate.acquire()
            rel_2()
            return None
        except HTTPException as exc:
            return exc

    waiter_task = asyncio.create_task(_wait_and_fail())
    await asyncio.sleep(0.01)

    # Third request sees queue full (max_queue_depth=1) and fails immediately with 429 Retry-After.
    with pytest.raises(HTTPException) as exc_info:
        await gate.acquire()
    assert exc_info.value.status_code == 429
    assert exc_info.value.headers is not None
    assert exc_info.value.headers["Retry-After"] == "5"

    # Second waiter times out after 0.05 s with 429 Retry-After.
    waiter_exc = await waiter_task
    assert waiter_exc is not None
    assert waiter_exc.status_code == 429
    rel_1()

    # Slot freed cleanly afterward.
    rel_clean = await gate.acquire()
    rel_clean()


@pytest.mark.unit
async def test_tenant_token_bucket_isolation_and_redis_fallback() -> None:
    """Verify per-tenant Redis bucket isolation and stricter limit//4 memory fallback."""
    redis_ok: Any = _FakeEvalRedis(allow_count=2)
    bucket = TenantTokenBucket(redis_client=redis_ok, limit_per_min=8)

    assert await bucket.consume("acme_corp") is False
    assert await bucket.consume("acme_corp") is False
    with pytest.raises(HTTPException) as exc:
        await bucket.consume("acme_corp")
    assert exc.value.status_code == 429
    assert exc.value.headers is not None and "Retry-After" in exc.value.headers

    # Separate tenant still has full quota.
    assert await bucket.consume("beta_bank") is False

    # Dead Redis engages stricter in-memory fallback (8 // 4 = 2 tokens).
    redis_dead: Any = _FakeEvalRedis(fail=True)
    fb_bucket = TenantTokenBucket(redis_client=redis_dead, limit_per_min=8)
    assert await fb_bucket.consume("acme_corp") is True
    assert await fb_bucket.consume("acme_corp") is True
    with pytest.raises(HTTPException) as fb_exc:
        await fb_bucket.consume("acme_corp")
    assert fb_exc.value.status_code == 429


@pytest.mark.unit
async def test_resilient_llm_retry_circuit_breaker_and_node_abstentions() -> None:
    """Verify LLM retries, circuit breaker open/cooldown recovery, and graceful MCP abstain."""
    # Transient failure recovered within 1 retry
    flaky_ok = ResilientLLMClient(
        _FlakyLLM(fail_times=1),
        max_retries=2,
        base_delay_sec=0.01,
        failure_threshold=2,
        reset_timeout_sec=0.05,
    )
    txt, _ = await flaky_ok.generate_text(prompt="hi")
    assert txt == "recovered"

    # Persistent failure trips circuit breaker after 2 exhausted calls
    always_failing = ResilientLLMClient(
        _FlakyLLM(fail_times=20),
        max_retries=1,
        base_delay_sec=0.005,
        failure_threshold=2,
        reset_timeout_sec=0.08,
    )
    with pytest.raises(ProviderUnavailableError):
        await always_failing.generate_text(prompt="fail-1")
    with pytest.raises(ProviderUnavailableError):
        await always_failing.generate_text(prompt="fail-2")
    assert always_failing.circuit_open is True

    # Open breaker fails fast and causes generate_cited_answer_node to abstain gracefully.
    ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u1")
    deps = AgentDeps(
        auth_ctx=ctx,
        mcp_client=_DownMCPClient(),
        llm_client=always_failing,
        settings=Settings(_env_file=None),
        text_cache={"c1": "Sample retrieved evidence snippet."},
    )
    ans_res = await generate_cited_answer_node(
        {
            "question": "What happened?",
            "retrieved": [{"chunk_id": "c1", "source_type": "gdelt_event"}],
            "budgets": {"tokens_used": 0, "max_tokens": 5000},
        },
        config={"configurable": {"deps": deps}},
    )
    assert ans_res["abstained"] is True
    assert ans_res["abstain_reason"] == "provider_unavailable"

    # Down MCP server causes call_mcp_tools_node to abstain gracefully instead of 500.
    mcp_res = await call_mcp_tools_node(
        {
            "question": "Germany ports",
            "plan": [{"name": "hybrid_search", "arguments": {"query": "Germany ports"}}],
            "rounds": 0,
            "executed_calls": [],
            "budgets": {"tokens_used": 0, "max_tokens": 5000},
        },
        config={"configurable": {"deps": deps}},
    )
    assert mcp_res["abstained"] is True
    assert mcp_res["abstain_reason"] == "tool_server_unavailable"

    # Cooldown elapses -> underlying provider recovers -> circuit closes cleanly.
    flaky_recover = _FlakyLLM(fail_times=2)
    recovering = ResilientLLMClient(
        flaky_recover,
        max_retries=0,
        failure_threshold=2,
        reset_timeout_sec=0.06,
    )
    for _ in range(2):
        with pytest.raises(ProviderUnavailableError):
            await recovering.generate_text(prompt="trip")
    assert recovering.circuit_open is True
    await asyncio.sleep(0.08)
    ok_txt, _ = await recovering.generate_text(prompt="after-cooldown")
    assert ok_txt == "recovered"
    assert recovering.circuit_open is False


@pytest.mark.unit
async def test_full_graph_terminates_cleanly_on_mcp_down() -> None:
    """Full build_agent_graph() run must abstain cleanly on MCP outage without recursion loop."""
    ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-graph")
    deps = AgentDeps(
        auth_ctx=ctx,
        mcp_client=_DownMCPClient(),
        llm_client=None,
        settings=Settings(_env_file=None, semantic_cache_enabled=False),
    )
    graph = build_agent_graph()
    result = await graph.ainvoke(
        {"question": "Germany port maritime status", "recent_turns": [], "history_summary": {}},
        config={"configurable": {"deps": deps, "thread_id": "mcp-down-regression"}},
    )
    assert result["abstained"] is True
    assert result["abstain_reason"] == "tool_server_unavailable"


class _SlowLLM:
    model_name = "slow"

    async def generate_structured(self, **_: Any) -> Any:
        await asyncio.sleep(60)


@pytest.mark.unit
async def test_the_time_for_a_question_ends_while_claude_is_being_asked() -> None:
    """It used to end only between two steps, and one request with its retries took minutes."""
    deps = AgentDeps(
        auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u1"),
        mcp_client=_DownMCPClient(),
        llm_client=_SlowLLM(),
        settings=Settings(_env_file=None, harness_run_timeout_sec=1),
        text_cache={"c1": "Sample retrieved evidence snippet."},
    )
    began = time.perf_counter()
    said = await generate_cited_answer_node(
        {
            "question": "What happened?",
            "retrieved": [{"chunk_id": "c1", "source_type": "gdelt_event"}],
            "budgets": {"tokens_used": 0, "max_tokens": 5000},
        },
        config={"configurable": {"deps": deps}},
    )
    assert time.perf_counter() - began < 3
    # the page then says that the fault is ours
    assert said["abstained"] and said["abstain_reason"] == "provider_unavailable"


async def test_a_question_that_claude_refuses_closes_the_door_for_nobody_else() -> None:
    class Claude:
        model_name = "claude"
        refuses = True

        async def generate_text(self, **_: object) -> tuple[str, LLMUsage]:
            if self.refuses:
                raise LLMRefusalError("declined")
            return "an answer", LLMUsage(model="claude")

    inner = Claude()
    client = ResilientLLMClient(inner, failure_threshold=3)
    for _ in range(5):
        with pytest.raises(ProviderUnavailableError):
            await client.generate_text(prompt="something that Claude won't say")
    assert not client.circuit_open
    inner.refuses = False
    assert (await client.generate_text(prompt="hello"))[0] == "an answer"
