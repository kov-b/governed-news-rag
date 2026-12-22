"""Shared FastAPI bearer token extraction and auth-context dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Header, HTTPException, Request, status

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.tokens import AuthError, TokenVerifier
from gdelt_intel.config import Settings
from gdelt_intel.observability.metrics import record_rbac_denial


def extract_raw_bearer(authorization: str | None) -> str:
    """Extract raw Bearer token string from Authorization header or raise 401."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return authorization.removeprefix("Bearer ").strip()


def get_auth_context(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> RequestAuthContext:
    """Extract and verify the Bearer JWT exclusively from the Authorization header (S1)."""
    token = extract_raw_bearer(authorization)
    verifier: TokenVerifier = request.app.state.token_verifier
    try:
        ctx = verifier.verify(token)
    except AuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    app_cfg: Settings | None = getattr(request.app.state, "settings", None)
    if (
        app_cfg is not None
        and app_cfg.demo_identities_only
        and ctx.tenant_id not in app_cfg.allowed_demo_tenants
    ):
        record_rbac_denial("demo_tenant")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant is not enabled in public demo mode.",
        )
    return ctx
