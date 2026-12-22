"""Async Gemini client built on `google-genai` with backoff, token usage, and disk cache."""

from __future__ import annotations

import asyncio
import json
import random
import re
import time
from typing import Any, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError

from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.llm.cache import EvalDiskCache

T = TypeVar("T", bound=BaseModel)

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


class GeminiLLMClient:
    """Async `google-genai` client supporting AI Studio (`gemini`) and Vertex AI (`vertex`)."""

    def __init__(
        self,
        *,
        api_key: str = "",
        model: str,
        temperature: float = 0.0,
        timeout_sec: int = 30,
        max_retries: int = 4,
        cache: EvalDiskCache | None = None,
        client: Any | None = None,
        vertexai: bool = False,
        project: str | None = None,
        location: str | None = None,
    ) -> None:
        self._model = model
        self._vertexai = vertexai
        self._cache_model_key = f"vertex:{model}" if vertexai else model
        self._temperature = temperature
        self._timeout_ms = int(timeout_sec * 1000)
        self._max_retries = max_retries
        self._cache = cache or EvalDiskCache(enabled=False)
        if client is not None:
            self._client = client
        elif vertexai:
            proj = (project or "").strip()
            loc = (location or "").strip()
            if not proj or not loc:
                raise ValueError(
                    "VERTEX_PROJECT (or GCP_PROJECT_ID) and VERTEX_LOCATION must be non-empty "
                    "when instantiating GeminiLLMClient in Vertex AI mode"
                )
            self._client = genai.Client(
                vertexai=True,
                project=proj,
                location=loc,
                http_options=genai_types.HttpOptions(timeout=self._timeout_ms),
            )
        else:
            if not api_key.strip():
                raise ValueError(
                    "GEMINI_API_KEY must be non-empty when instantiating GeminiLLMClient"
                )
            self._client = genai.Client(
                api_key=api_key,
                http_options=genai_types.HttpOptions(timeout=self._timeout_ms),
            )

    @property
    def model_name(self) -> str:
        return self._model

    def _thinking_config(self) -> genai_types.ThinkingConfig | None:
        low = self._model.lower()
        if "flash" in low and "lite" not in low and not low.startswith("gemini-2.0"):
            return genai_types.ThinkingConfig(thinking_budget=0)
        return None

    async def _call_with_retry(
        self,
        *,
        prompt: str,
        config: genai_types.GenerateContentConfig,
    ) -> tuple[str, LLMUsage]:
        attempt = 0
        while True:
            t0 = time.perf_counter()
            try:
                response = await self._client.aio.models.generate_content(
                    model=self._model,
                    contents=prompt,
                    config=config,
                )
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                text = (getattr(response, "text", None) or "").strip()
                meta = getattr(response, "usage_metadata", None)
                in_tok = int(getattr(meta, "prompt_token_count", 0) or 0)
                cand_tok = int(getattr(meta, "candidates_token_count", 0) or 0)
                thought_tok = int(getattr(meta, "thoughts_token_count", 0) or 0)
                usage = LLMUsage(
                    model=self._model,
                    input_tokens=in_tok,
                    output_tokens=cand_tok + thought_tok,
                    cached=False,
                    latency_ms=latency_ms,
                )
                return text, usage
            except genai_errors.APIError as exc:
                status = getattr(exc, "code", None)
                if status not in _RETRYABLE_STATUS_CODES or attempt >= self._max_retries:
                    raise
                if status == 429:
                    msg = str(exc)
                    if "PerDay" in msg or "per day" in msg.lower():
                        raise
                    m = re.search(r"retry in ([0-9]+(?:\.[0-9]+)?)s", msg, re.IGNORECASE)
                    if m is not None:
                        delay = min(90.0, float(m.group(1)) + 1.5)
                    else:
                        delay = min(65.0, (4.0 * (2**attempt)) + random.uniform(0.5, 2.0))  # noqa: S311
                else:
                    delay = min(30.0, (1.0 * (2**attempt)) + random.uniform(0.0, 0.5))  # noqa: S311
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
        """Generate plain text completion via Gemini async API."""
        temp = self._temperature if temperature is None else temperature
        key = self._cache.build_key(
            model=self._cache_model_key,
            temperature=temp,
            system_instruction=system_instruction,
            prompt=prompt,
            schema_signature="text/plain",
            max_output_tokens=max_output_tokens,
        )
        cached = await self._cache.get(key)
        if cached is not None:
            return cached

        config = genai_types.GenerateContentConfig(
            temperature=temp,
            system_instruction=system_instruction,
            max_output_tokens=max_output_tokens,
            thinking_config=self._thinking_config(),
        )
        text, usage = await self._call_with_retry(prompt=prompt, config=config)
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
        """Generate schema-validated JSON via Gemini structured outputs."""
        temp = self._temperature if temperature is None else temperature
        schema_sig = json.dumps(schema.model_json_schema(), sort_keys=True, separators=(",", ":"))
        key = self._cache.build_key(
            model=self._cache_model_key,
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

        config = genai_types.GenerateContentConfig(
            temperature=temp,
            system_instruction=system_instruction,
            max_output_tokens=max_output_tokens,
            response_mime_type="application/json",
            response_schema=schema,
            thinking_config=self._thinking_config(),
        )
        text, usage = await self._call_with_retry(prompt=prompt, config=config)
        try:
            parsed = schema.model_validate_json(text)
        except ValidationError:
            retry_max_tokens = min(4096, max(1024, (max_output_tokens or 512) * 2))
            retry_config = genai_types.GenerateContentConfig(
                temperature=temp,
                system_instruction=system_instruction,
                max_output_tokens=retry_max_tokens,
                response_mime_type="application/json",
                response_schema=schema,
                thinking_config=self._thinking_config(),
            )
            text, retry_usage = await self._call_with_retry(prompt=prompt, config=retry_config)
            usage = LLMUsage(
                model=retry_usage.model,
                input_tokens=usage.input_tokens + retry_usage.input_tokens,
                output_tokens=usage.output_tokens + retry_usage.output_tokens,
                cached=False,
                latency_ms=round(usage.latency_ms + retry_usage.latency_ms, 2),
            )
            parsed = schema.model_validate_json(text)
        await self._cache.set(key, text=parsed.model_dump_json(), usage=usage)
        return parsed, usage
