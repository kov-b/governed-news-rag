"""Provider factory: `AnthropicLLMClient` (default), `GeminiLLMClient` or `OllamaLLMClient`."""

from __future__ import annotations

from gdelt_intel.config import Settings
from gdelt_intel.llm.base import LLMClient
from gdelt_intel.llm.cache import EvalDiskCache
from gdelt_intel.llm.claude import AnthropicLLMClient
from gdelt_intel.llm.gemini import GeminiLLMClient
from gdelt_intel.llm.ollama import OllamaLLMClient
from gdelt_intel.llm.resilience import ResilientLLMClient


def build_llm_client(
    settings: Settings,
    *,
    model_override: str | None = None,
) -> LLMClient:
    """Instantiate configured `LLMClient` using env-driven `Settings`."""
    provider = settings.llm_provider.strip().lower()
    cache = EvalDiskCache(
        enabled=settings.eval_llm_cache,
        cache_dir=settings.eval_llm_cache_dir,
    )

    model = model_override or settings.llm_model
    if not model:
        raise ValueError("LLM_MODEL (or JUDGE_MODEL) must be configured in .env")

    if provider in ("anthropic", "claude"):
        anthropic_key = (
            settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
        )
        return AnthropicLLMClient(
            api_key=anthropic_key,
            model=model,
            timeout_sec=settings.llm_timeout_sec,
            max_retries=settings.llm_max_retries,
            effort=settings.llm_effort,
            thinking_headroom_tokens=settings.anthropic_thinking_headroom_tokens,
            refusal_fallback=(
                settings.anthropic_refusal_fallback and model in settings.anthropic_fallback_models
            ),
            cache_prompts=settings.llm_cache_prompts,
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
    if provider == "vertex":
        project = (settings.vertex_project or settings.gcp_project_id or "").strip()
        location = (settings.vertex_location or settings.gcp_region or "us-central1").strip()
        return GeminiLLMClient(
            model=model,
            temperature=settings.llm_temperature,
            timeout_sec=settings.llm_timeout_sec,
            max_retries=settings.llm_max_retries,
            cache=cache,
            vertexai=True,
            project=project,
            location=location,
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


def llm_client_for_people(settings: Settings) -> ResilientLLMClient:
    """The client for questions that somebody is waiting for: three attempts at most.

    One layer tries again, the provider's own, because it knows how long to wait. There were two on
    top of each other, and one failure could turn into 15 attempts. This one only stops asking for a
    while when the provider keeps failing.
    """
    fewer = settings.model_copy(update={"llm_max_retries": min(2, settings.llm_max_retries)})
    return ResilientLLMClient(build_llm_client(fewer), max_retries=0)
