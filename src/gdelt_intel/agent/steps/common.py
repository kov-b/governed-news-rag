"""What every step needs: asking Claude, keeping to the budget, telling the page."""

from __future__ import annotations

import asyncio
import datetime as dt
import math
import re
import time
from collections.abc import Awaitable, Callable
from functools import lru_cache
from typing import Any

from opentelemetry import trace
from pydantic import BaseModel

from gdelt_intel.agent.state import AgentDeps, AgentState
from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.llm.pricing import PricingCatalog
from gdelt_intel.llm.resilience import ProviderUnavailableError
from gdelt_intel.logging import get_logger
from gdelt_intel.observability.metrics import record_llm_usage
from gdelt_intel.observability.telemetry import get_tracer

logger = get_logger("gdelt_intel.agent")


async def ask_claude_traced[R](
    deps: AgentDeps, ask: Callable[[], Awaitable[tuple[R, LLMUsage]]]
) -> tuple[R, LLMUsage]:
    """Any request to the model: with a trace, its time and its tokens, and within the question's
    time."""
    llm = deps.llm_client
    if llm is None:
        raise RuntimeError("Missing llm_client in AgentDeps")
    model_name = str(getattr(llm, "model_name", "unknown"))
    provider = deps.settings.llm_provider
    tracer = get_tracer("gdelt_intel.agent.llm")
    t0 = time.perf_counter()
    with tracer.start_as_current_span(f"chat {model_name}", kind=trace.SpanKind.CLIENT) as span:
        span.set_attribute("gen_ai.operation.name", "chat")
        span.set_attribute("gen_ai.provider.name", provider)
        span.set_attribute("gen_ai.request.model", model_name)
        # the time for a question also ends while Claude is being asked, not only between two steps
        left = deps.settings.harness_run_timeout_sec - (time.perf_counter() - deps.start_monotonic)
        try:
            async with asyncio.timeout(max(0.0, left)):
                result, usage = await ask()
        except TimeoutError as exc:
            raise ProviderUnavailableError("Claude took longer than a question may take") from exc
        finally:
            deps.claude_ms.append(round((time.perf_counter() - t0) * 1000))
        resolved_model = usage.model or model_name
        span.set_attribute("gen_ai.response.model", resolved_model)
        span.set_attribute("gen_ai.usage.input_tokens", usage.input_tokens)
        span.set_attribute("gen_ai.usage.output_tokens", usage.output_tokens)
        span.set_attribute("gen_ai.response.finish_reasons", ["stop"])
        record_llm_usage(
            operation="chat",
            provider=provider,
            model=resolved_model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            duration_sec=time.perf_counter() - t0,
        )
        return result, usage


async def llm_structured_traced[T: BaseModel](
    deps: AgentDeps,
    *,
    prompt: str,
    schema: type[T],
    system_instruction: str,
    temperature: float,
    max_output_tokens: int,
) -> tuple[T, LLMUsage]:
    llm: Any = deps.llm_client

    async def ask() -> tuple[T, LLMUsage]:
        found: tuple[T, LLMUsage] = await llm.generate_structured(
            prompt=prompt,
            schema=schema,
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        return found

    return await ask_claude_traced(deps, ask)


DEFAULT_TOKEN_BUDGET = 12_000
RIGHT_NOW_RE = re.compile(r"\s*\b(?:as of )?today\b", re.IGNORECASE)


async def emit(deps: AgentDeps, event_type: str, **payload: Any) -> None:
    step = str(payload.get("stepName", ""))
    if event_type == "STEP_STARTED":
        deps.step_began[step] = time.perf_counter()
    elif event_type == "STEP_FINISHED" and (began := deps.step_began.pop(step, None)):
        took = round((time.perf_counter() - began) * 1000)
        deps.step_ms[step] = deps.step_ms.get(step, 0) + took  # a second search is a second time
    if deps.event_sink is not None:
        await deps.event_sink({"type": event_type, **payload})


def elapsed_ms(deps: AgentDeps) -> float:
    return round((time.perf_counter() - deps.start_monotonic) * 1000.0, 2)


def check_budget(state: AgentState, deps: AgentDeps) -> str | None:
    elapsed_sec = time.perf_counter() - deps.start_monotonic
    if elapsed_sec > float(deps.settings.harness_run_timeout_sec):
        return "run_timeout"
    budgets = state.get("budgets") or {}
    if int(budgets.get("tokens_used", 0)) > int(budgets.get("max_tokens", DEFAULT_TOKEN_BUDGET)):
        return "token_budget_exceeded"
    return None


def update_budget_tokens(budgets: dict[str, Any], usage: LLMUsage) -> dict[str, Any]:
    """Add one model call to the run's totals: tokens for its budget, dollars for the day's."""
    updated = dict(budgets)
    updated["tokens_used"] = (
        int(updated.get("tokens_used", 0)) + usage.input_tokens + usage.output_tokens
    )
    updated["input_tokens"] = int(updated.get("input_tokens", 0)) + usage.input_tokens
    updated["output_tokens"] = int(updated.get("output_tokens", 0)) + usage.output_tokens
    updated["cost_usd"] = round(
        float(updated.get("cost_usd", 0.0)) + _pricing().spend_usd(usage), 10
    )
    return updated


@lru_cache(maxsize=1)
def _pricing() -> PricingCatalog:
    return PricingCatalog.load()


def sigmoid(score: float) -> float:
    clamped = max(-50.0, min(50.0, score))
    return round(1.0 / (1.0 + math.exp(-clamped)), 6)


def effective_ref_date(deps: AgentDeps) -> dt.date:
    return deps.reference_date if deps.reference_date is not None else deps.clock.today()
