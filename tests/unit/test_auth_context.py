"""Unit tests for immutable RequestAuthContext and role hierarchy (§S3.2)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from typing import cast

import pytest

from gdelt_intel.auth.context import RequestAuthContext, Role, allowed_roles, visibility_params


@pytest.mark.unit
def test_allowed_roles_hierarchy() -> None:
    assert allowed_roles("public") == ("public",)
    assert allowed_roles("analyst") == ("public", "analyst")
    assert allowed_roles("restricted") == ("public", "analyst", "restricted")


@pytest.mark.unit
def test_request_auth_context_is_frozen_and_validated() -> None:
    ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="alice")
    with pytest.raises(FrozenInstanceError):
        ctx.tenant_id = "beta_bank"  # type: ignore[misc]

    params = visibility_params(ctx)
    assert params == {"tenant_id": "acme_corp", "allowed_roles": ["public", "analyst"]}

    with pytest.raises(ValueError):
        RequestAuthContext(tenant_id=" ", role="analyst", user_id="alice")
    with pytest.raises(ValueError):
        RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="")
    with pytest.raises(ValueError):
        RequestAuthContext(tenant_id="acme_corp", role=cast(Role, "admin"), user_id="alice")
    with pytest.raises(ValueError):
        allowed_roles(cast(Role, "superuser"))
