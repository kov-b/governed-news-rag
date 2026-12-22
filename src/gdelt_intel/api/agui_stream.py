"""AG-UI SSE protocol models and verify-then-stream generator."""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
import uuid
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any, Literal

from fastapi import Request
from pydantic import BaseModel, Field

from gdelt_intel.agent.state import AgentState
from gdelt_intel.logging import get_logger

_logger = get_logger("gdelt_intel.api.agui_stream")


class RunStartedEvent(BaseModel):
    type: Literal["RUN_STARTED"] = "RUN_STARTED"
    threadId: str
    runId: str


class StepStartedEvent(BaseModel):
    type: Literal["STEP_STARTED"] = "STEP_STARTED"
    stepName: str


class StepFinishedEvent(BaseModel):
    type: Literal["STEP_FINISHED"] = "STEP_FINISHED"
    stepName: str


class ToolCallStartEvent(BaseModel):
    type: Literal["TOOL_CALL_START"] = "TOOL_CALL_START"
    toolCallId: str
    toolCallName: str


class ToolCallArgsEvent(BaseModel):
    type: Literal["TOOL_CALL_ARGS"] = "TOOL_CALL_ARGS"
    toolCallId: str
    delta: str


class ToolCallEndEvent(BaseModel):
    type: Literal["TOOL_CALL_END"] = "TOOL_CALL_END"
    toolCallId: str


class ToolCallResultEvent(BaseModel):
    type: Literal["TOOL_CALL_RESULT"] = "TOOL_CALL_RESULT"
    toolCallId: str
    content: str


class TextMessageStartEvent(BaseModel):
    type: Literal["TEXT_MESSAGE_START"] = "TEXT_MESSAGE_START"
    messageId: str
    role: Literal["assistant"] = "assistant"


class TextMessageContentEvent(BaseModel):
    type: Literal["TEXT_MESSAGE_CONTENT"] = "TEXT_MESSAGE_CONTENT"
    messageId: str
    delta: str


class TextMessageEndEvent(BaseModel):
    type: Literal["TEXT_MESSAGE_END"] = "TEXT_MESSAGE_END"
    messageId: str


class CustomEvent(BaseModel):
    type: Literal["CUSTOM"] = "CUSTOM"
    name: str
    value: Any = Field(default=None)


class RunFinishedEvent(BaseModel):
    type: Literal["RUN_FINISHED"] = "RUN_FINISHED"
    threadId: str
    runId: str


class RunErrorEvent(BaseModel):
    type: Literal["RUN_ERROR"] = "RUN_ERROR"
    message: str
    code: str = "AGENT_ERROR"


def format_sse(event: BaseModel | dict[str, Any]) -> str:
    """Serialize an AG-UI event model into an SSE `data: ...` frame."""
    payload = event.model_dump(mode="json") if isinstance(event, BaseModel) else event
    return f"data: {json.dumps(payload, separators=(',', ':'), ensure_ascii=False)}\n\n"


def _validate_agui_event(raw: dict[str, Any]) -> BaseModel:
    etype = raw.get("type")
    model_map: dict[str, type[BaseModel]] = {
        "STEP_STARTED": StepStartedEvent,
        "STEP_FINISHED": StepFinishedEvent,
        "TOOL_CALL_START": ToolCallStartEvent,
        "TOOL_CALL_ARGS": ToolCallArgsEvent,
        "TOOL_CALL_END": ToolCallEndEvent,
        "TOOL_CALL_RESULT": ToolCallResultEvent,
        "CUSTOM": CustomEvent,
    }
    cls = model_map.get(str(etype))
    if cls is None:
        return CustomEvent(name="agent_event", value=raw)
    return cls.model_validate(raw)


def _chunk_text(text: str, *, chunk_size: int = 48) -> list[str]:
    if not text:
        return [""]
    return [text[i : i + chunk_size] for i in range(0, len(text), chunk_size)]


async def stream_agent_run(
    *,
    request: Request,
    thread_id: str,
    run_id: str,
    run_coro_factory: Callable[
        [Callable[[dict[str, Any]], Coroutine[Any, Any, None]]], Coroutine[Any, Any, AgentState]
    ],
    release_slot: Callable[[], None],
    keepalive_interval_sec: float = 15.0,
) -> AsyncIterator[str]:
    """Stream AG-UI SSE events enforcing strict verify-then-stream text gating."""
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def _sink(event: dict[str, Any]) -> None:
        await queue.put(event)

    async def _runner() -> AgentState:
        try:
            return await run_coro_factory(_sink)
        finally:
            await queue.put(None)

    t_stream_start = time.perf_counter()
    pre_generation_ms: float | None = None
    verify_then_stream_ttft_ms: float | None = None

    yield format_sse(RunStartedEvent(threadId=thread_id, runId=run_id))

    graph_task = asyncio.create_task(_runner())
    try:
        while True:
            if await request.is_disconnected():
                graph_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await graph_task
                return

            try:
                raw_event = await asyncio.wait_for(queue.get(), timeout=keepalive_interval_sec)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue

            if raw_event is None:
                break
            if (
                raw_event.get("type") == "STEP_STARTED"
                and raw_event.get("stepName") == "generate_cited_answer"
                and pre_generation_ms is None
            ):
                pre_generation_ms = round((time.perf_counter() - t_stream_start) * 1000.0, 2)
            yield format_sse(_validate_agui_event(raw_event))

        if await request.is_disconnected():
            graph_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await graph_task
            return

        result = await graph_task
        answer = result.get("answer") or {}
        rendered_text = str(answer.get("rendered_text", ""))
        citations = list(answer.get("citations") or [])
        message_id = f"msg_{uuid.uuid4().hex[:12]}"

        # Verify-then-stream: TEXT_MESSAGE_* emitted ONLY after verify_citations + sanitize_output.
        verify_then_stream_ttft_ms = round((time.perf_counter() - t_stream_start) * 1000.0, 2)
        overhead_ms = (
            round(max(0.0, verify_then_stream_ttft_ms - pre_generation_ms), 2)
            if pre_generation_ms is not None
            else 0.0
        )
        yield format_sse(TextMessageStartEvent(messageId=message_id))
        for delta in _chunk_text(rendered_text):
            yield format_sse(TextMessageContentEvent(messageId=message_id, delta=delta))
        yield format_sse(TextMessageEndEvent(messageId=message_id))

        yield format_sse(CustomEvent(name="citations", value=citations))
        yield format_sse(
            CustomEvent(
                name="run_summary",
                value={
                    "abstained": bool(result.get("abstained", False)),
                    "abstain_reason": str(result.get("abstain_reason", "")),
                    "data_as_of": str(result.get("data_as_of", "")),
                    "stale_warning": bool(answer.get("stale_warning", False)),
                    "stale_reason": answer.get("stale_reason"),
                    "newest_event_at": answer.get("newest_event_at"),
                    "timeline_entries_count": len(answer.get("timeline_entries") or []),
                    "budgets": dict(result.get("budgets") or {}),
                    "flags": dict(result.get("flags") or {}),
                    "timing": {
                        "verify_then_stream_ttft_ms": verify_then_stream_ttft_ms,
                        "pre_generation_ms": pre_generation_ms,
                        "verify_gate_overhead_ms": overhead_ms,
                    },
                },
            )
        )
        yield format_sse(RunFinishedEvent(threadId=thread_id, runId=run_id))
    except asyncio.CancelledError:
        graph_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await graph_task
        raise
    except Exception as exc:
        if not graph_task.done():
            graph_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await graph_task
        _logger.exception(
            "agui_stream_run_failed",
            run_id=run_id,
            thread_id=thread_id,
            error=str(exc),
        )
        yield format_sse(
            RunErrorEvent(
                message=f"Internal server error (run_id={run_id})",
                code="GRAPH_RUN_FAILED",
            )
        )
    finally:
        if not graph_task.done():
            graph_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await graph_task
        release_slot()
