"""Stateless ASGI FastAPI MCP 2026-07-28 server application (`port 8001`, §P4.2-P4.7)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import psycopg
import redis.asyncio as aioredis
from fastapi import FastAPI, Header, Request, Response
from fastapi.responses import JSONResponse
from opentelemetry import trace
from pydantic import ValidationError

from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES
from gdelt_intel.auth.tokens import AuthError, TokenVerifier, VerifiedTokenClaims
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.embedder import EmbedderProtocol, FastEmbedder
from gdelt_intel.mcp_server.artifact_store import maybe_offload_payload, read_artifact
from gdelt_intel.mcp_server.audit import hash_canonical_args, hash_user_id, write_audit_entry
from gdelt_intel.mcp_server.policy import (
    PolicyViolation,
    TenantRateLimiter,
    enforce_argument_bounds,
    enforce_resource_policy,
    enforce_tool_policy,
)
from gdelt_intel.mcp_server.protocol import (
    ARTIFACT_UNAVAILABLE_MESSAGE,
    JSONRPC_INTERNAL_ERROR,
    JSONRPC_INVALID_PARAMS,
    JSONRPC_INVALID_REQUEST,
    JSONRPC_METHOD_NOT_FOUND,
    JSONRPC_NOT_FOUND,
    JSONRPC_PARSE_ERROR,
    JSONRPC_RATE_LIMITED,
    JSONRPC_TIMEOUT,
    JSONRPC_UNAUTHORIZED,
    SUPPORTED_METHODS,
    JsonRpcRequest,
    extract_trace_id,
    jsonrpc_error,
    jsonrpc_result,
    parse_artifact_uri,
)
from gdelt_intel.mcp_server.skills import EXTENSION_ID as SKILLS_EXTENSION_ID
from gdelt_intel.mcp_server.skills import load_skill_catalog
from gdelt_intel.mcp_server.tools import (
    MCP_PROTOCOL_VERSION,
    HybridSearchInput,
    QueryEventMetricsInput,
    build_tool_manifest,
    execute_hybrid_search,
    execute_query_event_metrics,
)
from gdelt_intel.observability.metrics import (
    record_mcp_server_duration,
    record_offload,
    record_rate_limit_rejection,
    record_rbac_denial,
)
from gdelt_intel.observability.telemetry import (
    configure_telemetry,
    extract_w3c_context,
    get_tracer,
    instrument_fastapi_app,
)
from gdelt_intel.pipelines.hybrid_rag import RerankerProtocol

ToolExecutor = Callable[
    [psycopg.AsyncConnection[Any], str, Any, VerifiedTokenClaims],
    Awaitable[dict[str, Any]],
]


def _audit_salt(settings: Settings) -> str:
    return settings.auth_issuer


def _bearer_token(auth_header: str | None) -> str:
    if not auth_header:
        return ""
    parts = auth_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return ""
    return parts[1].strip()


async def _record_audit(
    writer_pool: Any,
    *,
    trace_id: str,
    tenant_id: str,
    role: str,
    user_hash: str,
    action: str,
    method: str,
    tool: str | None,
    args_sha256: str,
    decision: str,
    reason: str,
    latency_ms: float,
    result_bytes: int,
    offloaded: bool,
) -> None:
    if writer_pool is None:
        return
    async with writer_pool.connection() as wconn:
        await write_audit_entry(
            wconn,
            trace_id=trace_id,
            tenant_id=tenant_id,
            role=role,
            user_hash=user_hash,
            action=action,
            method=method,
            tool=tool,
            args_sha256=args_sha256,
            decision=decision,
            reason=reason,
            latency_ms=latency_ms,
            result_bytes=result_bytes,
            offloaded=offloaded,
        )


def create_mcp_app(
    *,
    settings: Settings | None = None,
    embedder: EmbedderProtocol | None = None,
    reranker: RerankerProtocol | None = None,
    pools: DatabasePools | None = None,
    redis_client: aioredis.Redis | None = None,
    token_verifier: TokenVerifier | None = None,
    tool_executor_override: ToolExecutor | None = None,
    manifest_override: dict[str, Any] | None = None,
) -> FastAPI:
    """Build a strictly stateless MCP 2026-07-28 ASGI app (zero per-client session state)."""
    cfg = settings or Settings()
    verifier = token_verifier or TokenVerifier(
        jwks_path=cfg.auth_jwks_path,
        expected_issuer=cfg.auth_issuer,
        expected_audience=cfg.auth_audience_mcp,
    )
    active_embed_column = "embedding_v2" if cfg.embedding_index_version == "v2" else "embedding"
    if embedder is not None:
        active_embedder: EmbedderProtocol = embedder
    elif cfg.embedding_index_version == "v2":
        active_embedder = FastEmbedder(
            model_name=cfg.embedding_model_v2,
            cache_dir=cfg.fastembed_cache_dir,
            dim=cfg.embedding_dim_v2,
        )
    else:
        active_embedder = FastEmbedder(
            model_name=cfg.embedding_model,
            cache_dir=cfg.fastembed_cache_dir,
            dim=cfg.embedding_dim,
        )
    owned_pools = pools is None
    active_pools = pools or DatabasePools(cfg)
    owned_redis = redis_client is None
    active_redis = redis_client or aioredis.from_url(cfg.redis_url.get_secret_value())
    rate_limiter = TenantRateLimiter(
        redis_client=active_redis,
        limit_per_min=cfg.mcp_rate_limit_per_min,
    )
    manifest = manifest_override or build_tool_manifest(cfg.allowed_mcp_tools)
    skill_catalog = load_skill_catalog(cfg.mcp_skills_dir)
    audit_salt = _audit_salt(cfg)

    @asynccontextmanager
    async def _lifespan(application: FastAPI) -> AsyncIterator[None]:
        configure_telemetry(cfg, service_name="gdelt-intel-mcp")
        instrument_fastapi_app(application)
        if owned_pools:
            await active_pools.open()
        try:
            yield
        finally:
            if owned_pools:
                await active_pools.close()
            if owned_redis:
                await active_redis.aclose()

    app = FastAPI(
        title="GDELT Intel Stateless MCP 2026-07-28 Server",
        version="0.4.0",
        lifespan=_lifespan,
    )

    @app.get("/health")
    async def mcp_health() -> dict[str, str]:
        return {"status": "ok", "protocol": MCP_PROTOCOL_VERSION, "stateless": "true"}

    @app.get("/.well-known/oauth-protected-resource")
    async def oauth_protected_resource() -> dict[str, Any]:
        """RFC 9728 OAuth 2.1 Protected Resource Metadata."""
        base_resource = str(cfg.mcp_server_url).rstrip("/")
        return {
            "resource": base_resource,
            "resource_audience": cfg.auth_audience_mcp,
            "authorization_servers": [cfg.auth_issuer],
            "bearer_methods_supported": ["header"],
            "scopes_supported": list(MCP_SUPPORTED_SCOPES),
            "client_id_metadata_document_supported": True,
            "client_id_metadata_example": (
                "http://localhost:8001/.well-known/oauth-client-metadata.example.json"
            ),
        }

    @app.get("/.well-known/oauth-client-metadata.example.json")
    async def oauth_client_metadata_stub() -> dict[str, Any]:
        """Static local Client ID Metadata Document stub (not for production)."""
        return {
            "_stub": True,
            "_note": "Illustrative local RFC / MCP Client ID Metadata Document fixture only.",
            "client_id": "http://localhost:8001/.well-known/oauth-client-metadata.example.json",
            "client_name": "gdelt-intel-local-mcp-client",
            "grant_types": ["urn:ietf:params:oauth:grant-type:token-exchange"],
            "token_endpoint_auth_method": "none",
            "scope": " ".join(MCP_SUPPORTED_SCOPES),
        }

    @app.post("/mcp")
    async def handle_mcp_rpc(
        request: Request,
        authorization: str | None = Header(default=None),
        mcp_protocol_version: str | None = Header(default=None, alias="MCP-Protocol-Version"),
        mcp_method: str | None = Header(default=None, alias="Mcp-Method"),
        mcp_name: str | None = Header(default=None, alias="Mcp-Name"),
    ) -> Response:
        t0 = time.perf_counter()
        raw_body = await request.body()
        req_id: str | int | None = None
        trace_id = uuid.uuid4().hex
        tenant_id = "anonymous"
        role = "none"
        user_hash = hash_user_id("anonymous", salt=audit_salt)
        body_method = ""
        tool_name: str | None = None
        args_hash = hash_canonical_args({})

        async def _audit_and_reply(
            *,
            status_code: int,
            payload: dict[str, Any],
            decision: str,
            reason: str,
            action: str = "mcp_rpc",
            offloaded: bool = False,
            headers: dict[str, str] | None = None,
        ) -> Response:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            res_bytes = len(
                json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            )
            record_mcp_server_duration(
                method=body_method or (mcp_method or ""),
                tool_name=tool_name or "",
                decision=decision,
                duration_sec=elapsed_ms / 1000.0,
            )
            if offloaded and tool_name:
                record_offload(tool_name)
            if decision == "deny":
                if reason in {"forbidden", "scope_denied", "tool_not_allowed", "unauthorized"}:
                    record_rbac_denial("mcp")
                elif reason.startswith("rate_limit"):
                    record_rate_limit_rejection("mcp_tenant")
            await _record_audit(
                active_pools.writer,
                trace_id=trace_id,
                tenant_id=tenant_id,
                role=role,
                user_hash=user_hash,
                action=action,
                method=body_method or (mcp_method or ""),
                tool=tool_name,
                args_sha256=args_hash,
                decision=decision,
                reason=reason,
                latency_ms=elapsed_ms,
                result_bytes=res_bytes,
                offloaded=offloaded,
            )
            return JSONResponse(status_code=status_code, content=payload, headers=headers)

        with contextlib.ExitStack() as span_stack:
            # 1. Parse JSON-RPC body safely
            try:
                parsed_raw = json.loads(raw_body)
                rpc = JsonRpcRequest.model_validate(parsed_raw)
            except (json.JSONDecodeError, UnicodeDecodeError, ValidationError):
                return await _audit_and_reply(
                    status_code=400,
                    payload=jsonrpc_error(
                        None, code=JSONRPC_PARSE_ERROR, message="Invalid JSON-RPC payload"
                    ),
                    decision="deny",
                    reason="invalid_jsonrpc",
                )

            req_id = rpc.id
            body_method = rpc.method
            trace_id = extract_trace_id(rpc.params)
            args_hash = hash_canonical_args(rpc.params.get("arguments", rpc.params))

            parent_ctx = extract_w3c_context(rpc.params.get("_meta"))
            tracer = get_tracer("gdelt_intel.mcp_server")
            rpc_span = span_stack.enter_context(
                tracer.start_as_current_span(
                    rpc.method, context=parent_ctx, kind=trace.SpanKind.SERVER
                )
            )
            rpc_span.set_attribute("mcp.method.name", rpc.method)
            rpc_span.set_attribute("mcp.protocol.version", MCP_PROTOCOL_VERSION)
            rpc_span.set_attribute("jsonrpc.request.id", str(req_id))

            # 2. Authenticate OAuth 2.1 bearer token (aud = mcp://, ttl <= MCP_TOKEN_TTL_SEC)
            token_str = _bearer_token(authorization)
            try:
                claims = verifier.verify_with_claims(token_str, max_ttl_sec=cfg.mcp_token_ttl_sec)
            except AuthError as exc:
                return await _audit_and_reply(
                    status_code=401,
                    payload=jsonrpc_error(req_id, code=JSONRPC_UNAUTHORIZED, message=str(exc)),
                    decision="deny",
                    reason="unauthorized",
                )

            tenant_id = claims.auth_ctx.tenant_id
            role = claims.auth_ctx.role
            user_hash = hash_user_id(claims.auth_ctx.user_id, salt=audit_salt)

            # 3. Validate 2026-07-28 headers vs JSON-RPC body
            if mcp_protocol_version != MCP_PROTOCOL_VERSION:
                return await _audit_and_reply(
                    status_code=400,
                    payload=jsonrpc_error(
                        req_id,
                        code=JSONRPC_INVALID_REQUEST,
                        message=f"MCP-Protocol-Version header must equal {MCP_PROTOCOL_VERSION}",
                    ),
                    decision="deny",
                    reason="protocol_version_mismatch",
                )
            if not mcp_method or mcp_method != rpc.method:
                return await _audit_and_reply(
                    status_code=400,
                    payload=jsonrpc_error(
                        req_id,
                        code=JSONRPC_INVALID_REQUEST,
                        message="Mcp-Method header does not match JSON-RPC method",
                    ),
                    decision="deny",
                    reason="header_body_mismatch",
                )

            if rpc.method not in SUPPORTED_METHODS:
                return await _audit_and_reply(
                    status_code=200,
                    payload=jsonrpc_error(
                        req_id,
                        code=JSONRPC_METHOD_NOT_FOUND,
                        message=f"Method not supported: {rpc.method}",
                    ),
                    decision="deny",
                    reason="method_not_found",
                )

            # 4. Per-tenant distributed rate limit (fail-closed stricter fallback if Redis down)
            allowed, used_fallback = await rate_limiter.check_and_consume(tenant_id)
            if not allowed:
                reason = "rate_limit_fallback_exceeded" if used_fallback else "rate_limit_exceeded"
                return await _audit_and_reply(
                    status_code=429,
                    payload=jsonrpc_error(
                        req_id,
                        code=JSONRPC_RATE_LIMITED,
                        message="Rate limit exceeded for tenant",
                    ),
                    decision="deny",
                    reason=reason,
                )

            # 5. Dispatch stateless methods
            if rpc.method == "server/discover":
                discover_res = {
                    "serverInfo": {"name": "gdelt-intel-mcp", "version": "0.4.0"},
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "stateless": True,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False},
                        **(
                            {"extensions": {SKILLS_EXTENSION_ID: {}}}
                            if skill_catalog.skills
                            else {}
                        ),
                    },
                    "auth": {
                        "protectedResourceMetadata": "/.well-known/oauth-protected-resource",
                        "issuer": cfg.auth_issuer,
                        "audience": cfg.auth_audience_mcp,
                    },
                }
                return await _audit_and_reply(
                    status_code=200,
                    payload=jsonrpc_result(req_id, discover_res),
                    decision="allow",
                    reason="ok",
                    action="server_discover",
                )

            if rpc.method == "tools/list":
                return await _audit_and_reply(
                    status_code=200,
                    payload=jsonrpc_result(req_id, manifest),
                    decision="allow",
                    reason="ok",
                    action="tools_list",
                    headers={"Cache-Control": "public, max-age=300"},
                )

            if rpc.method == "skills/list":
                return await _audit_and_reply(
                    status_code=200,
                    payload=jsonrpc_result(req_id, {"skills": list(skill_catalog.skills)}),
                    decision="allow",
                    reason="ok",
                    action="skills_list",
                )

            if rpc.method == "skills/get":
                skill = skill_catalog.get(str(rpc.params.get("uri", "")))
                if skill is None:
                    return await _audit_and_reply(
                        status_code=200,
                        payload=jsonrpc_error(
                            req_id, code=JSONRPC_NOT_FOUND, message="Skill not found"
                        ),
                        decision="deny",
                        reason="skill_not_found",
                        action="skills_get",
                    )
                return await _audit_and_reply(
                    status_code=200,
                    payload=jsonrpc_result(req_id, {"skill": skill}),
                    decision="allow",
                    reason="ok",
                    action="skills_get",
                )

            # Skill files are static, tenant-independent guidance (like tools/list), so they need a
            # verified token but no resources:read scope; artifacts below keep their policy.
            skill_uri = rpc.params.get("uri")
            if rpc.method == "resources/read" and str(skill_uri).startswith("skill://"):
                skill_file = skill_catalog.read(str(skill_uri))
                if skill_file is None:
                    return await _audit_and_reply(
                        status_code=200,
                        payload=jsonrpc_error(
                            req_id, code=JSONRPC_NOT_FOUND, message="Skill resource not found"
                        ),
                        decision="deny",
                        reason="skill_not_found",
                        action="skill_read",
                    )
                return await _audit_and_reply(
                    status_code=200,
                    payload=jsonrpc_result(req_id, skill_file),
                    decision="allow",
                    reason="ok",
                    action="skill_read",
                )

            if rpc.method == "resources/read":
                try:
                    enforce_resource_policy(claims=claims)
                except PolicyViolation as exc:
                    return await _audit_and_reply(
                        status_code=exc.http_status,
                        payload=jsonrpc_error(req_id, code=exc.code, message=exc.message),
                        decision="deny",
                        reason=exc.reason,
                        action="resources_read",
                    )

                uri = rpc.params.get("uri")
                artifact_id = parse_artifact_uri(uri)
                if artifact_id is None:
                    return await _audit_and_reply(
                        status_code=200,
                        payload=jsonrpc_error(
                            req_id, code=JSONRPC_NOT_FOUND, message=ARTIFACT_UNAVAILABLE_MESSAGE
                        ),
                        decision="deny",
                        reason="artifact_unavailable",
                        action="resources_read",
                    )

                async with active_pools.reader.connection() as rconn:
                    artifact = await read_artifact(
                        rconn, artifact_id=artifact_id, auth_ctx=claims.auth_ctx
                    )
                if artifact is None:
                    return await _audit_and_reply(
                        status_code=200,
                        payload=jsonrpc_error(
                            req_id, code=JSONRPC_NOT_FOUND, message=ARTIFACT_UNAVAILABLE_MESSAGE
                        ),
                        decision="deny",
                        reason="artifact_unavailable",
                        action="resources_read",
                    )

                return await _audit_and_reply(
                    status_code=200,
                    payload=jsonrpc_result(req_id, artifact),
                    decision="allow",
                    reason="ok",
                    action="resources_read",
                )

            # 6. tools/call
            raw_name = rpc.params.get("name")
            if not isinstance(raw_name, str) or not mcp_name or mcp_name != raw_name:
                return await _audit_and_reply(
                    status_code=400,
                    payload=jsonrpc_error(
                        req_id,
                        code=JSONRPC_INVALID_REQUEST,
                        message="Mcp-Name header does not match params.name",
                    ),
                    decision="deny",
                    reason="header_body_mismatch",
                    action="tools_call",
                )
            tool_name = raw_name
            rpc_span.update_name(f"tools/call {tool_name}")
            rpc_span.set_attribute("gen_ai.tool.name", tool_name)

            try:
                enforce_tool_policy(tool_name=tool_name, claims=claims, settings=cfg)
            except PolicyViolation as exc:
                return await _audit_and_reply(
                    status_code=exc.http_status,
                    payload=jsonrpc_error(req_id, code=exc.code, message=exc.message),
                    decision="deny",
                    reason=exc.reason,
                    action="tools_call",
                )

            raw_arguments = rpc.params.get("arguments", {})
            if not isinstance(raw_arguments, dict):
                return await _audit_and_reply(
                    status_code=200,
                    payload=jsonrpc_error(
                        req_id, code=JSONRPC_INVALID_PARAMS, message="arguments must be an object"
                    ),
                    decision="deny",
                    reason="invalid_params",
                    action="tools_call",
                )

            try:
                parsed_input: Any = (
                    HybridSearchInput.model_validate(raw_arguments)
                    if tool_name == "hybrid_search"
                    else QueryEventMetricsInput.model_validate(raw_arguments)
                )
                enforce_argument_bounds(tool_name=tool_name, parsed_args=parsed_input, settings=cfg)
            except ValidationError as exc:
                return await _audit_and_reply(
                    status_code=200,
                    payload=jsonrpc_error(
                        req_id,
                        code=JSONRPC_INVALID_PARAMS,
                        message=(
                            exc.errors()[0]["msg"] if exc.errors() else "Invalid tool arguments"
                        ),
                    ),
                    decision="deny",
                    reason="schema_validation_failed",
                    action="tools_call",
                )
            except PolicyViolation as exc:
                return await _audit_and_reply(
                    status_code=exc.http_status,
                    payload=jsonrpc_error(req_id, code=exc.code, message=exc.message),
                    decision="deny",
                    reason=exc.reason,
                    action="tools_call",
                )

            if rpc.method == "tools/call" and cfg.kill_switch_disable_cache_and_tools:
                return await _audit_and_reply(
                    status_code=503,
                    payload=jsonrpc_error(
                        req_id,
                        code=-32053,
                        message="Service in incident containment mode (kill switch active)",
                    ),
                    decision="deny",
                    reason="kill_switch_active",
                    action="tools_call",
                )

            try:
                async with asyncio.timeout(cfg.mcp_tool_timeout_sec):
                    async with active_pools.reader.connection() as rconn:
                        if tool_executor_override is not None:
                            raw_result = await tool_executor_override(
                                rconn, tool_name, parsed_input, claims
                            )
                        elif tool_name == "hybrid_search":
                            raw_result = await execute_hybrid_search(
                                rconn,
                                params=parsed_input,
                                auth_ctx=claims.auth_ctx,
                                embedder=active_embedder,
                                reranker=reranker,
                                embed_column=active_embed_column,
                            )
                        else:
                            raw_result = await execute_query_event_metrics(
                                rconn,
                                params=parsed_input,
                                auth_ctx=claims.auth_ctx,
                            )
            except TimeoutError:
                return await _audit_and_reply(
                    status_code=504,
                    payload=jsonrpc_error(
                        req_id, code=JSONRPC_TIMEOUT, message="MCP tool execution timed out"
                    ),
                    decision="deny",
                    reason="timeout",
                    action="tools_call",
                )
            except Exception as exc:
                return await _audit_and_reply(
                    status_code=500,
                    payload=jsonrpc_error(req_id, code=JSONRPC_INTERNAL_ERROR, message=str(exc)),
                    decision="deny",
                    reason="execution_error",
                    action="tools_call",
                )

            async with active_pools.writer.connection() as wconn:
                final_payload, _size_bytes, offloaded = await maybe_offload_payload(
                    wconn,
                    payload=raw_result,
                    auth_ctx=claims.auth_ctx,
                    user_hash=user_hash,
                    max_bytes=cfg.harness_max_tool_bytes,
                )

            return await _audit_and_reply(
                status_code=200,
                payload=jsonrpc_result(req_id, final_payload),
                decision="allow",
                reason="ok",
                action="tools_call",
                offloaded=offloaded,
            )

    return app


def create_default_mcp_app() -> FastAPI:
    """ASGI factory entrypoint for `uvicorn gdelt_intel.mcp_server.app:create_default_mcp_app`."""
    return create_mcp_app()
