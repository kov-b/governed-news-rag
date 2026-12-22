"""Unit tests for PII scanning, key rotation, admin claims, kill switch, and audit hashing."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import redis.asyncio as aioredis

from gdelt_intel.auth.tokens import AuthError, TokenVerifier, ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.governance.audit_chain import compute_audit_row_hash
from gdelt_intel.governance.key_rotation import retire_signing_keys, rotate_signing_key
from gdelt_intel.governance.pii import redact_pii, scan_pii


@pytest.mark.unit
def test_pii_scan_and_redaction_without_date_false_positives() -> None:
    sample = (
        "Briefing dated 2026-12-08 for Hamburg hub. "
        "Contact analyst@example.com or +49 30 9018 2010 "
        "regarding settlement IBAN DE89370400440532013000."
    )
    findings = scan_pii(sample)
    kinds = [f.kind for f in findings]
    assert kinds == ["email", "phone", "iban"]

    redacted, remapped = redact_pii(sample)
    assert len(remapped) == 3
    assert "2026-12-08" in redacted
    assert "analyst@example.com" not in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_IBAN]" in redacted


@pytest.mark.unit
def test_key_rotation_overlap_and_retirement(tmp_path: Path) -> None:
    priv = tmp_path / "signing_key.pem"
    jwks = tmp_path / "jwks.json"
    cfg = Settings(_env_file=None, auth_private_key_path=priv, auth_jwks_path=jwks)

    kid_v1 = ensure_keypair(priv, jwks)
    tok_v1 = mint_token(
        tenant_id="acme_corp",
        role="restricted",
        user_id="admin-1",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=priv,
        jwks_path=jwks,
        admin=True,
    )

    kid_v2 = rotate_signing_key(priv, jwks)
    assert kid_v2 != kid_v1
    tok_v2 = mint_token(
        tenant_id="acme_corp",
        role="restricted",
        user_id="admin-1",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=priv,
        jwks_path=jwks,
        admin=True,
    )

    jwks_data = json.loads(jwks.read_text(encoding="utf-8"))
    assert [k["kid"] for k in jwks_data["keys"]] == [kid_v2, kid_v1]

    # Overlap grace period: BOTH old and new tokens verify and keep admin claim.
    verifier = TokenVerifier(
        jwks_path=jwks,
        expected_issuer=cfg.auth_issuer,
        expected_audience=cfg.auth_audience_api,
    )
    c1 = verifier.verify_with_claims(tok_v1)
    c2 = verifier.verify_with_claims(tok_v2)
    assert c1.is_admin is True and c2.is_admin is True

    # Retire old key: new token still passes, old token now rejected.
    removed = retire_signing_keys(jwks, keep_kid=kid_v2)
    assert removed == [kid_v1]
    verifier.reload_jwks()
    assert verifier.verify(tok_v2).tenant_id == "acme_corp"
    with pytest.raises(AuthError, match="Unknown JWT kid"):
        verifier.verify_with_claims(tok_v1)

    with pytest.raises(ValueError, match="refusing to empty"):
        retire_signing_keys(jwks, keep_kid="nonexistent")


@pytest.mark.unit
def test_compute_audit_row_hash_detects_single_field_mutation() -> None:
    ts = dt.datetime(2026, 12, 13, 1, 2, 3, 456789, tzinfo=dt.UTC)
    prev = "a" * 64
    h1 = compute_audit_row_hash(
        row_id=42,
        ts=ts,
        trace_id="tr-1",
        tenant_id="acme_corp",
        role="analyst",
        user_hash="b" * 64,
        actor="mcp_server",
        action="tools_call",
        method="tools/call",
        tool="hybrid_search",
        args_sha256="c" * 64,
        decision="allow",
        reason="ok",
        latency_ms=12.34,
        result_bytes=512,
        offloaded=False,
        prev_hash=prev,
    )
    h2 = compute_audit_row_hash(
        row_id=42,
        ts=ts,
        trace_id="tr-1",
        tenant_id="acme_corp",
        role="analyst",
        user_hash="b" * 64,
        actor="mcp_server",
        action="tools_call",
        method="tools/call",
        tool="hybrid_search",
        args_sha256="c" * 64,
        decision="deny",
        reason="ok",
        latency_ms=12.34,
        result_bytes=512,
        offloaded=False,
        prev_hash=prev,
    )
    assert len(h1) == 64
    assert h1 != h2


@pytest.mark.unit
async def test_incident_kill_switch_blocks_api_queries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gdelt_intel.api.main import create_app

    class _NoopRedis:
        async def ping(self) -> bool:
            return True

        async def aclose(self) -> None:
            return None

    class _DummyEmbedder:
        model_name = "dummy"
        dim = 384

        def get_tokenizer(self) -> Any:
            raise NotImplementedError

        async def embed_texts(self, texts: list[str]) -> list[list[float]]:
            return [[1.0] + [0.0] * 383 for _ in texts]

    monkeypatch.setattr(aioredis, "from_url", lambda *_args, **_kwargs: _NoopRedis(), raising=True)
    priv = tmp_path / "k.pem"
    jwks = tmp_path / "j.json"
    cfg = Settings(
        _env_file=None,
        app_env="ci",
        auth_private_key_path=priv,
        auth_jwks_path=jwks,
        kill_switch_disable_cache_and_tools=True,
    )
    ensure_keypair(priv, jwks)
    tok = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="u-ks",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=priv,
        jwks_path=jwks,
    )
    app = create_app(cfg, embedder=_DummyEmbedder())
    async with app.router.lifespan_context(app):
        assert app.state.semantic_cache is None
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://api.test"
        ) as client:
            res = await client.post(
                "/query",
                headers={"Authorization": f"Bearer {tok}"},
                json={"question": "Germany ports"},
            )
            assert res.status_code == 503
            assert "containment" in res.json()["detail"].lower()


@pytest.mark.unit
async def test_checkpointed_multiturn_abstention_does_not_leak_prior_answer(
    tmp_path: Path,
) -> None:
    """Turn 2 abstention on the same thread_id must not leak Turn 1's cited answer."""
    import re

    from langgraph.checkpoint.memory import MemorySaver

    from gdelt_intel.agent.graph import build_agent_graph
    from gdelt_intel.agent.state import AgentDeps, CitationResponse, CitedSentence, Intent
    from gdelt_intel.auth.context import RequestAuthContext
    from gdelt_intel.llm.base import LLMUsage

    chunk_id = "f0e70f59-4a3d-5056-8e5d-af0d9c3b3603"
    doc_id = "25c4f705-7376-5131-824b-7d46302c66b2"
    doc_re = re.compile(r'<untrusted_document\s+id="([^"]+)"')

    class _StubMCP:
        def __init__(self) -> None:
            self.return_items = True

        async def call_tool(
            self,
            name: str,
            arguments: dict[str, Any],
            *,
            verify_lock: bool = True,
            resolve_offload: bool = False,
        ) -> dict[str, Any]:
            del arguments, verify_lock, resolve_offload
            if name == "hybrid_search" and self.return_items:
                return {
                    "items": [
                        {
                            "source_id": chunk_id,
                            "doc_id": doc_id,
                            "tenant_id": "acme_corp",
                            "access_role": "restricted",
                            "source_type": "tenant_doc",
                            "source_uri": f"tenant://acme_corp/{doc_id}",
                            "title": "Kiel Cobalt Reserve Protocol",
                            "snippet": "Kiel cobalt reserve limit is 915 tons.",
                            "score": 0.92,
                            "rerank_score": 2.0,
                        }
                    ],
                    "returned_count": 1,
                }
            return {"items": [], "returned_count": 0}

    class _StubLLM:
        model_name = "stub-multiturn"

        async def generate_structured(
            self,
            *,
            prompt: str,
            schema: Any,
            system_instruction: str | None = None,
            temperature: float | None = None,
            max_output_tokens: int | None = None,
        ) -> tuple[Any, LLMUsage]:
            del system_instruction, temperature, max_output_tokens
            usage = LLMUsage(model=self.model_name, input_tokens=10, output_tokens=5)
            if schema is Intent:
                return Intent(task="lookup", query_rewrite="Kiel cobalt reserve limit"), usage
            if schema is CitationResponse:
                cids = doc_re.findall(prompt)
                return (
                    CitationResponse(
                        sentences=[
                            CitedSentence(
                                text="Kiel cobalt reserve limit is 915 tons.",
                                source_ids=[cids[0]] if cids else [],
                            )
                        ],
                        abstained=not bool(cids),
                        abstain_reason=None if cids else "no_docs",
                    ),
                    usage,
                )
            raise ValueError(f"Unsupported schema {schema}")

    cfg = Settings(
        _env_file=None,
        app_env="ci",
        auth_private_key_path=tmp_path / "k.pem",
        auth_jwks_path=tmp_path / "j.json",
    )
    mcp = _StubMCP()
    deps = AgentDeps(
        auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="restricted", user_id="u-mt"),
        mcp_client=mcp,
        llm_client=_StubLLM(),
        settings=cfg,
    )
    graph = build_agent_graph(checkpointer=MemorySaver())
    thread_id = "acme_corp:u1:shared"

    turn1 = await graph.ainvoke(
        {
            "thread_id": thread_id,
            "run_id": "run-1",
            "question": "What is the Kiel cobalt reserve limit?",
            "history_summary": {},
            "recent_turns": [{"role": "user", "content": "What is the Kiel cobalt reserve limit?"}],
        },
        config={"configurable": {"thread_id": thread_id, "deps": deps}},
    )
    assert turn1["abstained"] is False
    assert [c["chunk_id"] for c in turn1["answer"]["citations"]] == [chunk_id]

    mcp.return_items = False
    turn2 = await graph.ainvoke(
        {
            "thread_id": thread_id,
            "run_id": "run-2",
            "question": "What is the Kiel cobalt reserve limit?",
            "history_summary": dict(turn1.get("history_summary") or {}),
            "recent_turns": [
                *(turn1.get("recent_turns") or []),
                {"role": "user", "content": "What is the Kiel cobalt reserve limit?"},
            ],
        },
        config={"configurable": {"thread_id": thread_id, "deps": deps}},
    )
    assert turn2["abstained"] is True
    assert turn2["answer"]["citations"] == []
    assert turn2["answer"]["sentences"] == []
    assert chunk_id not in turn2["answer"]["rendered_text"]


@pytest.mark.unit
async def test_enforce_storage_budget_alarms_and_prunes_oldest_gdelt_only() -> None:
    from gdelt_intel.governance.retention import enforce_storage_budget

    executed: list[str] = []

    class _FakeCursor:
        def __init__(self, state: dict[str, Any]) -> None:
            self.state = state
            self.rowcount = 0
            self._rows: list[tuple[Any, ...]] = []

        async def __aenter__(self) -> _FakeCursor:
            return self

        async def __aexit__(self, *_args: Any) -> None:
            return None

        async def execute(self, sql: str, params: Any = None) -> None:
            del params
            norm = " ".join(sql.split())
            executed.append(norm)
            self._rows = []
            self.rowcount = 0
            if "pg_database_size" in norm:
                self._rows = [(int(self.state["db_mb"] * 1024 * 1024),)]
            elif "FROM documents WHERE source_type = 'gdelt_event'" in norm and "LIMIT" in norm:
                batch = self.state["old_ids"][:2]
                self.state["old_ids"] = self.state["old_ids"][2:]
                self._rows = [(i,) for i in batch]
            elif "FROM documents WHERE source_type = 'gdelt_event'" in norm:
                self._rows = []
            elif "DELETE FROM chunks WHERE doc_id = ANY" in norm:
                self.rowcount = 2
            elif "DELETE FROM documents WHERE doc_id = ANY" in norm:
                self.rowcount = 2
                self.state["db_mb"] = max(600.0, self.state["db_mb"] - 150.0)
            elif "SELECT COUNT(*)" in norm:
                self._rows = [(0,)]

        async def fetchone(self) -> tuple[Any, ...] | None:
            return self._rows[0] if self._rows else None

        async def fetchall(self) -> list[tuple[Any, ...]]:
            return list(self._rows)

    class _FakeTx:
        async def __aenter__(self) -> _FakeTx:
            return self

        async def __aexit__(self, *_args: Any) -> None:
            return None

    class _FakeConn:
        def __init__(self, state: dict[str, Any]) -> None:
            self.state = state

        def cursor(self) -> _FakeCursor:
            return _FakeCursor(self.state)

        def transaction(self) -> _FakeTx:
            return _FakeTx()

    under = _FakeConn({"db_mb": 500.0, "old_ids": ["d1"]})
    res_under = await enforce_storage_budget(under, limit_mb=1024, alarm_pct=80.0)  # type: ignore[arg-type]
    assert res_under["alarm_triggered"] is False
    assert res_under["pruned_docs"] == 0

    over = _FakeConn({"db_mb": 900.0, "old_ids": ["d1", "d2", "d3", "d4"]})
    res_over = await enforce_storage_budget(
        over,  # type: ignore[arg-type]
        limit_mb=1024,
        alarm_pct=80.0,
        target_pct=70.0,
        batch_size=2,
    )
    assert res_over["alarm_triggered"] is True
    assert res_over["pruned_docs"] == 4
    assert res_over["pruned_chunks"] == 4
    assert res_over["used_mb_after"] <= 716.8
    assert res_over["events_preserved"] is True
    assert res_over["tenant_docs_preserved"] is True
    assert not any("tenant_doc" in sql for sql in executed)
