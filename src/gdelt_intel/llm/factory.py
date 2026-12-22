"""Provider factory: `AnthropicLLMClient` (default), `GeminiLLMClient` or `OllamaLLMClient`."""

from __future__ import annotations

from gdelt_intel.config import Settings
from gdelt_intel.llm.base import LLMClient
from gdelt_intel.llm.cache import EvalDiskCache
from gdelt_intel.llm.claude import AnthropicLLMClient
from gdelt_intel.llm.gemini import GeminiLLMClient
from gdelt_intel.llm.ollama import OllamaLLMClient


def build_llm_client(
    settings: Settings,
    *,
    model_override: str | None = None,
) -> LLMClient:
    """Instantiate configured `LLMClient` using env-driven `Settings`."""
    provider = settings.llm_provider.strip().lower()
    model = model_override or settings.llm_model
    if not model:
        raise ValueError("LLM_MODEL (or JUDGE_MODEL) must be configured in .env")

    cache = EvalDiskCache(
        enabled=settings.eval_llm_cache,
        cache_dir=settings.eval_llm_cache_dir,
    )
    if provider in ("anthropic", "claude"):
        api_key = (
            settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
        )
        return AnthropicLLMClient(
            api_key=api_key,
            model=model,
            timeout_sec=settings.llm_timeout_sec,
            max_retries=settings.llm_max_retries,
            effort=settings.llm_effort,
            thinking_headroom_tokens=settings.anthropic_thinking_headroom_tokens,
            refusal_fallback=(
                settings.anthropic_refusal_fallback and model in settings.anthropic_fallback_models
            ),
            cache=cache,
        )
    if provider == "gemini":
        api_key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else ""
        return GeminiLLMClient(
            api_key=api_key,
            model=model,
            temperature=settings.llm_temperature,
            timeout_sec=settings.llm_timeout_sec,
            max_retries=settings.llm_max_retries,
            cache=cache,
        )
    if provider == "ollama":
        return OllamaLLMClient(
            base_url=str(settings.ollama_base_url),
            model=model,
            temperature=settings.llm_temperature,
            timeout_sec=settings.llm_timeout_sec,
            max_retries=settings.llm_max_retries,
            cache=cache,
        )
    raise ValueError(f"Unsupported LLM_PROVIDER: {settings.llm_provider!r}")
