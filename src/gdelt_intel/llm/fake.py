"""Deterministic offline fake LLM implementing `LLMClient` for unit/integration tests."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel

from gdelt_intel.llm.base import LLMUsage

T = TypeVar("T", bound=BaseModel)


class FakeLLM:
    """In-memory mock `LLMClient` recording calls and returning deterministic payloads."""

    def __init__(
        self,
        *,
        model: str = "fake-llm",
        text_responses: list[str] | None = None,
        structured_responses: list[BaseModel] | None = None,
        text_handler: Callable[[str, str | None], str] | None = None,
        structured_handler: Callable[[str, type[BaseModel]], BaseModel] | None = None,
        latency_sampler: Callable[[], float] | None = None,
    ) -> None:
        self._model = model
        self._text_queue = list(text_responses or [])
        self._structured_queue = list(structured_responses or [])
        self._text_handler = text_handler
        self._structured_handler = structured_handler
        self._latency_sampler = latency_sampler
        self.calls: list[dict[str, object]] = []

    @property
    def model_name(self) -> str:
        return self._model

    async def generate_text(
        self,
        *,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[str, LLMUsage]:
        """Return queued or callback text without network I/O."""
        self.calls.append(
            {
                "kind": "text",
                "prompt": prompt,
                "system_instruction": system_instruction,
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
            }
        )
        if self._text_handler is not None:
            reply = self._text_handler(prompt, system_instruction)
        elif self._text_queue:
            reply = self._text_queue.pop(0)
        else:
            reply = "CANNOT_ANSWER: FakeLLM has no remaining queued response."

        slept_ms = 0.5
        if self._latency_sampler is not None:
            delay_sec = max(0.0, float(self._latency_sampler()))
            if delay_sec > 0.0:
                await asyncio.sleep(delay_sec)
            slept_ms = round(delay_sec * 1000.0, 2)

        usage = LLMUsage(
            model=self._model,
            input_tokens=max(1, len(prompt.split())),
            output_tokens=max(1, len(reply.split())),
            cached=False,
            latency_ms=slept_ms,
        )
        return reply, usage

    async def generate_structured(
        self,
        *,
        prompt: str,
        schema: type[T],
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[T, LLMUsage]:
        """Return validated Pydantic model from queue or callback."""
        self.calls.append(
            {
                "kind": "structured",
                "schema": schema.__name__,
                "prompt": prompt,
                "system_instruction": system_instruction,
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
            }
        )
        if self._structured_handler is not None:
            raw_obj = self._structured_handler(prompt, schema)
            parsed = schema.model_validate(raw_obj)
        elif self._structured_queue:
            parsed = schema.model_validate(self._structured_queue.pop(0))
        else:
            raise RuntimeError(f"FakeLLM queue exhausted for structured schema {schema.__name__}")

        slept_ms = 0.5
        if self._latency_sampler is not None:
            delay_sec = max(0.0, float(self._latency_sampler()))
            if delay_sec > 0.0:
                await asyncio.sleep(delay_sec)
            slept_ms = round(delay_sec * 1000.0, 2)

        usage = LLMUsage(
            model=self._model,
            input_tokens=max(1, len(prompt.split())),
            output_tokens=max(1, len(parsed.model_dump_json().split())),
            cached=False,
            latency_ms=slept_ms,
        )
        return parsed, usage
