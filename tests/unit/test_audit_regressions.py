"""One test per audit finding (docs/AUDIT.md) that can be checked without a database.

Each test was written before its fix and failed until the fix landed. The names carry the number of
the finding, so `test_aud_n8_...` belongs to finding N8. They stay so the same bug can't return.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import inspect
import json
import re
import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest
from opentelemetry import metrics as otel_metrics
from opentelemetry.sdk.metrics import MeterProvider
from pydantic import ValidationError

from gdelt_intel.agent.checkpoint import assert_thread_tenant, make_thread_id
from gdelt_intel.agent.graph import build_agent_graph
from gdelt_intel.agent.state import AgentDeps, AgentState
from gdelt_intel.agent.steps.rank import rerank_and_compact_node
from gdelt_intel.api import main as api_main
from gdelt_intel.api.agui_stream import stream_agent_run
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.tokens import TokenVerifier, ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.mcp_server import app as mcp_app_mod
from gdelt_intel.mcp_server.tools import (
    MCP_PROTOCOL_VERSION,
    HybridSearchInput,
    HybridSearchItem,
    build_tool_manifest,
    execute_hybrid_search,
)
from gdelt_intel.observability.metrics import METRICS_REGISTRY
from gdelt_intel.observability.telemetry import configure_telemetry
from gdelt_intel.retrieval.budget import ContextBudgetPacker
from gdelt_intel.retrieval.dense import RetrievedChunk

REPO_ROOT = Path(__file__).resolve().parents[2]


class _CountingReranker:
    """Deterministic test reranker that boosts chunks matching priority markers."""

    def __init__(self, priority_prefix: str = "h2_") -> None:
        self.calls = 0
        self.priority_prefix = priority_prefix

    async def rerank(
        self,
        *,
        query: str,
        chunks: Iterable[RetrievedChunk],
        top_k: int,
    ) -> tuple[list[RetrievedChunk], float]:
        del query
        self.calls += 1
        scored: list[RetrievedChunk] = []
        for ch in chunks:
            score = 10.0 if self.priority_prefix in ch.text else 0.1
            scored.append(ch.model_copy(update={"rerank_score": score}))
        scored.sort(key=lambda c: -(c.rerank_score or 0.0))
        return scored[:top_k], 1.0


@pytest.mark.unit
def test_aud_a1_same_tenant_other_user_thread_resume_rejected() -> None:
    user_a_hash = hashlib.sha256(b"alice").hexdigest()[:16]
    thread_id = make_thread_id("acme_corp", user_a_hash, "conv-a1")
    user_b_ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="bob")
    with pytest.raises(PermissionError):
        assert_thread_tenant(thread_id, user_b_ctx)


@pytest.mark.unit
def test_aud_a2_hybrid_search_item_exposes_acl_metadata() -> None:
    fields = set(HybridSearchItem.model_fields)
    assert {"tenant_id", "access_role", "source_uri"}.issubset(fields)


@pytest.mark.unit
async def test_aud_a4_multihop_preserves_hop2_candidates_beyond_index_12(
    tmp_path: Path,
) -> None:
    cfg = Settings(fastembed_cache_dir=tmp_path / "no_tok")
    auth_ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-a4")
    reranker = _CountingReranker(priority_prefix="HOP2_TARGET")
    deps = AgentDeps(
        auth_ctx=auth_ctx,
        mcp_client=object(),
        settings=cfg,
        llm_client=object(),
        reranker=reranker,
    )
    retrieved: list[dict[str, Any]] = []
    for idx in range(14):
        cid = str(uuid.UUID(int=100 + idx))
        deps.text_cache[cid] = f"HOP1 filler passage {idx}"
        retrieved.append(
            {
                "chunk_id": cid,
                "doc_id": str(uuid.UUID(int=200 + idx)),
                "score": 0.9 - idx * 0.01,
                "tenant_id": "acme_corp",
                "access_role": "analyst",
                "source_type": "tenant_doc",
                "source_uri": f"doc://hop1/{idx}",
                "title": f"Hop 1 {idx}",
                "sub_query": "hop1",
            }
        )
    for idx in range(2):
        cid = str(uuid.UUID(int=300 + idx))
        deps.text_cache[cid] = f"HOP2_TARGET crucial policy fact {idx}"
        retrieved.append(
            {
                "chunk_id": cid,
                "doc_id": str(uuid.UUID(int=400 + idx)),
                "score": 0.5,
                "tenant_id": "acme_corp",
                "access_role": "analyst",
                "source_type": "tenant_doc",
                "source_uri": f"doc://hop2/{idx}",
                "title": f"Hop 2 {idx}",
                "sub_query": "hop2",
            }
        )

    state: AgentState = {
        "question": "Compare hop1 event with hop2 policy",
        "intent": {"task": "compare", "sub_queries": ["hop1", "hop2"]},
        "retrieved": retrieved,
        "flags": {},
        "budgets": {},
    }
    out = await rerank_and_compact_node(state, {"configurable": {"deps": deps}})
    kept_uris = {str(it.get("source_uri", "")) for it in out["retrieved"]}
    assert any(uri.startswith("doc://hop2/") for uri in kept_uris)


@pytest.mark.unit
def test_aud_a9_production_apps_load_reranker_by_default() -> None:
    mcp_src = inspect.getsource(mcp_app_mod.create_mcp_app)
    api_src = inspect.getsource(api_main.create_app)
    assert "CrossEncoderReranker" in mcp_src or "CrossEncoderReranker" in api_src


@pytest.mark.unit
def test_aud_n1_no_hardcoded_dec_2026_date_literals_in_src() -> None:
    src_dir = REPO_ROOT / "src" / "gdelt_intel"
    offenders: list[str] = []
    pat = re.compile(r"2026-12-0\d|date\(\s*2026\s*,\s*12\s*,")
    for py_file in sorted(src_dir.rglob("*.py")):
        txt = py_file.read_text(encoding="utf-8")
        if pat.search(txt):
            offenders.append(str(py_file.relative_to(REPO_ROOT)))
    assert offenders == []


@pytest.mark.unit
def test_aud_n8_cache_lookup_precedes_llm_parse_intent() -> None:
    graph = build_agent_graph()
    edges = {(e.source, e.target) for e in graph.get_graph().edges}
    assert ("parse_intent", "cache_lookup") not in edges
    assert ("input_guard", "cache_lookup") in edges


@pytest.mark.unit
async def test_aud_n11_single_rerank_locus_no_double_rerank(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    auth_ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-n11")
    cid = uuid.UUID(int=901)
    did = uuid.UUID(int=902)
    chunk = RetrievedChunk(
        chunk_id=cid,
        doc_id=did,
        tenant_id="acme_corp",
        access_role="analyst",
        source_type="tenant_doc",
        source_uri="doc://n11",
        title="Double rerank test",
        text="Spain maritime briefing paragraph.",
        event_date=dt.date(2026, 12, 8),
        country_iso2="ES",
        cosine_similarity=0.8,
        rrf_score=0.03,
    )

    async def _fake_hybrid_retrieve(
        *args: Any, **kwargs: Any
    ) -> tuple[list[RetrievedChunk], dict[str, Any]]:
        del args, kwargs
        return [chunk], {}

    monkeypatch.setattr("gdelt_intel.mcp_server.tools.hybrid_retrieve", _fake_hybrid_retrieve)
    reranker = _CountingReranker(priority_prefix="Spain")
    out = await execute_hybrid_search(
        MagicMock(),
        params=HybridSearchInput(query="Spain maritime", top_k=5),
        auth_ctx=auth_ctx,
        embedder=object(),  # type: ignore[arg-type]
    )

    cfg = Settings(fastembed_cache_dir=tmp_path / "no_tok")
    deps = AgentDeps(
        auth_ctx=auth_ctx,
        mcp_client=object(),
        settings=cfg,
        llm_client=object(),
        reranker=reranker,
    )
    item = out["items"][0]
    deps.text_cache[str(cid)] = item["snippet"]
    state: AgentState = {
        "question": "Spain maritime",
        "intent": {"task": "lookup"},
        "retrieved": [
            {
                "chunk_id": item["source_id"],
                "doc_id": item["doc_id"],
                "score": item["score"],
                "tenant_id": "acme_corp",
                "access_role": "analyst",
                "source_type": item["source_type"],
            }
        ],
        "flags": {},
        "budgets": {},
    }
    await rerank_and_compact_node(state, {"configurable": {"deps": deps}})
    assert reranker.calls == 1


@pytest.mark.unit
def test_aud_n12_hybrid_search_top_k_capped_at_mcp_max_top_k() -> None:
    max_k = Settings().mcp_max_top_k
    with pytest.raises(ValidationError):
        HybridSearchInput(query="shipping delays", top_k=max_k + 1)


@pytest.mark.unit
def test_aud_n14_token_verifier_hot_reloads_jwks_on_unknown_kid(tmp_path: Path) -> None:
    priv1 = tmp_path / "k1.pem"
    jwks_path = tmp_path / "jwks.json"
    ensure_keypair(priv1, jwks_path)

    cfg = Settings(auth_private_key_path=priv1, auth_jwks_path=jwks_path)
    verifier = TokenVerifier(
        jwks_path=jwks_path,
        expected_issuer=cfg.auth_issuer,
        expected_audience=cfg.auth_audience_api,
    )

    # Rotate keypair to a brand-new kid on disk without recreating TokenVerifier
    priv2 = tmp_path / "k2.pem"
    tok2 = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="alice",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=priv2,
        jwks_path=jwks_path,
    )
    claims = verifier.verify_with_claims(tok2)
    assert claims.auth_ctx.user_id == "alice"


@pytest.mark.unit
async def test_aud_n16_internal_error_text_not_leaked_to_clients() -> None:
    req = MagicMock()

    async def _not_disc() -> bool:
        return False

    req.is_disconnected = _not_disc

    async def _boom(_sink: Any) -> AgentState:
        raise RuntimeError("FATAL: relation internal_secret_tbl does not exist")

    chunks = [
        chunk
        async for chunk in stream_agent_run(
            request=req,
            thread_id="t-1",
            run_id="r-1",
            run_coro_factory=_boom,
            release_slot=lambda: None,
        )
    ]
    joined = "".join(chunks)
    assert "internal_secret_tbl" not in joined


@pytest.mark.unit
def test_aud_n20_api_compiles_graph_once_with_shared_checkpointer() -> None:
    src = inspect.getsource(api_main.create_app)
    run_agent_idx = src.find("async def _run_agent")
    assert run_agent_idx != -1
    run_agent_body = src[run_agent_idx:]
    assert "build_agent_graph(" not in run_agent_body


@pytest.mark.unit
async def test_aud_n21_mcp_client_caches_tools_list_within_ttl() -> None:
    tools_list_calls = 0
    manifest = build_tool_manifest(("hybrid_search", "query_event_metrics"))

    def _handler(request: httpx.Request) -> httpx.Response:
        nonlocal tools_list_calls
        body = json.loads(request.content.decode("utf-8"))
        method = body.get("method")
        if method == "tools/list":
            tools_list_calls += 1
            return httpx.Response(
                200, json={"jsonrpc": "2.0", "id": body["id"], "result": manifest}
            )
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": body["id"],
                "result": {"structuredContent": {"items": [], "returned_count": 0}},
            },
        )

    transport = httpx.MockTransport(_handler)
    async with httpx.AsyncClient(transport=transport, base_url="http://mcp.test") as http_client:
        client = MCPClient(
            bearer_token="tok",
            base_url="http://mcp.test",
            client=http_client,
        )
        await client.call_tool("hybrid_search", {"query": "q1"})
        await client.call_tool("hybrid_search", {"query": "q2"})
    assert tools_list_calls == 1


@pytest.mark.unit
def test_aud_n22_budget_tokenizer_not_rglobbed_per_call(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cache_dir = tmp_path / "tok_cache"
    cache_dir.mkdir()
    rglob_calls = 0
    orig_rglob = Path.rglob

    def _counting_rglob(self: Path, pattern: str) -> Any:
        nonlocal rglob_calls
        if pattern == "tokenizer.json":
            rglob_calls += 1
        return orig_rglob(self, pattern)

    monkeypatch.setattr(Path, "rglob", _counting_rglob)
    ContextBudgetPacker(max_tokens=1000, tokenizer_cache_dir=cache_dir)
    ContextBudgetPacker(max_tokens=1000, tokenizer_cache_dir=cache_dir)
    assert rglob_calls <= 1


@pytest.mark.unit
def test_aud_n23_otel_meter_provider_configured_not_noop() -> None:
    configure_telemetry(Settings(), auto_instrument_libs=False)
    assert isinstance(otel_metrics.get_meter_provider(), MeterProvider)


@pytest.mark.unit
async def test_aud_n24_mcp_insufficient_scope_increments_rbac_counter(tmp_path: Path) -> None:
    priv_path = tmp_path / "key.pem"
    jwks_path = tmp_path / "jwks.json"
    cfg = Settings(
        auth_private_key_path=priv_path,
        auth_jwks_path=jwks_path,
        mcp_rate_limit_per_min=120,
    )
    tok = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="alice",
        audience=cfg.auth_audience_mcp,
        issuer=cfg.auth_issuer,
        private_key_path=priv_path,
        jwks_path=jwks_path,
        ttl_sec=180,
        scopes=["tools:query_event_metrics"],
    )

    class _FakeCursor:
        async def __aenter__(self) -> _FakeCursor:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def execute(self, *args: Any, **kwargs: Any) -> None:
            return None

    class _FakeConn:
        def transaction(self) -> _FakeConn:
            return self

        async def __aenter__(self) -> _FakeConn:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        def cursor(self) -> _FakeCursor:
            return _FakeCursor()

    class _FakePool:
        def connection(self) -> _FakeConn:
            return _FakeConn()

    class _FakePools:
        reader = _FakePool()
        writer = _FakePool()

    class _FakeRedis:
        async def eval(self, *args: Any, **kwargs: Any) -> list[int]:
            return [1, 60]

        async def aclose(self) -> None:
            return None

    class _FakeEmbedder:
        model_name = "fake"
        dim = 384

    app = mcp_app_mod.create_mcp_app(
        settings=cfg,
        pools=_FakePools(),  # type: ignore[arg-type]
        redis_client=_FakeRedis(),  # type: ignore[arg-type]
        embedder=_FakeEmbedder(),  # type: ignore[arg-type]
    )

    before = METRICS_REGISTRY.get_sample_value("gdelt_rbac_denials_total", {"source": "mcp"}) or 0.0
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://mcp.local"
    ) as client:
        resp = await client.post(
            "/mcp",
            headers={
                "Authorization": f"Bearer {tok}",
                "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
                "Mcp-Method": "tools/call",
                "Mcp-Name": "hybrid_search",
                "Accept": "application/json",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "hybrid_search", "arguments": {"query": "test"}},
            },
        )
    assert resp.status_code == 403
    after = METRICS_REGISTRY.get_sample_value("gdelt_rbac_denials_total", {"source": "mcp"}) or 0.0
    assert after == before + 1.0
