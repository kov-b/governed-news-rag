"""Canonical runtime/eval configuration hash & parity comparison utilities."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from gdelt_intel.agent.steps.prompts import (
    PROMPT_VERSION,
    SECOND_LOOK,
    SECOND_LOOK_OWN,
    SYSTEM_CITED_ANSWER,
    SYSTEM_FULL_LIST_ANSWER,
    SYSTEM_IN_FULL,
    SYSTEM_MULTIHOP_ANSWER,
    SYSTEM_PARSE_INTENT,
    SYSTEM_TIMELINE_ANSWER,
)
from gdelt_intel.config import Settings
from gdelt_intel.pipelines.naive import _SYSTEM_PROMPT as _SYSTEM_NAIVE_PROMPT


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_prompt_hashes() -> dict[str, str]:
    """Return deterministic SHA-256 hashes of all system prompts that shape an answer.

    The look for somebody in danger (`agent/care.py`) isn't among them: it can put numbers to call
    in an answer's place, but never change one.
    """
    return {
        "parse_intent": _sha256_text(SYSTEM_PARSE_INTENT),
        "cited_answer": _sha256_text(SYSTEM_CITED_ANSWER),
        "timeline_answer": _sha256_text(SYSTEM_TIMELINE_ANSWER),
        "full_list_answer": _sha256_text(SYSTEM_FULL_LIST_ANSWER),
        "multihop_answer": _sha256_text(SYSTEM_MULTIHOP_ANSWER),
        "second_look": _sha256_text(SECOND_LOOK),
        "second_look_own": _sha256_text(SECOND_LOOK_OWN),
        "in_full": _sha256_text(SYSTEM_IN_FULL),
        "naive_rag": _sha256_text(_SYSTEM_NAIVE_PROMPT),
    }


def build_canonical_config(settings: Settings) -> dict[str, Any]:
    """Build a secret-free canonical config summary capturing all behavior-affecting fields.

    Excludes secrets, DSNs, key paths, environment labels, URLs, and `eval_reference_date`
    so eval runs match production `GET /version`.
    """
    return {
        "embedding_model": settings.embedding_model,
        "embedding_dim": settings.embedding_dim,
        "exact_lookup_enabled": settings.exact_lookup_enabled,
        "strict_links_enabled": settings.strict_links_enabled,
        "second_look_enabled": settings.second_look_enabled,
        "reranker_enabled": settings.reranker_enabled,
        "reranker_model": settings.reranker_model,
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model or "",
        # Claude takes no temperature, so none is sent and none is shown (llm/claude.py).
        **(
            {}
            if settings.llm_provider == "anthropic"
            else {"llm_temperature": float(settings.llm_temperature)}
        ),
        "abstain_rerank_threshold": (
            float(settings.abstain_rerank_threshold)
            if settings.abstain_rerank_threshold is not None
            else None
        ),
        "citation_drop_policy": settings.citation_drop_policy,
        "semantic_cache_enabled": settings.semantic_cache_enabled,
        "semantic_cache_threshold": float(settings.semantic_cache_threshold),
        "harness_max_context_tokens": settings.harness_max_context_tokens,
        "harness_compact_thread_tokens": settings.harness_compact_thread_tokens,
        "harness_max_tool_rounds": settings.harness_max_tool_rounds,
        "mcp_protocol_version": settings.mcp_protocol_version,
        # the fixed steps never call the others, so these stand with the lane that does
        "mcp_allowed_tools": [t for t in settings.allowed_mcp_tools if t in _OF_THE_FIXED_STEPS],
        "mcp_max_top_k": settings.mcp_max_top_k,
        "mcp_max_window_days": settings.mcp_max_window_days,
        "freshness_slo_minutes": settings.freshness_slo_minutes,
        "timeline_date_lag_days": settings.timeline_date_lag_days,
        "prompt_version": PROMPT_VERSION,
        "prompt_hashes": build_prompt_hashes(),
        **({"free_lane": _free_lane(settings)} if settings.free_lane_enabled else {}),
    }


#: What `agent/steps/plan.py` can plan.
_OF_THE_FIXED_STEPS = frozenset({"hybrid_search", "query_event_metrics"})


def _free_lane(settings: Settings) -> dict[str, Any]:
    """What shapes an answer in the lane where Claude searches itself. Only where it is on, so that
    the fingerprint of the fixed steps alone stays what it was when they were measured."""
    # here, because the lane imports nearly everything
    from gdelt_intel.agent.steps import freely

    said = (
        freely.SYSTEM_FREELY,
        freely.skill_text(settings.mcp_skills_dir),
        freely.IN_THEIR_LANGUAGE,
    )
    return {
        "effort": settings.free_lane_effort,
        "max_rounds": settings.free_lane_max_rounds,
        "max_usd": settings.free_lane_max_usd,
        "answer_tokens": settings.free_lane_answer_tokens,
        "tools": list(settings.allowed_mcp_tools),
        "prompts": [_sha256_text(text) for text in said],
    }


def compute_config_hash(settings: Settings) -> str:
    """Compute canonical SHA-256 hex digest over `build_canonical_config(settings)`."""
    canonical = build_canonical_config(settings)
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def get_git_sha() -> str:
    """Return short HEAD SHA from `GIT_SHA` env var or `.git/HEAD` without shelling out."""
    env_sha = os.environ.get("GIT_SHA", "").strip()
    if env_sha:
        return env_sha[:12]
    try:
        repo_root = Path(__file__).resolve().parents[2]
        head_file = repo_root / ".git" / "HEAD"
        if not head_file.is_file():
            return "unknown"
        raw = head_file.read_text(encoding="utf-8").strip()
        if raw.startswith("ref: "):
            ref_path = repo_root / ".git" / raw.removeprefix("ref: ").strip()
            if ref_path.is_file():
                return ref_path.read_text(encoding="utf-8").strip()[:7] or "unknown"
            packed = repo_root / ".git" / "packed-refs"
            if packed.is_file():
                target_ref = raw.removeprefix("ref: ").strip()
                for line in packed.read_text(encoding="utf-8").splitlines():
                    if not line.startswith("#") and line.endswith(f" {target_ref}"):
                        return line.split(" ", 1)[0][:7]
            return "unknown"
        return raw[:7] or "unknown"
    except Exception:
        return "unknown"


def diff_canonical_configs(
    eval_cfg: dict[str, Any],
    prod_cfg: dict[str, Any],
    *,
    prefix: str = "",
) -> list[dict[str, Any]]:
    """Compute sorted human-readable diffs between eval and prod canonical configs."""
    diffs: list[dict[str, Any]] = []
    all_keys = sorted(set(eval_cfg.keys()) | set(prod_cfg.keys()))
    for key in all_keys:
        full_key = f"{prefix}.{key}" if prefix else key
        ev_val = eval_cfg.get(key, "<missing>")
        pr_val = prod_cfg.get(key, "<missing>")
        if isinstance(ev_val, dict) and isinstance(pr_val, dict):
            diffs.extend(diff_canonical_configs(ev_val, pr_val, prefix=full_key))
        elif ev_val != pr_val:
            diffs.append({"key": full_key, "eval": ev_val, "prod": pr_val})
    return diffs
