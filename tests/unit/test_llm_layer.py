"""Unit tests for LLM protocol implementations, disk cache, pricing catalog, and factory."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel, SecretStr

from gdelt_intel.config import Settings
from gdelt_intel.llm import (
    EvalDiskCache,
    FakeLLM,
    GeminiLLMClient,
    LLMUsage,
    OllamaLLMClient,
    PricingCatalog,
    build_llm_client,
)


class _SampleOut(BaseModel):
    answer: str
    score: int


@pytest.mark.unit
def test_pricing_catalog_loads_yaml_and_computes_cost() -> None:
    catalog = PricingCatalog.load(Path("config/pricing.yaml"))
    usage = LLMUsage(model="models/gemini-2.5-flash", input_tokens=1_000_000, output_tokens=500_000)
    assert catalog.compute_cost_usd(usage) == pytest.approx(0.30 + 1.25)

    cached_usage = usage.model_copy(update={"cached": True})
    assert catalog.compute_cost_usd(cached_usage) == 0.0

    local_usage = LLMUsage(model="qwen2.5:1.5b", input_tokens=10_000, output_tokens=2_000)
    assert catalog.compute_cost_usd(local_usage) == 0.0

    lite_usage = LLMUsage(
        model="gemini-3.5-flash-lite", input_tokens=1_000_000, output_tokens=1_000_000
    )
    assert catalog.compute_cost_usd(lite_usage) == pytest.approx(0.25 + 1.50)

    judge_usage = LLMUsage(
        model="gemini-3.8-flash", input_tokens=1_000_000, output_tokens=1_000_000
    )
    assert catalog.compute_cost_usd(judge_usage) == pytest.approx(0.75 + 3.75)

    with pytest.raises(KeyError, match=r"missing from config/pricing\.yaml"):
        catalog.get_price("unknown-model-x")


@pytest.mark.unit
async def test_eval_disk_cache_respects_flag_and_hits(tmp_path: Path) -> None:
    disabled = EvalDiskCache(enabled=False, cache_dir=tmp_path / "c1")
    k = disabled.build_key(
        model="qwen2.5:1.5b",
        temperature=0.0,
        system_instruction=None,
        prompt="hi",
        schema_signature="text/plain",
        max_output_tokens=None,
    )
    await disabled.set(k, text="hello", usage=LLMUsage(model="qwen2.5:1.5b"))
    assert await disabled.get(k) is None

    enabled = EvalDiskCache(enabled=True, cache_dir=tmp_path / "c2")
    u = LLMUsage(model="qwen2.5:1.5b", input_tokens=5, output_tokens=3, latency_ms=42.0)
    await enabled.set(k, text="cached reply", usage=u)
    hit = await enabled.get(k)
    assert hit is not None
    txt, cached_usage = hit
    assert txt == "cached reply"
    assert cached_usage.cached is True
    assert cached_usage.latency_ms == 0.0
    assert cached_usage.input_tokens == 5


@pytest.mark.unit
async def test_fake_llm_text_and_structured() -> None:
    fake = FakeLLM(
        text_responses=["Answer one"],
        structured_responses=[_SampleOut(answer="ok", score=7)],
    )
    txt, u1 = await fake.generate_text(prompt="hello world")
    assert txt == "Answer one"
    assert u1.input_tokens == 2
    obj, u2 = await fake.generate_structured(prompt="extract", schema=_SampleOut)
    assert obj == _SampleOut(answer="ok", score=7)
    assert u2.output_tokens >= 1
    assert len(fake.calls) == 2

    cb_fake = FakeLLM(
        text_handler=lambda p, _s: f"echo:{p}",
        structured_handler=lambda _p, _s: _SampleOut(answer="cb", score=1),
    )
    t2, _ = await cb_fake.generate_text(prompt="q")
    assert t2 == "echo:q"
    s2, _ = await cb_fake.generate_structured(prompt="q", schema=_SampleOut)
    assert s2.score == 1


@pytest.mark.unit
async def test_gemini_client_retries_429_and_parses_structured(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls = 0

    async def _fast_sleep(_delay: float) -> None:
        return None

    monkeypatch.setattr("gdelt_intel.llm.gemini.asyncio.sleep", _fast_sleep)

    class _FakeModels:
        async def generate_content(
            self, *, model: str, contents: str, config: object
        ) -> SimpleNamespace:
            nonlocal calls
            del model, contents, config
            calls += 1
            if calls == 1:
                raise genai_errors.APIError(429, {"error": {"message": "rate limited"}})
            return SimpleNamespace(
                text=json.dumps({"answer": "verified", "score": 9}),
                usage_metadata=SimpleNamespace(
                    prompt_token_count=12,
                    candidates_token_count=5,
                    thoughts_token_count=3,
                ),
            )

    fake_genai_client = SimpleNamespace(aio=SimpleNamespace(models=_FakeModels()))
    cache = EvalDiskCache(enabled=True, cache_dir=tmp_path / "gem_cache")
    client = GeminiLLMClient(
        api_key="test-key",
        model="gemini-2.5-flash",
        cache=cache,
        client=fake_genai_client,
    )
    res, usage = await client.generate_structured(prompt="test", schema=_SampleOut)
    assert res == _SampleOut(answer="verified", score=9)
    assert calls == 2
    assert usage.input_tokens == 12
    assert usage.output_tokens == 8

    # Second identical call hits EvalDiskCache cleanly
    res2, usage2 = await client.generate_structured(prompt="test", schema=_SampleOut)
    assert res2 == res
    assert usage2.cached is True
    assert calls == 2


@pytest.mark.unit
async def test_ollama_client_mock_transport_and_factory(tmp_path: Path) -> None:
    attempts = 0

    def _handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        body = json.loads(request.content.decode("utf-8"))
        if attempts == 1:
            return httpx.Response(503, json={"error": "busy"})
        if "format" in body:
            return httpx.Response(
                200,
                json={
                    "message": {"content": '```json\n{"answer":"local ok","score":4}\n```'},
                    "prompt_eval_count": 20,
                    "eval_count": 10,
                },
            )
        return httpx.Response(
            200,
            json={"message": {"content": "plain reply"}, "prompt_eval_count": 7, "eval_count": 2},
        )

    transport = httpx.MockTransport(_handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        cache = EvalDiskCache(enabled=True, cache_dir=tmp_path / "ollama_cache")
        cli = OllamaLLMClient(
            base_url="http://127.0.0.1:11434",
            model="qwen2.5:1.5b",
            max_retries=2,
            cache=cache,
            client=http_client,
        )
        structured, usage = await cli.generate_structured(
            prompt="hello",
            schema=_SampleOut,
            system_instruction="sys",
        )
        assert structured == _SampleOut(answer="local ok", score=4)
        assert usage.input_tokens == 20
        assert usage.output_tokens == 10
        assert attempts == 2

        txt, u_txt = await cli.generate_text(prompt="hello text")
        assert txt == "plain reply"
        assert u_txt.output_tokens == 2

    settings_ollama = Settings(_env_file=None, llm_provider="ollama", llm_model="qwen2.5:1.5b")
    built_ollama = build_llm_client(settings_ollama)
    assert isinstance(built_ollama, OllamaLLMClient)

    settings_gem = Settings(
        _env_file=None,
        llm_provider="gemini",
        gemini_api_key=SecretStr("abc"),
        llm_model="gemini-2.5-flash",
    )
    built_gem = build_llm_client(settings_gem)
    assert isinstance(built_gem, GeminiLLMClient)

    flash38 = GeminiLLMClient(api_key="test-key", model="gemini-3.8-flash")
    tc38 = flash38._thinking_config()
    assert tc38 is not None and tc38.thinking_budget == 0

    lite35 = GeminiLLMClient(api_key="test-key", model="gemini-3.5-flash-lite")
    assert lite35._thinking_config() is None

    per_day_calls = 0

    class _PerDayModels:
        async def generate_content(
            self, *, model: str, contents: str, config: object
        ) -> SimpleNamespace:
            nonlocal per_day_calls
            del model, contents, config
            per_day_calls += 1
            raise genai_errors.APIError(
                429,
                {
                    "error": {
                        "message": "quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier"
                    }
                },
            )

    fail_fast_cli = GeminiLLMClient(
        api_key="test-key",
        model="gemini-3.8-flash",
        max_retries=5,
        client=SimpleNamespace(aio=SimpleNamespace(models=_PerDayModels())),
    )
    with pytest.raises(genai_errors.APIError):
        await fail_fast_cli.generate_text(prompt="hello")
    assert per_day_calls == 1


@pytest.mark.unit
async def test_vertex_provider_factory_adc_and_pricing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_kwargs: list[dict[str, object]] = []

    class _DummyVertexClient:
        def __init__(self, **kwargs: object) -> None:
            captured_kwargs.append(dict(kwargs))

    monkeypatch.setattr("gdelt_intel.llm.gemini.genai.Client", _DummyVertexClient)

    settings_vtx = Settings(
        _env_file=None,
        llm_provider="vertex",
        vertex_project="proj-gdelt-v2",
        vertex_location="us-central1",
        llm_model="gemini-3.5-flash-lite",
        judge_model="gemini-3.1-flash-lite",
    )
    gen_cli = build_llm_client(settings_vtx)
    judge_cli = build_llm_client(settings_vtx, model_override="gemini-3.1-flash-lite")
    assert isinstance(gen_cli, GeminiLLMClient)
    assert isinstance(judge_cli, GeminiLLMClient)
    assert gen_cli.model_name == "gemini-3.5-flash-lite"
    assert judge_cli.model_name == "gemini-3.1-flash-lite"
    assert len(captured_kwargs) == 2
    assert captured_kwargs[0]["vertexai"] is True
    assert captured_kwargs[0]["project"] == "proj-gdelt-v2"
    assert captured_kwargs[0]["location"] == "us-central1"
    assert "api_key" not in captured_kwargs[0]

    bad_settings = Settings(
        _env_file=None,
        llm_provider="vertex",
        vertex_project=None,
        gcp_project_id=None,
        llm_model="gemini-3.5-flash-lite",
    )
    with pytest.raises(ValueError, match="VERTEX_PROJECT"):
        build_llm_client(bad_settings)

    class _VertexModels:
        async def generate_content(
            self, *, model: str, contents: str, config: object
        ) -> SimpleNamespace:
            del model, contents, config
            return SimpleNamespace(
                text=json.dumps({"answer": "vertex ok", "score": 9}),
                usage_metadata=SimpleNamespace(
                    prompt_token_count=100,
                    candidates_token_count=15,
                    thoughts_token_count=0,
                ),
            )

    fake_vtx = GeminiLLMClient(
        model="gemini-3.5-flash-lite",
        vertexai=True,
        project="proj-gdelt-v2",
        location="us-central1",
        client=SimpleNamespace(aio=SimpleNamespace(models=_VertexModels())),
    )
    out, usage = await fake_vtx.generate_structured(prompt="ping", schema=_SampleOut)
    assert out == _SampleOut(answer="vertex ok", score=9)
    assert usage.input_tokens == 100

    catalog = PricingCatalog.load(Path("config/pricing.yaml"))
    vtx_cost = catalog.compute_cost_usd(
        LLMUsage(model="gemini-3.5-flash-lite", input_tokens=1_000_000, output_tokens=1_000_000),
        provider="vertex",
    )
    assert vtx_cost == pytest.approx(0.25 + 1.50)
