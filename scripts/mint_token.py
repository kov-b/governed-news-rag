#!/usr/bin/env python3
"""Mint local ES256 JWTs for development and smoke verification."""

from __future__ import annotations

import argparse
from typing import cast

from gdelt_intel.auth.context import Role
from gdelt_intel.auth.tokens import mint_token
from gdelt_intel.config import Settings


def main() -> int:
    parser = argparse.ArgumentParser(description="Mint a local ES256 JWT.")
    parser.add_argument("--tenant", required=True, help="Tenant identifier (e.g. acme_corp)")
    parser.add_argument(
        "--role",
        required=True,
        choices=["public", "analyst", "restricted"],
        help="Access role",
    )
    parser.add_argument("--user", required=True, help="Subject user ID")
    parser.add_argument(
        "--aud",
        default="api",
        help="Target audience alias ('api' or 'mcp') or full audience URI",
    )
    parser.add_argument("--ttl", type=int, default=None, help="Override token TTL in seconds")
    args = parser.parse_args()

    settings = Settings()
    if args.aud == "api":
        audience = settings.auth_audience_api
        default_ttl = settings.auth_token_ttl_sec
    elif args.aud == "mcp":
        audience = settings.auth_audience_mcp
        default_ttl = settings.mcp_token_ttl_sec
    else:
        audience = args.aud
        default_ttl = settings.auth_token_ttl_sec

    token = mint_token(
        tenant_id=args.tenant,
        role=cast(Role, args.role),
        user_id=args.user,
        audience=audience,
        issuer=settings.auth_issuer,
        private_key_path=settings.auth_private_key_path,
        jwks_path=settings.auth_jwks_path,
        ttl_sec=args.ttl if args.ttl is not None else default_ttl,
    )
    print(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
