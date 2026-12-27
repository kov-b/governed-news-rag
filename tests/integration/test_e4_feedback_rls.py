"""Integration test verifying PostgreSQL RLS isolation on feedback, triage, and tenant dashboard."""

from __future__ import annotations

import psycopg
import pytest
from httpx import ASGITransport, AsyncClient
from onboarding.feedback_triage import rows_to_regression_cases, triage_feedback_item

from gdelt_intel.api.main import create_app
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.db.rls import tenant_tx


@pytest.mark.integration
@pytest.mark.asyncio
async def test_feedback_rls_isolation_triage_and_dashboard() -> None:
    cfg = Settings()
    ensure_keypair(cfg.auth_private_key_path, cfg.auth_jwks_path)
    app = create_app(cfg)

    created_ids: list[str] = []
    try:
        async with app.router.lifespan_context(app):
            acme_tok = mint_token(
                tenant_id="acme_corp",
                role="analyst",
                user_id="e4-acme-user",
                audience=cfg.auth_audience_api,
                issuer=cfg.auth_issuer,
                private_key_path=cfg.auth_private_key_path,
                jwks_path=cfg.auth_jwks_path,
            )
            acme_admin_tok = mint_token(
                tenant_id="acme_corp",
                role="restricted",
                user_id="e4-acme-admin",
                audience=cfg.auth_audience_api,
                issuer=cfg.auth_issuer,
                private_key_path=cfg.auth_private_key_path,
                jwks_path=cfg.auth_jwks_path,
                admin=True,
            )
            beta_tok = mint_token(
                tenant_id="beta_bank",
                role="restricted",
                user_id="e4-beta-admin",
                audience=cfg.auth_audience_api,
                issuer=cfg.auth_issuer,
                private_key_path=cfg.auth_private_key_path,
                jwks_path=cfg.auth_jwks_path,
                admin=True,
            )

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                post_res = await client.post(
                    "/feedback",
                    headers={"Authorization": f"Bearer {acme_tok}"},
                    json={
                        "run_id": "run_e4_test_001",
                        "thread_id": "thread_e4_test_001",
                        "question": "What is the Acme supplier grace window?",
                        "answer_excerpt": "Missed citation excerpt.",
                        "rating": "down",
                        "reason_category": "missing_citation",
                        "comment": "Citation missing on clause 4.",
                    },
                )
                assert post_res.status_code == 201, post_res.text
                fb_id = post_res.json()["feedback_id"]
                created_ids.append(fb_id)

                acme_list = await client.get(
                    "/feedback",
                    headers={"Authorization": f"Bearer {acme_tok}"},
                )
                assert acme_list.status_code == 200
                assert any(row["feedback_id"] == fb_id for row in acme_list.json())

                # Strict RLS isolation: beta_bank sees 0 acme_corp feedback rows
                beta_list = await client.get(
                    "/feedback",
                    headers={"Authorization": f"Bearer {beta_tok}"},
                )
                assert beta_list.status_code == 200
                assert all(row["feedback_id"] != fb_id for row in beta_list.json())

                # Nor does a colleague with fewer rights: a question can say as much as a document
                def of(role: str) -> dict[str, str]:
                    token = mint_token(
                        tenant_id="acme_corp",
                        role=role,  # type: ignore[arg-type]
                        user_id=f"e4-acme-{role}",
                        audience=cfg.auth_audience_api,
                        issuer=cfg.auth_issuer,
                        private_key_path=cfg.auth_private_key_path,
                        jwks_path=cfg.auth_jwks_path,
                    )
                    return {"Authorization": f"Bearer {token}"}

                for role, sees in (("public", False), ("analyst", True), ("restricted", True)):
                    seen = await client.get("/feedback", headers=of(role))
                    assert any(row["feedback_id"] == fb_id for row in seen.json()) is sees, role
                # and the database says so by itself, when a query forgets the rule
                colleague = RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u")
                async with (
                    app.state.db_pools.reader.connection() as rconn,
                    tenant_tx(rconn, colleague) as tx,
                    tx.cursor() as cur,
                ):
                    await cur.execute("SELECT count(*) FROM feedback WHERE role <> 'public'")
                    assert (await cur.fetchone())[0] == 0

                # What the company has is counted. The summary said 0 documents for everybody.
                summary = await client.get(
                    "/admin/tenants/acme_corp/onboarding-summary",
                    headers={"Authorization": f"Bearer {acme_admin_tok}"},
                )
                assert summary.status_code == 200, summary.text
                assert sum(summary.json()["documents_by_role"].values()) > 0
                assert summary.json()["total_chunks"] > 0

                # Triage into accepted_regression via onboarding triage helper
                async with app.state.db_pools.writer.connection() as wconn:
                    triaged = await triage_feedback_item(
                        wconn,
                        feedback_id=fb_id,
                        triage_status="accepted_regression",
                        triaged_by="automated_integration_test",
                        triage_notes="Verified regression case.",
                    )
                assert triaged is not None
                assert triaged["triage_status"] == "accepted_regression"
                cases = rows_to_regression_cases([triaged])
                assert cases[0]["expected_behavior"] == "must_attach_valid_chunk_citations"

                dash = await client.get(
                    "/admin/tenants/acme_corp/dashboard",
                    headers={"Authorization": f"Bearer {acme_admin_tok}"},
                )
                assert dash.status_code == 200
                dash_json = dash.json()
                assert dash_json["feedback_total"] >= 1
                assert dash_json["accepted_regressions"] >= 1

                # Cross-tenant dashboard request is forbidden
                forbidden = await client.get(
                    "/admin/tenants/acme_corp/dashboard",
                    headers={"Authorization": f"Bearer {beta_tok}"},
                )
                assert forbidden.status_code == 403
    finally:
        if created_ids:
            async with await psycopg.AsyncConnection.connect(
                cfg.database_url_maint.get_secret_value()
            ) as mconn:
                async with mconn.transaction():
                    async with mconn.cursor() as cur:
                        for fid in created_ids:
                            await cur.execute(
                                "DELETE FROM feedback WHERE feedback_id = %s::uuid", (fid,)
                            )
