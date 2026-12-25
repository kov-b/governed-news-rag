"""What the tool server holds while it runs. Nothing in it belongs to one client."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import psycopg

from gdelt_intel.auth.tokens import TokenVerifier, VerifiedTokenClaims
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.embedder import EmbedderProtocol
from gdelt_intel.mcp_server.calls import AuthFailures
from gdelt_intel.mcp_server.policy import TenantRateLimiter
from gdelt_intel.mcp_server.skills import SkillCatalog

ToolExecutor = Callable[
    [psycopg.AsyncConnection[Any], str, Any, VerifiedTokenClaims],
    Awaitable[dict[str, Any]],
]


@dataclass(frozen=True)
class ToolServer:
    settings: Settings
    verifier: TokenVerifier
    pools: DatabasePools
    embedder: EmbedderProtocol
    embed_column: str
    rate_limiter: TenantRateLimiter
    manifest: dict[str, Any]
    skills: SkillCatalog
    audit_salt: str
    run_instead: ToolExecutor | None = None
    auth_failures: AuthFailures = field(default_factory=AuthFailures)
