"""Unit tests for MCP token exchange, protocol parsing, manifest pin, and preview bounds."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from gdelt_intel.auth.exchange import exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import AuthError, TokenVerifier, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.mcp_server.artifact_store import _build_valid_json_preview
from gdelt_intel.mcp_server.policy import TenantRateLimiter
from gdelt_intel.mcp_server.protocol import (
    extract_trace_id,
    parse_artifact_uri,
    sanitize_error_message,
)
from gdelt_intel.mcp_server.tools import build_tool_manifest


def _tmp_settings(tmp_path: Path) -> Settings:
    return Settings(
        auth_private_key_path=tmp_path / "key.pem",
        auth_jwks_path=tmp_path / "jwks.json",
    )


@pytest.mark.unit
def test_token_exchange_mints_scoped_short_ttl_mcp_jwt(tmp_path: Path) -> None:
    cfg = _tmp_settings(tmp_path)
    api_jwt = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="alice",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=cfg.auth_private_key_path,
        jwks_path=cfg.auth_jwks_path,
        ttl_sec=600,
    )
    mcp_jwt, ctx, scopes = exchange_api_to_mcp_token(
        api_token=api_jwt,
        requested_scopes=["tools:hybrid_search", "resources:read"],
        settings=cfg,
        ttl_sec=180,
    )
    assert ctx.tenant_id == "acme_corp"
    assert ctx.role == "analyst"
    assert ctx.user_id == "alice"
    assert scopes == ("tools:hybrid_search", "resources:read")

    mcp_verifier = TokenVerifier(
        jwks_path=cfg.auth_jwks_path,
        expected_issuer=cfg.auth_issuer,
        expected_audience=cfg.auth_audience_mcp,
    )
    claims = mcp_verifier.verify_with_claims(mcp_jwt, max_ttl_sec=cfg.mcp_token_ttl_sec)
    assert claims.auth_ctx == ctx
    assert claims.scopes == frozenset({"tools:hybrid_search", "resources:read"})
    assert claims.exp - claims.iat == 180


@pytest.mark.unit
def test_token_exchange_rejects_wrong_audience_unknown_scope_and_excess_ttl(tmp_path: Path) -> None:
    cfg = _tmp_settings(tmp_path)
    wrong_aud_jwt = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="alice",
        audience="mcp://gdelt-intel",
        issuer=cfg.auth_issuer,
        private_key_path=cfg.auth_private_key_path,
        jwks_path=cfg.auth_jwks_path,
    )
    with pytest.raises(AuthError):
        exchange_api_to_mcp_token(api_token=wrong_aud_jwt, settings=cfg)

    api_jwt = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="alice",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=cfg.auth_private_key_path,
        jwks_path=cfg.auth_jwks_path,
        scopes=["tools:query_event_metrics"],
    )
    with pytest.raises(AuthError, match="Unsupported MCP scope"):
        exchange_api_to_mcp_token(
            api_token=api_jwt,
            requested_scopes=["tools:admin_delete"],
            settings=cfg,
        )
    with pytest.raises(AuthError, match="exceeds API token grants"):
        exchange_api_to_mcp_token(
            api_token=api_jwt,
            requested_scopes=["tools:hybrid_search"],
            settings=cfg,
        )
    with pytest.raises(AuthError, match="TTL"):
        exchange_api_to_mcp_token(
            api_token=api_jwt,
            requested_scopes=["tools:query_event_metrics"],
            settings=cfg,
            ttl_sec=999,
        )


@pytest.mark.unit
def test_protocol_helpers_and_sanitizer() -> None:
    tid = extract_trace_id(
        {"_meta": {"traceparent": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"}}
    )
    assert tid == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert len(extract_trace_id({})) == 32

    assert parse_artifact_uri("artifact://11111111-2222-3333-4444-555555555555") is not None
    assert parse_artifact_uri("file:///etc/passwd") is None
    assert parse_artifact_uri("artifact://not-a-uuid") is None

    err_sql = sanitize_error_message("SELECT * FROM chunks WHERE tenant_id='x'")
    assert err_sql == "Internal server error"
    assert sanitize_error_message("Top k must be <= 20") == "Top k must be <= 20"


@pytest.mark.unit
def test_offload_preview_stays_under_1024_bytes_and_valid_json() -> None:
    items = [{"source_id": f"id-{i}", "snippet": "x" * 240} for i in range(60)]
    payload = {"items": items, "returned_count": 60}
    env = _build_valid_json_preview(
        payload=payload,
        handle="artifact://11111111-2222-3333-4444-555555555555",
        size_bytes=50_000,
    )
    encoded = json.dumps(env, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    assert len(encoded) <= 1024
    decoded = json.loads(encoded.decode("utf-8"))
    assert decoded["truncated"] is True
    assert decoded["item_count"] == 60
    assert isinstance(decoded["preview"], list)


@pytest.mark.unit
def test_tool_manifest_matches_committed_lock_and_forbids_identity_fields() -> None:
    generated = build_tool_manifest()
    lock_path = Path("config/tools.lock.json")
    pinned = json.loads(lock_path.read_text(encoding="utf-8"))
    assert generated["manifest_sha256"] == pinned["manifest_sha256"]

    # S4: Tool input schemas must never carry caller identity fields.
    for tool in pinned.get("tools", []):
        input_schema_raw = json.dumps(tool.get("inputSchema", {})).lower()
        for forbidden in ("tenant_id", "auth_ctx", "access_role", "user_id"):
            assert forbidden not in input_schema_raw

    # S15 / hybrid_search output items expose non-secret ACL metadata for verifier checks.
    hs_tool = next(t for t in pinned.get("tools", []) if t.get("name") == "hybrid_search")
    item_props = hs_tool["outputSchema"]["$defs"]["HybridSearchItem"]["properties"]
    assert {"tenant_id", "access_role", "source_uri"}.issubset(set(item_props))


@pytest.mark.unit
async def test_a_redis_that_never_answers_does_not_hold_up_a_search() -> None:
    """Found by a drill (evals/drills.py): dead was handled, frozen was not."""

    class _FrozenPipeline:
        async def __aenter__(self) -> _FrozenPipeline:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        def incr(self, key: str) -> None:
            del key

        def expire(self, key: str, ttl: int) -> None:
            del key, ttl

        async def execute(self) -> list[int]:
            await asyncio.sleep(60)
            return [1]

    class _FrozenRedis:
        def pipeline(self, transaction: bool = True) -> _FrozenPipeline:
            del transaction
            return _FrozenPipeline()

    limiter = TenantRateLimiter(redis_client=_FrozenRedis(), limit_per_min=12)  # type: ignore[arg-type]
    async with asyncio.timeout(2):
        assert await limiter.check_and_consume("acme_corp") == (True, True)


@pytest.mark.unit
async def test_redis_unavailable_degrades_to_stricter_local_rate_limit() -> None:
    class _BrokenPipeline:
        async def __aenter__(self) -> _BrokenPipeline:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        def incr(self, key: str) -> None:
            del key

        def expire(self, key: str, ttl: int) -> None:
            del key, ttl

        async def execute(self) -> list[int]:
            raise RedisConnectionError("redis down")

    class _BrokenRedis:
        def pipeline(self, transaction: bool = True) -> _BrokenPipeline:
            del transaction
            return _BrokenPipeline()

    limiter = TenantRateLimiter(redis_client=_BrokenRedis(), limit_per_min=12)  # type: ignore[arg-type]
    assert limiter.fallback_limit == 3
    for idx in range(3):
        tid = f"t-{idx}-{dt.datetime.now(dt.UTC).timestamp()}"
        allowed, used_fb = await limiter.check_and_consume(tid)
        assert allowed is True
        assert used_fb is True

    # On one fixed tenant, the 4th call within window must fail closed!
    for idx in range(3):
        allowed, used_fb = await limiter.check_and_consume("acme_corp")
        assert allowed is True and used_fb is True, f"call {idx} failed"
    blocked, used_fb = await limiter.check_and_consume("acme_corp")
    assert blocked is False and used_fb is True
