"""Unit tests for typed Settings validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from gdelt_intel.config import Settings
from gdelt_intel.config_hash import build_canonical_config


@pytest.mark.unit
def test_settings_loads_defaults_and_parses_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    settings = Settings(_env_file=None)
    assert settings.app_env == "local"
    assert settings.db_pool_min <= settings.db_pool_max
    assert settings.allowed_mcp_tools == (
        "hybrid_search",
        "query_event_metrics",
        "list_limits",
    )
    assert settings.otel_capture_content is False


@pytest.mark.unit
def test_settings_loads_env_example_cleanly() -> None:
    settings = Settings(_env_file=".env.example")
    assert settings.gemini_api_key is None
    assert settings.llm_provider == "anthropic" and settings.anthropic_api_key is None
    assert settings.llm_model != settings.judge_model, "a model must not grade its own answers"
    assert settings.abstain_rerank_threshold == 0.000254
    assert settings.citation_drop_policy == "keep_supported"
    assert settings.semantic_cache_threshold == 0.98
    assert settings.otel_exporter_otlp_enabled is False
    assert settings.gcp_project_id is None


@pytest.mark.unit
def test_a_container_runs_with_the_settings_that_were_tested() -> None:
    """It never sees `.env.example`. Two values stood only there, so the public demo ran for days
    without the tested cut-off, and a question about unicorns in Narnia got news from Ghana."""
    tested, container = Settings(_env_file=".env.example"), Settings(_env_file=None)
    same = {"llm_model": "claude-haiku-5-5"}
    assert build_canonical_config(tested) == build_canonical_config(
        container.model_copy(update=same)
    )
    assert tested.harness_run_timeout_sec == container.harness_run_timeout_sec


@pytest.mark.unit
def test_settings_rejects_invalid_thresholds_and_urls() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, semantic_cache_threshold=1.5)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="mysql://user:pass@localhost:3306/db")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, redis_url="http://localhost:6379/0")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, db_pool_min=10, db_pool_max=2)


@pytest.mark.unit
def test_settings_masks_secrets() -> None:
    settings = Settings(_env_file=None, gemini_api_key="super-secret-key")
    assert "super-secret-key" not in repr(settings)
    assert "change_me_reader" not in repr(settings)
