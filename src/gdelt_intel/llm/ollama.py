"""Async local Ollama client over `/api/chat` with native JSON Schema output and cache."""

from __future__ import annotations

import asyncio
import json
import random
import re
import time
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.llm.cache import EvalDiskCache

T = TypeVar("T", bound=BaseModel)

_RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _strip_json_fences(raw: str) -> str:
    cleaned = _FENCE_RE.sub("", raw.strip()).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


class OllamaLLMClient:
    """Async Ollama `/api/chat` client keeping inference on local CPU/Metal at $0 API cost."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434",
        model: str,
        temperature: float = 0.0,
        timeout_sec: int = 120,
        max_retries: int = 4,
        cache: EvalDiskCache | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._temperature = temperature
        self._timeout_sec = float(timeout_sec)
        self._max_retries = max_retries
        self._cache = cache or EvalDiskCache(enabled=False)
        self._external_client = client

    @property
    def model_name(self) -> str:
        return self._model

    async def _post_chat(self, payload: dict[str, Any]) -> tuple[str, LLMUsage]:
        attempt = 0
        while True:
            t0 = time.perf_counter()
            try:
                if self._external_client is not None:
                    resp = await self._external_client.post(
                        f"{self._base_url}/api/chat",
                        json=payload,
                        timeout=self._timeout_sec,
                    )
                else:
                    async with httpx.AsyncClient(timeout=self._timeout_sec) as client:
                        resp = await client.post(f"{self._base_url}/api/chat", json=payload)

                if resp.status_code in _RETRYABLE_STATUS_CODES and attempt < self._max_retries:
                    delay = min(15.0, (0.5 * (2**attempt)) + random.uniform(0.0, 0.25))  # noqa: S311
                    attempt += 1
                    await asyncio.sleep(delay)
                    continue

                resp.raise_for_status()
                body = resp.json()
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                message = body.get("message") or {}
                text = str(message.get("content") or "").strip()
                in_tok = int(body.get("prompt_eval_count") or 0)
                out_tok = int(body.get("eval_count") or 0)
                usage = LLMUsage(
                    model=self._model,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    cached=False,
                    latency_ms=latency_ms,
                )
                return text, usage
            except (httpx.TimeoutException, httpx.TransportError):
                if attempt >= self._max_retries:
                    raise
                delay = min(15.0, (0.5 * (2**attempt)) + random.uniform(0.0, 0.25))  # noqa: S311
                attempt += 1
                await asyncio.sleep(delay)

    async def generate_text(
        self,
        *,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[str, LLMUsage]:
        """Generate plain text completion using local Ollama `/api/chat`."""
        temp = self._temperature if temperature is None else temperature
        key = self._cache.build_key(
            model=self._model,
            temperature=temp,
            system_instruction=system_instruction,
            prompt=prompt,
            schema_signature="text/plain",
            max_output_tokens=max_output_tokens,
        )
        cached = await self._cache.get(key)
        if cached is not None:
            return cached

        messages: list[dict[str, str]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})

        options: dict[str, Any] = {
            "temperature": temp,
            "num_predict": max_output_tokens if max_output_tokens is not None else 768,
        }

        payload: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "stream": False,
            "options": options,
        }
        text, usage = await self._post_chat(payload)
        await self._cache.set(key, text=text, usage=usage)
        return text, usage

    async def generate_structured(
        self,
        *,
        prompt: str,
        schema: type[T],
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[T, LLMUsage]:
        """Generate schema-validated JSON via Ollama `format` constraint + parse retry."""
        temp = self._temperature if temperature is None else temperature
        json_schema = schema.model_json_schema()
        schema_sig = json.dumps(json_schema, sort_keys=True, separators=(",", ":"))
        key = self._cache.build_key(
            model=self._model,
            temperature=temp,
            system_instruction=system_instruction,
            prompt=prompt,
            schema_signature=schema_sig,
            max_output_tokens=max_output_tokens,
        )
        cached = await self._cache.get(key)
        if cached is not None:
            raw_cached, usage = cached
            return schema.model_validate_json(raw_cached), usage

        messages: list[dict[str, str]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})

        options: dict[str, Any] = {
            "temperature": temp,
            "num_predict": max_output_tokens if max_output_tokens is not None else 768,
        }

        payload: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "stream": False,
            "format": json_schema,
            "options": options,
        }

        last_err: Exception | None = None
        for parse_attempt in range(max(1, min(3, self._max_retries + 1))):
            if parse_attempt > 0:
                retry_temp = min(0.3, temp + 0.1 * parse_attempt)
                payload["options"] = {**options, "temperature": retry_temp}
            text, usage = await self._post_chat(payload)
            try:
                parsed = schema.model_validate_json(_strip_json_fences(text))
                await self._cache.set(key, text=parsed.model_dump_json(), usage=usage)
                return parsed, usage
            except ValidationError as exc:
                last_err = exc
        raise last_err if last_err is not None else RuntimeError("Structured output parsing failed")
