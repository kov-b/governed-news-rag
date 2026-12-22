"""Auth package for ES256 JWT verification and immutable request context."""

from gdelt_intel.auth.context import (
    RequestAuthContext,
    Role,
    allowed_roles,
    compute_owner_user_hash,
    visibility_params,
)
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES, exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import (
    AuthError,
    TokenVerifier,
    VerifiedTokenClaims,
    ensure_keypair,
    mint_token,
)

__all__ = [
    "MCP_SUPPORTED_SCOPES",
    "AuthError",
    "RequestAuthContext",
    "Role",
    "TokenVerifier",
    "VerifiedTokenClaims",
    "allowed_roles",
    "compute_owner_user_hash",
    "ensure_keypair",
    "exchange_api_to_mcp_token",
    "mint_token",
    "visibility_params",
]
