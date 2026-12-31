"""Gateway-side RFC 8693-style simplified token exchange (`api://` -> `mcp://`)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.tokens import AuthError, TokenVerifier, mint_token
from gdelt_intel.config import Settings

MCP_SUPPORTED_SCOPES: tuple[str, ...] = (
    "tools:hybrid_search",
    "tools:query_event_metrics",
    "tools:list_limits",
    "resources:read",
)
_SUPPORTED_SCOPE_SET = frozenset(MCP_SUPPORTED_SCOPES)


def exchange_api_to_mcp_token(
    *,
    api_token: str,
    requested_scopes: Sequence[str] | None = None,
    settings: Settings | None = None,
    api_verifier: TokenVerifier | None = None,
    ttl_sec: int | None = None,
    now: dt.datetime | None = None,
) -> tuple[str, RequestAuthContext, tuple[str, ...]]:
    """Verify an API-audience JWT and mint a short-lived, scope-narrowed MCP-audience JWT.

    Simplified in-process RFC 8693 pattern:
    - A production RFC 8693 Authorization Server handles client authentication
      (e.g. Client ID Metadata Documents / `private_key_jwt`), actor (`act`)
      delegation claims, and network token-endpoint negotiation over HTTPS.
    - Here the trusted gateway verifies the caller's verified `aud = api://gdelt-intel`
      token locally against the shared JWKS and mints an `aud = mcp://gdelt-intel`
      credential locked to `<= settings.mcp_token_ttl_sec` carrying the identical
      `tenant_id`, `role`, and `sub` plus the requested subset of supported MCP scopes.
    """
    cfg = settings or Settings()
    verifier = api_verifier or TokenVerifier(
        jwks_path=cfg.auth_jwks_path,
        expected_issuer=cfg.auth_issuer,
        expected_audience=cfg.auth_audience_api,
    )
    verified = verifier.verify_with_claims(api_token, max_ttl_sec=cfg.auth_token_ttl_sec)

    raw_requested = (
        list(requested_scopes) if requested_scopes is not None else list(MCP_SUPPORTED_SCOPES)
    )
    cleaned = [s.strip() for s in raw_requested if s.strip()]
    if not cleaned:
        raise AuthError("At least one MCP scope must be requested during token exchange")

    unknown = sorted(set(cleaned) - _SUPPORTED_SCOPE_SET)
    if unknown:
        raise AuthError(f"Unsupported MCP scope(s) requested: {', '.join(unknown)}")

    # If the incoming API token carries an explicit scope allowlist covering MCP scopes,
    # prevent privilege escalation beyond those granted scopes.
    if verified.scopes:
        mcp_claims = verified.scopes & _SUPPORTED_SCOPE_SET
        if mcp_claims and not set(cleaned).issubset(verified.scopes):
            raise AuthError("Requested MCP scope exceeds API token grants")

    effective_scopes = tuple(dict.fromkeys(cleaned))
    requested_ttl = ttl_sec if ttl_sec is not None else cfg.mcp_token_ttl_sec
    if requested_ttl <= 0 or requested_ttl > cfg.mcp_token_ttl_sec:
        raise AuthError(f"MCP token TTL must be in [1, {cfg.mcp_token_ttl_sec}] seconds")

    mcp_jwt = mint_token(
        tenant_id=verified.auth_ctx.tenant_id,
        role=verified.auth_ctx.role,
        user_id=verified.auth_ctx.user_id,
        audience=cfg.auth_audience_mcp,
        issuer=cfg.auth_issuer,
        private_key_path=cfg.auth_private_key_path,
        jwks_path=cfg.auth_jwks_path,
        ttl_sec=requested_ttl,
        scopes=list(effective_scopes),
        now=now,
    )
    return mcp_jwt, verified.auth_ctx, effective_scopes
