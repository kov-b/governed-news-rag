"""Hand-written MCP 2026-07-28 client package."""

from gdelt_intel.mcp_client.client import (
    ManifestMismatchError,
    MCPAuthError,
    MCPClient,
    MCPError,
    MCPMethodNotFoundError,
    MCPNotFoundError,
    MCPPolicyError,
    MCPRateLimitError,
    MCPTimeoutError,
    MCPValidationError,
)

__all__ = [
    "MCPAuthError",
    "MCPClient",
    "MCPError",
    "MCPMethodNotFoundError",
    "MCPNotFoundError",
    "MCPPolicyError",
    "MCPRateLimitError",
    "MCPTimeoutError",
    "MCPValidationError",
    "ManifestMismatchError",
]
