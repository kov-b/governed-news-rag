"""Async Claude client built on the official `anthropic` Python SDK (Messages API).

Why this shape:
- The pipelines pass small ``max_output_tokens`` caps (120-250) to keep answers short. Current
  Claude models think before answering, and thinking tokens count against ``max_tokens``, so the cap
  a caller gives is the *answer* budget and ``thinking_headroom_tokens`` is added on top. Without
  the headroom a short cap can be spent entirely on thinking and the answer comes back empty or cut
  off.
- Sampling parameters (``temperature``) are not sent: current Claude models reject them. Depth is
  controlled with ``output_config.effort`` instead (``LLM_EFFORT``); omitted, the model's own
  default applies.
- Structured output uses ``messages.parse(output_format=Schema)``: the SDK sends the Pydantic schema
  as ``output_config.format`` and validates the reply, so the JSON is schema-constrained at decode
  time.
- Server-side refusal fallback (``fallbacks="default"``) is on by default: if the requested model
  declines a request for policy reasons, the API re-runs it on the model's default fallback in the
  same call. A model without fallback support (Claude Haiku 5.5) answers the parameter with a 400,
  so the factory turns it on only for ``Settings.anthropic_fallback_models``. The model that
  actually answered is what ``LLMUsage.model`` records, so cost is priced against the model that did
  the work.
- The SDK owns retries (429/5xx/connection errors, honouring ``retry-after``); this client does not
  add a second retry loop. ``ResilientLLMClient`` still wraps it with the circuit breaker on the
  request path.
"""

from __future__ import annotations

import json
import time
from typing import Any, Literal, TypeVar

import anthropic
from pydantic import BaseModel

from gdelt_intel.llm.base import LLMUsage, ToolCall, Turn
from gdelt_intel.llm.cache import EvalDiskCache

T = TypeVar("T", bound=BaseModel)

Effort = Literal["low", "medium", "high", "xhigh", "max"]

#: Beta flag for server-side refusal fallback (``fallbacks`` request field).
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class LLMRefusalError(RuntimeError):
    """Raised when Claude (and any fallback model) declined: ``stop_reason == "refusal"``."""


class AnthropicLLMClient:
    """`LLMClient` implementation for Claude via `anthropic.AsyncAnthropic`."""

    def __init__(
        self,
        *,
        api_key: str | None,
        model: str,
        timeout_sec: int = 30,
        max_retries: int = 4,
        effort: Effort | None = None,
        thinking_headroom_tokens: int = 2048,
        refusal_fallback: bool = True,
        cache_prompts: bool = False,
        cache: EvalDiskCache | None = None,
        client: Any | None = None,
    ) -> None:
        self._model = model
        self._effort = effort
        self._headroom = max(0, thinking_headroom_tokens)
        self._refusal_fallback = refusal_fallback
        self._cache_prompts = cache_prompts
        self._cache = cache or EvalDiskCache(enabled=False)
        # An empty key falls through to the SDK's own credential chain (ANTHROPIC_API_KEY, an `ant
        # auth`
        # profile, workload identity), so no key value ever has to be copied into this process's
        # settings.
        self._client = client or anthropic.AsyncAnthropic(
            api_key=api_key or None,
            timeout=float(timeout_sec),
            max_retries=max_retries,
        )

    @property
    def model_name(self) -> str:
        return self._model

    def _request_kwargs(
        self, *, prompt: str, system_instruction: str | None, max_output_tokens: int | None
    ) -> dict[str, Any]:
        answer_budget = max_output_tokens if max_output_tokens is not None else 1024
        kwargs: dict[str, Any] = {
            "model": self._model,
            "max_tokens": answer_budget + self._headroom,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_instruction and self._cache_prompts:
            # everything up to here is the same for every question; what follows never is
            marked = {"type": "text", "text": system_instruction}
            kwargs["system"] = [{**marked, "cache_control": {"type": "ephemeral"}}]
        elif system_instruction:
            kwargs["system"] = system_instruction
        if self._effort is not None:
            kwargs["output_config"] = {"effort": self._effort}
        if self._refusal_fallback:
            kwargs["betas"] = [FALLBACK_BETA]
            kwargs["fallbacks"] = "default"
        return kwargs

    @staticmethod
    def _text_of(response: Any) -> str:
        return "".join(
            getattr(block, "text", "") for block in response.content if block.type == "text"
        ).strip()

    def _usage_of(self, response: Any, started: float) -> LLMUsage:
        usage = response.usage
        cache_read = int(getattr(usage, "cache_read_input_tokens", 0) or 0)
        cache_write = int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
        return LLMUsage(
            model=str(getattr(response, "model", None) or self._model),
            input_tokens=int(usage.input_tokens or 0) + cache_read + cache_write,
            # Output tokens include thinking tokens, which are billed as output.
            output_tokens=int(usage.output_tokens or 0),
            cache_read_tokens=cache_read,
            cache_write_tokens=cache_write,
            cached=False,
            latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
        )

    @staticmethod
    def _check_refusal(response: Any) -> None:
        if getattr(response, "stop_reason", None) == "refusal":
            details = getattr(response, "stop_details", None)
            category = getattr(details, "category", None) if details is not None else None
            raise LLMRefusalError(f"Claude declined the request (category={category!r})")

    def _messages(self) -> Any:
        # Fallbacks live on the beta Messages endpoint; without them the GA endpoint is used.
        return self._client.beta.messages if self._refusal_fallback else self._client.messages

    #: `converse` is there. The other providers don't have it, and then the fixed steps answer.
    can_use_tools = True

    async def converse[S: BaseModel](
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        schema: type[S],
        system_instruction: str,
        max_output_tokens: int,
        may_use_tools: bool = True,
        effort: Effort | None = None,
    ) -> tuple[Turn[S], LLMUsage]:
        """One round of a conversation with tools. Who runs them, and how often, is the caller's
        business. Without `may_use_tools` Claude has to answer from what it has."""
        kwargs = self._request_kwargs(
            prompt="",
            system_instruction=system_instruction,
            max_output_tokens=max_output_tokens,
        )
        # Each round sends all of the last one again. Kept by Claude for five minutes, that costs a
        # tenth, and the part that is the same for everybody is read by the next visitor as well.
        kwargs |= {"messages": messages, "tools": tools, "cache_control": {"type": "ephemeral"}}
        if effort is not None:
            kwargs["output_config"] = {"effort": effort}
        if not may_use_tools:
            kwargs["tool_choice"] = {"type": "none"}
        started = time.perf_counter()
        response = await self._messages().parse(output_format=schema, **kwargs)
        self._check_refusal(response)
        usage = self._usage_of(response, started)
        calls = [
            ToolCall(id=str(b.id), name=str(b.name), arguments=dict(b.input or {}))
            for b in response.content
            if b.type == "tool_use"
        ]
        if calls and response.stop_reason == "tool_use":
            return Turn(content=response.content, calls=calls, said=None), usage
        said = getattr(response, "parsed_output", None)
        if said is None:
            said = schema.model_validate_json(self._text_of(response))
        return Turn(content=response.content, calls=[], said=schema.model_validate(said)), usage

    async def generate_text(
        self,
        *,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[str, LLMUsage]:
        """Generate plain text. ``temperature`` is accepted for protocol parity and ignored."""
        del temperature
        key = self._cache.build_key(
            model=self._model,
            temperature=0.0,
            system_instruction=system_instruction,
            prompt=prompt,
            schema_signature=f"text/plain|effort={self._effort}",
            max_output_tokens=max_output_tokens,
        )
        cached = await self._cache.get(key)
        if cached is not None:
            return cached

        started = time.perf_counter()
        response = await self._messages().create(
            **self._request_kwargs(
                prompt=prompt,
                system_instruction=system_instruction,
                max_output_tokens=max_output_tokens,
            )
        )
        self._check_refusal(response)
        text = self._text_of(response)
        usage = self._usage_of(response, started)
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
        """Generate a schema-constrained object via structured outputs (``messages.parse``)."""
        del temperature
        schema_sig = json.dumps(schema.model_json_schema(), sort_keys=True, separators=(",", ":"))
        key = self._cache.build_key(
            model=self._model,
            temperature=0.0,
            system_instruction=system_instruction,
            prompt=prompt,
            schema_signature=f"{schema_sig}|effort={self._effort}",
            max_output_tokens=max_output_tokens,
        )
        cached = await self._cache.get(key)
        if cached is not None:
            raw_cached, cached_usage = cached
            return schema.model_validate_json(raw_cached), cached_usage

        started = time.perf_counter()
        response = await self._messages().parse(
            output_format=schema,
            **self._request_kwargs(
                prompt=prompt,
                system_instruction=system_instruction,
                max_output_tokens=max_output_tokens,
            ),
        )
        self._check_refusal(response)
        usage = self._usage_of(response, started)
        parsed = getattr(response, "parsed_output", None)
        if parsed is None:
            # Truncated or otherwise unparsed: validate the raw text so the caller sees the same
            # `ValidationError` it would get from any other provider.
            parsed = schema.model_validate_json(self._text_of(response))
        if not isinstance(parsed, schema):
            parsed = schema.model_validate(parsed)
        await self._cache.set(key, text=parsed.model_dump_json(), usage=usage)
        return parsed, usage
