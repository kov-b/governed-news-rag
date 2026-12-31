"""Unit tests for the Claude client: real `anthropic` SDK requests against a mock transport.

No network: every request is answered by `httpx2.MockTransport`, so these tests pin the request
shape the
SDK actually sends (headers, body) and how responses, refusals and fallbacks are read back.
"""

from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest
from pydantic import BaseModel, SecretStr

from gdelt_intel.config import Settings
from gdelt_intel.llm import (
    AnthropicLLMClient,
    EvalDiskCache,
    LLMRefusalError,
    PricingCatalog,
    build_llm_client,
)
from gdelt_intel.llm.claude import FALLBACK_BETA
from gdelt_intel.llm.factory import llm_client_for_people
from gdelt_intel.llm.resilience import ProviderUnavailableError


class _Verdict(BaseModel):
    answer: str
    score: int


def _message(
    content: list[dict[str, Any]],
    *,
    model: str = "claude-opus-5-6",
    stop_reason: str = "end_turn",
    stop_details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": content,
        "stop_reason": stop_reason,
        "stop_details": stop_details,
        "stop_sequence": None,
        "usage": {"input_tokens": 40, "output_tokens": 25},
    }


def _client(
    responses: list[dict[str, Any]],
    seen: list[httpx2.Request],
    **kwargs: Any,
) -> AnthropicLLMClient:
    queue = list(responses)

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json=queue.pop(0))

    sdk = anthropic.AsyncAnthropic(
        api_key="test-key",
        max_retries=0,
        http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler)),
    )
    return AnthropicLLMClient(api_key="test-key", model="claude-opus-5-6", client=sdk, **kwargs)


@pytest.mark.unit
async def test_text_request_shape_adds_headroom_effort_and_fallback() -> None:
    seen: list[httpx2.Request] = []
    client = _client(
        [
            _message(
                [
                    {"type": "thinking", "thinking": "", "signature": "s"},
                    {"type": "text", "text": " Kyiv. "},
                ]
            )
        ],
        seen,
        effort="low",
        thinking_headroom_tokens=1000,
    )
    text, usage = await client.generate_text(
        prompt="Where?", system_instruction="Be brief.", temperature=0.0, max_output_tokens=220
    )
    assert text == "Kyiv."
    assert usage.model == "claude-opus-5-6"
    assert (usage.input_tokens, usage.output_tokens) == (40, 25)

    body = json.loads(seen[0].content)
    assert body["max_tokens"] == 1220  # the caller's answer cap plus thinking headroom
    assert body["system"] == "Be brief."
    assert body["output_config"] == {"effort": "low"}
    assert body["fallbacks"] == "default"
    assert "temperature" not in body  # current Claude models reject sampling parameters
    assert FALLBACK_BETA in seen[0].headers["anthropic-beta"]
    assert seen[0].url.path == "/v1/messages"


@pytest.mark.unit
async def test_structured_output_sends_schema_and_caches(tmp_path: Path) -> None:
    seen: list[httpx2.Request] = []
    cache = EvalDiskCache(enabled=True, cache_dir=tmp_path / "claude_cache")
    client = _client(
        [_message([{"type": "text", "text": json.dumps({"answer": "verified", "score": 9})}])],
        seen,
        cache=cache,
    )
    out, usage = await client.generate_structured(prompt="judge", schema=_Verdict)
    assert out == _Verdict(answer="verified", score=9)
    assert usage.cached is False

    body = json.loads(seen[0].content)
    fmt = body["output_config"]["format"]
    assert fmt["type"] == "json_schema"
    assert set(fmt["schema"]["properties"]) == {"answer", "score"}

    again, usage2 = await client.generate_structured(prompt="judge", schema=_Verdict)
    assert again == out
    assert usage2.cached is True
    assert len(seen) == 1  # the second call never reached the API


@pytest.mark.unit
async def test_refusal_raises_and_fallback_model_is_recorded() -> None:
    seen: list[httpx2.Request] = []
    refused = _client(
        [
            _message(
                [],
                stop_reason="refusal",
                stop_details={"type": "refusal", "category": "cyber", "explanation": None},
            )
        ],
        seen,
    )
    with pytest.raises(LLMRefusalError, match="cyber"):
        await refused.generate_text(prompt="x")

    rescued = _client([_message([{"type": "text", "text": "ok"}], model="claude-opus-5")], seen)
    _, usage = await rescued.generate_text(prompt="x")
    assert usage.model == "claude-opus-5"  # priced against the model that answered
    assert PricingCatalog.load(Path("config/pricing.yaml")).compute_cost_usd(usage) > 0.0


@pytest.mark.unit
async def test_fallback_disabled_uses_ga_endpoint_without_beta() -> None:
    seen: list[httpx2.Request] = []
    client = _client([_message([{"type": "text", "text": "ok"}])], seen, refusal_fallback=False)
    await client.generate_text(prompt="x", max_output_tokens=10)
    body = json.loads(seen[0].content)
    assert "fallbacks" not in body
    assert "output_config" not in body
    assert FALLBACK_BETA not in seen[0].headers.get("anthropic-beta", "")


@pytest.mark.unit
def test_factory_builds_claude_by_default_and_keeps_other_providers() -> None:
    settings = Settings(
        _env_file=None,
        llm_model="claude-opus-5-6",
        anthropic_api_key=SecretStr("test-key"),
        llm_effort="medium",
    )
    assert settings.llm_provider == "anthropic"
    client = build_llm_client(settings)
    assert isinstance(client, AnthropicLLMClient)
    assert client.model_name == "claude-opus-5-6"

    judge = build_llm_client(settings, model_override="claude-sonnet-5-6")
    assert judge.model_name == "claude-sonnet-5-6"

    gemini = build_llm_client(
        Settings(
            _env_file=None,
            llm_provider="gemini",
            llm_model="gemini-3.5-flash-lite",
            gemini_api_key=SecretStr("k"),
        )
    )
    assert gemini.model_name == "gemini-3.5-flash-lite"


@pytest.mark.unit
async def test_factory_sends_fallbacks_only_to_models_that_accept_them() -> None:
    """Claude Haiku 5.5 answers ``fallbacks`` with a 400, so the factory leaves it out."""
    settings = Settings(_env_file=None, anthropic_api_key=SecretStr("test-key"))
    for model, expected in (("claude-opus-5-6", True), ("claude-haiku-5-5", False)):
        client = build_llm_client(settings, model_override=model)
        assert isinstance(client, AnthropicLLMClient)
        body = client._request_kwargs(prompt="x", system_instruction=None, max_output_tokens=10)
        assert ("fallbacks" in body, "betas" in body) == (expected, expected)


@pytest.mark.unit
@pytest.mark.parametrize("status", [429, 500, 529])
async def test_claude_is_asked_three_times_at_most(
    status: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two layers used to try again: 15 attempts for a 429 or a 500, and 5 for a 529."""
    attempts = 0

    def always_fails(request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        error = {"type": "error", "error": {"type": "some_error", "message": "not now"}}
        return httpx2.Response(status, json=error, headers={"retry-after-ms": "1"})

    sdk = functools.partial(
        anthropic.AsyncAnthropic,
        http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(always_fails)),
    )
    monkeypatch.setattr(anthropic, "AsyncAnthropic", sdk)
    settings = Settings(
        _env_file=None,
        llm_provider="anthropic",
        llm_model="claude-haiku-5-5",
        anthropic_api_key=SecretStr("k"),
    )
    client = llm_client_for_people(settings)
    with pytest.raises(ProviderUnavailableError):
        await client.generate_text(prompt="Hello?")
    assert attempts == 3


@pytest.mark.unit
async def test_the_fixed_part_is_marked_for_claudes_cache_only_when_asked() -> None:
    reply = _message([{"type": "text", "text": "Yes."}], model="claude-haiku-5-5")
    reply["usage"] |= {"cache_read_input_tokens": 1000, "cache_creation_input_tokens": 0}
    seen: list[httpx2.Request] = []
    plain, caching = _client([reply], seen), _client([reply], seen, cache_prompts=True)
    await plain.generate_text(prompt="Hello?", system_instruction="Be brief.")
    _, usage = await caching.generate_text(prompt="Hello?", system_instruction="Be brief.")
    without, with_mark = (json.loads(request.content) for request in seen)
    assert without["system"] == "Be brief."
    (block,) = with_mark["system"]
    assert block["text"] == "Be brief." and block["cache_control"] == {"type": "ephemeral"}
    # the question changes every time, so it stands behind the mark and has none
    assert with_mark["messages"] == [{"role": "user", "content": "Hello?"}]

    # 1,040 tokens went in, 1,000 of them from the cache at a tenth of the price
    assert (usage.input_tokens, usage.cache_read_tokens) == (1040, 1000)
    price = PricingCatalog.load().get_price("claude-haiku-5-5")
    expected = (40 + 100) / 1e6 * price.input_per_1m_usd + 25 / 1e6 * price.output_per_1m_usd
    assert PricingCatalog.load().compute_cost_usd(usage) == pytest.approx(expected)


@pytest.mark.unit
async def test_a_conversation_with_tools_goes_back_whole_and_ends_when_it_has_to() -> None:
    call = {"type": "tool_use", "id": "t1", "name": "hybrid_search", "input": {"query": "strike"}}
    said = {"type": "text", "text": json.dumps({"answer": "yes", "score": 1})}
    seen: list[httpx2.Request] = []
    client = _client(
        [_message([call], stop_reason="tool_use"), _message([said])], seen, refusal_fallback=False
    )
    assert client.can_use_tools
    tools = [{"name": "hybrid_search", "description": "d", "input_schema": {"type": "object"}}]
    messages: list[dict[str, Any]] = [{"role": "user", "content": "Any strikes?"}]
    rest: dict[str, Any] = {
        "tools": tools,
        "schema": _Verdict,
        "system_instruction": "Be brief.",
        "max_output_tokens": 100,
    }
    first, _ = await client.converse(messages=messages, **rest)
    assert [(c.id, c.name, c.arguments) for c in first.calls] == [
        ("t1", "hybrid_search", {"query": "strike"})
    ]
    assert first.said is None
    messages.append({"role": "assistant", "content": first.content})
    second, usage = await client.converse(messages=messages, **rest, may_use_tools=False)
    assert second.said == _Verdict(answer="yes", score=1) and not second.calls
    assert usage.output_tokens == 25
    one, two = (json.loads(request.content) for request in seen)
    assert "tool_choice" not in one and two["tool_choice"] == {"type": "none"}
    assert one["cache_control"] == {"type": "ephemeral"}
    assert two["messages"][1]["content"][0]["id"] == "t1"
    assert one["output_config"]["format"]["type"] == "json_schema"
