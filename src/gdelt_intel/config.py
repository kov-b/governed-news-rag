"""Typed application settings loaded exclusively from environment variables / .env."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_TOOLS_LOCK_PATH = Path(__file__).resolve().parents[2] / "config" / "tools.lock.json"


def default_mcp_protocol_version() -> str:
    """Read the pinned MCP protocol version dynamically from `config/tools.lock.json`."""
    if _DEFAULT_TOOLS_LOCK_PATH.is_file():
        data = json.loads(_DEFAULT_TOOLS_LOCK_PATH.read_text(encoding="utf-8"))
        proto = data.get("protocol_version")
        if isinstance(proto, str) and proto.strip():
            return proto.strip()
    return "latest"


class Settings(BaseSettings):
    """Application configuration with strict validation and SecretStr protection."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---------- App ----------
    # demo is open to strangers, who sign in as the invented companies: `_a_public_demo_has_limits`
    app_env: Literal["local", "ci", "staging", "prod", "demo"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    #: Take the first question only when it can be answered: models loaded, tool server ready. From
    #: a cold disk the first search is slower than a search may be, and its visitor saw an error.
    warm_up: bool = False

    # ---------- PostgreSQL ----------
    postgres_password: SecretStr = SecretStr("change_me_superuser")
    app_owner_password: SecretStr = SecretStr("change_me_owner")
    app_writer_password: SecretStr = SecretStr("change_me_writer")
    app_reader_password: SecretStr = SecretStr("change_me_reader")
    app_checkpoint_password: SecretStr = SecretStr("change_me_ckpt")
    app_auditor_password: SecretStr = SecretStr("change_me_auditor")
    app_maint_password: SecretStr = SecretStr("change_me_maint")

    database_url: SecretStr = SecretStr(
        "postgresql://app_reader:change_me_reader@localhost:5432/gdelt_rag_live"
    )
    database_url_writer: SecretStr = SecretStr(
        "postgresql://app_writer:change_me_writer@localhost:5432/gdelt_rag_live"
    )
    database_url_owner: SecretStr = SecretStr(
        "postgresql://app_owner:change_me_owner@localhost:5432/gdelt_rag_live"
    )
    eval_database_url: SecretStr = SecretStr(
        "postgresql://app_reader:change_me_reader@localhost:5432/gdelt_rag_eval"
    )
    checkpoint_database_url: SecretStr = SecretStr(
        "postgresql://app_checkpoint:change_me_ckpt@localhost:5432/gdelt_rag_live"
    )
    database_url_maint: SecretStr = SecretStr(
        "postgresql://app_maint:change_me_maint@localhost:5432/gdelt_rag_live"
    )
    database_url_auditor: SecretStr = SecretStr(
        "postgresql://app_auditor:change_me_auditor@localhost:5432/gdelt_rag_live"
    )

    db_pool_min: int = Field(default=1, ge=1, le=50)
    db_pool_max: int = Field(default=10, ge=1, le=100)
    #: How long a step waits for a connection. The library's 30 seconds are longer than a visitor.
    db_pool_timeout_sec: float = Field(default=5.0, gt=0.0, le=60.0)
    db_statement_timeout_ms: int = Field(default=3000, ge=100, le=60_000)
    langgraph_strict_msgpack: bool = True
    #: Off means questions and answers are never written down, and nobody can continue one later.
    save_conversations: bool = True
    checkpoint_ttl_hours: int = Field(default=168, ge=1, le=8760)
    kill_switch_disable_cache_and_tools: bool = False

    # ---------- Redis ----------
    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")

    # ---------- Identity ----------
    auth_issuer: str = "https://auth.local.gdelt-intel.dev"
    auth_audience_api: str = "api://gdelt-intel"
    auth_audience_mcp: str = "mcp://gdelt-intel"
    auth_private_key_path: Path = Path(".secrets/signing_key.pem")
    auth_jwks_path: Path = Path(".secrets/jwks.json")
    auth_token_ttl_sec: int = Field(default=900, ge=60, le=86_400)
    mcp_token_ttl_sec: int = Field(default=300, ge=30, le=3600)

    # ---------- LLM ----------
    # Claude (Anthropic Messages API) is the default provider; gemini and ollama remain selectable.
    llm_provider: str = "anthropic"
    anthropic_api_key: SecretStr | None = None
    # Effort for Claude (low|medium|high|xhigh|max); unset means the model's own default.
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] | None = None
    # Tokens added on top of each caller's answer cap so Claude's thinking cannot crowd out the
    # answer.
    anthropic_thinking_headroom_tokens: int = Field(default=2048, ge=0, le=64_000)
    # Server-side refusal fallback ("default" fallback model) on Claude requests. The API answers
    # the parameter with a 400 on a model without one (Claude Haiku 5.5, for example), so it is
    # sent only for the models Anthropic lists as supported (checked 2026-12-22).
    anthropic_refusal_fallback: bool = True
    anthropic_fallback_models: frozenset[str] = frozenset(
        {
            "claude-fable-5",
            "claude-fable-5-1",
            "claude-fable-5-2",
            "claude-opus-5",
            "claude-opus-5-5",
            "claude-opus-5-6",
            "claude-sonnet-5-5",
            "claude-sonnet-5-6",
        }
    )
    ollama_base_url: AnyHttpUrl = Field(default=AnyHttpUrl("http://127.0.0.1:11434"))
    gemini_api_key: SecretStr | None = None
    llm_model: str | None = None
    judge_model: str | None = None
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    #: Let Claude keep the fixed part of a request for five minutes. Worth it for an app in use all
    #: day; with a visitor now and then it writes and hardly ever reads (docs/DECISIONS.md).
    llm_cache_prompts: bool = False
    llm_timeout_sec: int = Field(default=30, ge=1, le=300)
    llm_max_retries: int = Field(default=4, ge=0, le=10)
    eval_llm_cache: bool = False
    eval_llm_cache_dir: Path = Path(".cache/eval_llm")

    # ---------- Retrieval models ----------
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = Field(default=384, ge=64, le=4096)
    embedding_model_v2: str = "BAAI/bge-base-en-v1.5"
    embedding_dim_v2: int = Field(default=768, ge=64, le=4096)
    embedding_dual_write: bool = False
    reranker_enabled: bool = True
    reranker_model: str = "Xenova/ms-marco-MiniLM-L-12-v2"
    #: How many scores to keep, so that a question asked again needs no new ranking. For the public
    #: demo, where most visitors press the same button. Elsewhere it stays off: a faster answer
    #: would tell one company that somebody at another had asked the same thing.
    reranker_remember: int = Field(default=0, ge=0, le=1_000_000)
    fastembed_cache_dir: Path = Path(".cache/fastembed")
    embedding_index_version: str = "v1"
    #: Look up record numbers as written (retrieval/exact.py). Off only to measure what it adds.
    exact_lookup_enabled: bool = True
    #: Claude must not link two facts that no source links. Off, it gets the instruction of the
    #: final test, which asked it to connect documents with events.
    strict_links_enabled: bool = True
    #: Claude declined, though the record that the question names was found: ask once more.
    second_look_enabled: bool = True

    # ---------- GDELT ingestion ----------
    gdelt_lastupdate_url: AnyHttpUrl = Field(
        default=AnyHttpUrl("http://data.gdeltproject.org/gdeltv2/lastupdate.txt")
    )
    gdelt_base_url: AnyHttpUrl = Field(default=AnyHttpUrl("http://data.gdeltproject.org/gdeltv2/"))
    gdelt_user_agent: str = "governed-news-rag"
    ingest_max_events_total: int = Field(default=6000, ge=1)
    ingest_max_events_per_slot: int = Field(default=30, ge=1)
    ingest_min_num_sources: int = Field(default=2, ge=1)
    ingest_with_gkg: bool = False
    ingest_concurrency: int = Field(default=4, ge=1, le=32)
    retention_days: int = Field(default=30, ge=1)

    # ---------- MCP ----------
    mcp_protocol_version: str = Field(default_factory=default_mcp_protocol_version)
    mcp_server_url: AnyHttpUrl = Field(default=AnyHttpUrl("http://localhost:8001/mcp"))
    mcp_use_google_id_token: bool = False
    mcp_allowed_tools: str = "hybrid_search,query_event_metrics,list_limits"
    mcp_tool_timeout_sec: float = Field(default=5.0, gt=0.0, le=60.0)
    mcp_max_top_k: int = Field(default=20, ge=1, le=100)
    mcp_max_window_days: int = Field(default=31, ge=1, le=365)
    mcp_rate_limit_per_min: int = Field(default=120, ge=1)
    # Agent Skills served over MCP (SEP-2640, Beta): one directory per skill, each with a SKILL.md
    mcp_skills_dir: Path = Path("skills")

    # ---------- A visitor's own document ----------
    #: Whether a question may bring a document along (`own_document.py`). For the app and for the
    #: tool server: both have to agree. For demos, because it knows only the invented companies.
    own_document_enabled: bool = False

    # ---------- Harness ----------
    harness_max_tool_bytes: int = Field(default=16_384, ge=256)
    harness_max_context_tokens: int = Field(default=2500, ge=128)
    harness_compact_thread_tokens: int = Field(default=1500, ge=128)
    harness_max_tool_rounds: int = Field(default=4, ge=1, le=20)
    #: Questions in people's own words go to Claude with the tools, which may search again after it
    #: has read (`agent/steps/freely.py`). Off is the strict mode: every search is fixed before a
    #: document is read, whatever the question (rule S5).
    free_lane_enabled: bool = False
    #: How long Claude thinks in each round. There are three or four, and somebody is waiting.
    free_lane_effort: Literal["low", "medium", "high"] | None = "low"
    free_lane_max_rounds: int = Field(default=5, ge=1, le=10)
    free_lane_max_usd: float = Field(default=0.02, gt=0.0, le=1.0)
    free_lane_answer_tokens: int = Field(default=2000, ge=256, le=8000)
    harness_run_timeout_sec: int = Field(default=60, ge=1, le=300)
    #: An answer that took longer leaves a line in the log with the time of every step.
    slow_answer_sec: float = Field(default=15.0, gt=0)
    #: Below this search score nothing is close enough, and the agent declines without asking the
    #: model. Chosen on practice questions. It once stood only in `.env.example`, which a container
    #: never sees, so the public demo ran without it and nobody noticed.
    abstain_rerank_threshold: float | None = Field(default=0.000254, ge=0.0, le=1.0)
    citation_drop_policy: Literal["keep_supported", "legacy_ratio"] = "keep_supported"
    #: Beside each question a small request of its own asks whether somebody may be in danger.
    watch_over_people: bool = True
    freshness_slo_minutes: int = Field(default=45, ge=1, le=10_080)
    timeline_date_lag_days: int = Field(default=1, ge=0, le=7)
    eval_reference_date: dt.date | None = None
    query_trace_log_path: Path | None = None

    # ---------- Semantic cache ----------
    semantic_cache_enabled: bool = False
    semantic_cache_threshold: float = Field(default=0.98, ge=0.0, le=1.0)
    semantic_cache_ttl_sec: int = Field(default=900, ge=1)
    semantic_cache_max_per_partition: int = Field(default=256, ge=1)

    # ---------- API Backpressure & Rate Limit ----------
    api_max_concurrent_runs: int = Field(default=16, ge=1, le=256)
    api_max_queue_depth: int = Field(default=16, ge=0, le=512)
    api_tenant_rate_limit_per_min: int = Field(default=120, ge=1, le=10_000)
    api_ip_rate_limit_per_min: int = Field(default=60, ge=1, le=10_000)
    api_identity_rate_limit_per_min: int = Field(default=60, ge=1, le=10_000)
    #: For a visitor's own Claude Code, which asks the tools directly (api/demo.py).
    api_tool_rate_limit_per_min: int = Field(default=30, ge=1, le=10_000)
    api_queue_timeout_sec: float = Field(default=5.0, gt=0.0, le=60.0)
    api_daily_request_cap: int = Field(default=0, ge=0, le=1_000_000)
    api_daily_visitor_cap: int = Field(default=0, ge=0, le=1_000_000)
    api_daily_spend_limit_usd: float = Field(default=0.0, ge=0.0, le=10_000.0)
    #: Counted when a question starts and corrected when its real cost is known, so a question that
    #: is broken off halfway still counts. More than the dearest question of the final test cost.
    api_spend_reserve_usd: float = Field(default=0.003, ge=0.0, le=10.0)
    #: How many proxies of ours stand in front and add to X-Forwarded-For. With 0 the header is
    #: ignored, because then only the visitor could have written it.
    api_trusted_proxies: int = Field(default=0, ge=0, le=5)
    api_max_body_bytes: int = Field(default=1_000_000, ge=1_024, le=50_000_000)
    api_demo_privacy_notice: str = (
        "This is a demo. Please don't enter personal data or secrets. Questions are counted, and "
        "neither they nor the answers are saved."
    )
    demo_identities_only: bool = False
    demo_allowed_tenants: str = "global_public,acme_corp,beta_bank"

    # ---------- Telemetry ----------
    otel_service_name: str = "gdelt-intel-api"
    otel_exporter_otlp_endpoint: AnyHttpUrl = Field(default=AnyHttpUrl("http://localhost:4318"))
    otel_exporter_otlp_enabled: bool = False
    metrics_port: int = Field(default=9090, ge=1024, le=65_535)
    otel_capture_content: bool = False
    otel_instrumentation_genai_capture_message_content: bool = False

    # ---------- Cloud ----------
    gcp_project_id: str | None = None
    gcp_region: str = "us-central1"
    vertex_project: str | None = None
    vertex_location: str = "us-central1"
    db_storage_limit_mb: int = Field(default=0, ge=0, le=1_000_000)
    db_storage_alarm_pct: float = Field(default=80.0, gt=0.0, le=100.0)

    @field_validator(
        "gemini_api_key",
        "anthropic_api_key",
        "llm_effort",
        "llm_model",
        "judge_model",
        "abstain_rerank_threshold",
        "gcp_project_id",
        "vertex_project",
        "query_trace_log_path",
        mode="before",
    )
    @classmethod
    def _empty_str_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("eval_reference_date", mode="before")
    @classmethod
    def _empty_eval_date_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator(
        "database_url",
        "database_url_writer",
        "database_url_owner",
        "eval_database_url",
        "checkpoint_database_url",
        "database_url_maint",
        "database_url_auditor",
    )
    @classmethod
    def _validate_postgres_url(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not raw.startswith(("postgresql://", "postgres://")):
            raise ValueError("Database URL must start with postgresql:// or postgres://")
        return value

    @field_validator("redis_url")
    @classmethod
    def _validate_redis_url(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not raw.startswith(("redis://", "rediss://")):
            raise ValueError("Redis URL must start with redis:// or rediss://")
        return value

    @model_validator(mode="after")
    def _validate_pool_bounds(self) -> Settings:
        if self.db_pool_min > self.db_pool_max:
            raise ValueError("db_pool_min must be <= db_pool_max")
        return self

    @model_validator(mode="after")
    def _a_public_demo_has_limits(self) -> Settings:
        """Open to everyone and paid by one person: without every daily limit it doesn't start.

        Two more things are not a choice there. Only the invented companies exist, and nothing a
        visitor writes is kept.
        """
        if self.app_env != "demo":
            return self
        limits = ("api_daily_spend_limit_usd", "api_daily_request_cap", "api_daily_visitor_cap")
        missing = [name.upper() for name in limits if not getattr(self, name)]
        if missing:
            raise ValueError(f"APP_ENV=demo needs {', '.join(missing)}")
        self.demo_identities_only = True
        self.save_conversations = False
        return self

    @model_validator(mode="after")
    def _no_own_document_where_things_are_kept(self) -> Settings:
        """A saved conversation has the answers in it, and they quote the document."""
        if self.own_document_enabled and self.save_conversations:
            raise ValueError("OWN_DOCUMENT_ENABLED needs SAVE_CONVERSATIONS=false")
        return self

    @property
    def allowed_mcp_tools(self) -> tuple[str, ...]:
        """Return parsed MCP tool names from comma-separated configuration."""
        return tuple(part.strip() for part in self.mcp_allowed_tools.split(",") if part.strip())

    @property
    def allowed_demo_tenants(self) -> tuple[str, ...]:
        """Return allowed tenant IDs when `demo_identities_only` is enabled."""
        return tuple(part.strip() for part in self.demo_allowed_tenants.split(",") if part.strip())
