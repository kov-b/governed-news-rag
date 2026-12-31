"""Resilient LLM wrapper adding 429/timeout exponential backoff and circuit breaker."""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from google.genai import errors as genai_errors
from pydantic import BaseModel, ValidationError

from gdelt_intel.llm.base import LLMClient, LLMUsage, Turn
from gdelt_intel.llm.claude import LLMRefusalError
from gdelt_intel.logging import get_logger

_logger = get_logger("gdelt_intel.llm")

_RETRYABLE_CODES = frozenset({429, 500, 502, 503, 504})


class ProviderUnavailableError(RuntimeError):
    """Raised when the upstream LLM fails after retries or its circuit breaker is open."""


def _is_retryable_exception(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, httpx.TransportError, OSError)):
        return True
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        msg = str(exc)
        if code == 429 and ("PerDay" in msg or "per day" in msg.lower()):
            return False
        return code in _RETRYABLE_CODES
    status = getattr(exc, "status_code", getattr(exc, "code", None))
    return isinstance(status, int) and status in _RETRYABLE_CODES


class ResilientLLMClient:
    """Decorate any `LLMClient` with backoff retries and a cooldown circuit breaker."""

    def __init__(
        self,
        inner: LLMClient | Any,
        *,
        max_retries: int = 2,
        base_delay_sec: float = 0.25,
        max_delay_sec: float = 8.0,
        failure_threshold: int = 3,
        reset_timeout_sec: float = 10.0,
    ) -> None:
        self._inner = inner
        self._max_retries = max(0, max_retries)
        self._base_delay_sec = max(0.0, base_delay_sec)
        self._max_delay_sec = max(self._base_delay_sec, max_delay_sec)
        self._failure_threshold = max(1, failure_threshold)
        self._reset_timeout_sec = max(0.05, reset_timeout_sec)
        self._consecutive_failures = 0
        self._opened_until = 0.0

    @property
    def model_name(self) -> str:
        return str(getattr(self._inner, "model_name", "unknown"))

    @property
    def circuit_open(self) -> bool:
        return time.monotonic() < self._opened_until

    def _ensure_circuit_closed(self) -> None:
        if time.monotonic() < self._opened_until:
            raise ProviderUnavailableError("LLM circuit breaker open; provider unavailable.")

    def _record_success(self) -> None:
        self._consecutive_failures = 0
        self._opened_until = 0.0

    def _record_failure(self) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= self._failure_threshold:
            self._opened_until = time.monotonic() + self._reset_timeout_sec

    async def _run_with_resilience[R](self, fn: Callable[[], Awaitable[R]]) -> R:
        self._ensure_circuit_closed()
        attempt = 0
        while True:
            try:
                out = await fn()
                self._record_success()
                return out
            except Exception as exc:
                if _is_retryable_exception(exc) and attempt < self._max_retries:
                    delay = min(
                        self._max_delay_sec,
                        (self._base_delay_sec * (2**attempt)) + random.uniform(0.0, 0.05),  # noqa: S311
                    )
                    attempt += 1
                    await asyncio.sleep(delay)
                    continue
                # Claude was there and said no to this one question. That is no outage. Counted as
                # one, three such calls closed the door for every other visitor.
                # Nor is an answer that was cut off or has the wrong form: Claude was there, too.
                if not isinstance(exc, LLMRefusalError | ValidationError):
                    self._record_failure()
                # 401 is a wrong key, 402 no credit, 0 no answer at all. The alerts read this line.
                _logger.warning(
                    "llm_failed",
                    status=getattr(exc, "status_code", 0),
                    error_type=type(exc).__name__,
                )
                # Pydantic quotes what it couldn't read, and that is part of an answer. Whoever
                # catches this writes it into the log, where no answer may be.
                what = type(exc).__name__ if isinstance(exc, ValidationError) else exc
                raise ProviderUnavailableError(f"LLM provider unavailable: {what}") from exc

    @property
    def can_use_tools(self) -> bool:
        return bool(getattr(self._inner, "can_use_tools", False))

    async def converse[S: BaseModel](
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        schema: type[S],
        system_instruction: str,
        max_output_tokens: int,
        may_use_tools: bool = True,
        effort: str | None = None,
    ) -> tuple[Turn[S], LLMUsage]:
        inner: Any = self._inner
        out: tuple[Turn[S], LLMUsage] = await self._run_with_resilience(
            lambda: inner.converse(
                messages=messages,
                tools=tools,
                schema=schema,
                system_instruction=system_instruction,
                max_output_tokens=max_output_tokens,
                may_use_tools=may_use_tools,
                effort=effort,
            )
        )
        return out

    async def generate_text(
        self,
        *,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[str, LLMUsage]:
        return await self._run_with_resilience(
            lambda: self._inner.generate_text(
                prompt=prompt,
                system_instruction=system_instruction,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            )
        )

    async def generate_structured[T: BaseModel](
        self,
        *,
        prompt: str,
        schema: type[T],
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[T, LLMUsage]:
        return await self._run_with_resilience(
            lambda: self._inner.generate_structured(
                prompt=prompt,
                schema=schema,
                system_instruction=system_instruction,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            )
        )
