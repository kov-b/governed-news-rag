"""Immutable authorization context derived strictly from verified JWT claims."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Literal

Role = Literal["public", "analyst", "restricted"]

_ROLE_HIERARCHY: dict[Role, tuple[Role, ...]] = {
    "public": ("public",),
    "analyst": ("public", "analyst"),
    "restricted": ("public", "analyst", "restricted"),
}


@dataclass(frozen=True, slots=True)
class RequestAuthContext:
    """Verified caller identity carried out-of-band from request bodies and LLM state."""

    tenant_id: str
    role: Role
    user_id: str

    def __post_init__(self) -> None:
        if not self.tenant_id or not self.tenant_id.strip():
            raise ValueError("tenant_id must be non-empty")
        if self.role not in _ROLE_HIERARCHY:
            raise ValueError(f"Unsupported role: {self.role!r}")
        if not self.user_id or not self.user_id.strip():
            raise ValueError("user_id must be non-empty")


def allowed_roles(role: Role) -> tuple[Role, ...]:
    """Return all access roles visible to a caller holding `role`."""
    if role not in _ROLE_HIERARCHY:
        raise ValueError(f"Unsupported role: {role!r}")
    return _ROLE_HIERARCHY[role]


def compute_owner_user_hash(ctx: RequestAuthContext) -> str:
    """Return deterministic 64-hex owner hash bound to `(tenant_id, user_id)` (S14)."""
    return hashlib.sha256(f"{ctx.tenant_id}:{ctx.user_id}".encode()).hexdigest()


def visibility_params(ctx: RequestAuthContext) -> dict[str, object]:
    """Return SQL bind parameters for the ACL predicate and RLS transaction context."""
    return {
        "tenant_id": ctx.tenant_id,
        "allowed_roles": list(allowed_roles(ctx.role)),
    }
