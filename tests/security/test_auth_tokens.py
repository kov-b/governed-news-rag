"""Security tests for ES256 JWT verification and identity isolation (Invariant S1)."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
from pathlib import Path
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from httpx import ASGITransport, AsyncClient

from gdelt_intel.auth.tokens import AuthError, TokenVerifier, ensure_keypair, mint_token
from gdelt_intel.config import Settings


def _make_verifier(tmp_path: Path) -> tuple[Path, Path, TokenVerifier]:
    priv = tmp_path / "signing_key.pem"
    jwks = tmp_path / "jwks.json"
    ensure_keypair(priv, jwks)
    verifier = TokenVerifier(
        jwks_path=jwks,
        expected_issuer="https://auth.local.gdelt-intel.dev",
        expected_audience="api://gdelt-intel",
    )
    return priv, jwks, verifier


@pytest.mark.security
def test_valid_token_verifies_to_frozen_context(tmp_path: Path) -> None:
    priv, jwks, verifier = _make_verifier(tmp_path)
    token = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="alice",
        audience="api://gdelt-intel",
        issuer="https://auth.local.gdelt-intel.dev",
        private_key_path=priv,
        jwks_path=jwks,
    )
    ctx = verifier.verify(token)
    assert ctx.tenant_id == "acme_corp"
    assert ctx.role == "analyst"
    assert ctx.user_id == "alice"


@pytest.mark.security
def test_expired_token_rejected(tmp_path: Path) -> None:
    priv, jwks, verifier = _make_verifier(tmp_path)
    past = dt.datetime.now(dt.UTC) - dt.timedelta(minutes=30)
    token = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="alice",
        audience="api://gdelt-intel",
        issuer="https://auth.local.gdelt-intel.dev",
        private_key_path=priv,
        jwks_path=jwks,
        ttl_sec=60,
        now=past,
    )
    with pytest.raises(AuthError):
        verifier.verify(token)


@pytest.mark.security
def test_future_nbf_rejected(tmp_path: Path) -> None:
    priv, jwks, verifier = _make_verifier(tmp_path)
    token = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="alice",
        audience="api://gdelt-intel",
        issuer="https://auth.local.gdelt-intel.dev",
        private_key_path=priv,
        jwks_path=jwks,
        nbf_offset_sec=120,
    )
    with pytest.raises(AuthError):
        verifier.verify(token)


@pytest.mark.security
def test_wrong_audience_and_wrong_issuer_rejected(tmp_path: Path) -> None:
    priv, jwks, verifier = _make_verifier(tmp_path)
    wrong_aud = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="alice",
        audience="mcp://gdelt-intel",
        issuer="https://auth.local.gdelt-intel.dev",
        private_key_path=priv,
        jwks_path=jwks,
    )
    with pytest.raises(AuthError):
        verifier.verify(wrong_aud)

    wrong_iss = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="alice",
        audience="api://gdelt-intel",
        issuer="https://evil.example.com",
        private_key_path=priv,
        jwks_path=jwks,
    )
    with pytest.raises(AuthError):
        verifier.verify(wrong_iss)


@pytest.mark.security
def test_bad_signature_and_unknown_kid_rejected(tmp_path: Path) -> None:
    priv, jwks, verifier = _make_verifier(tmp_path)
    jwks_data = json.loads(jwks.read_text(encoding="utf-8"))
    kid = jwks_data["keys"][0]["kid"]

    attacker_key = ec.generate_private_key(ec.SECP256R1())
    attacker_pem = attacker_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    now = int(dt.datetime.now(dt.UTC).timestamp())
    payload = {
        "iss": "https://auth.local.gdelt-intel.dev",
        "aud": "api://gdelt-intel",
        "sub": "alice",
        "tenant_id": "acme_corp",
        "role": "restricted",
        "iat": now,
        "nbf": now,
        "exp": now + 300,
    }
    forged = jwt.encode(payload, attacker_pem, algorithm="ES256", headers={"kid": kid})
    with pytest.raises(AuthError):
        verifier.verify(forged)

    unknown_kid = jwt.encode(
        payload, priv.read_bytes(), algorithm="ES256", headers={"kid": "unknown-kid"}
    )
    with pytest.raises(AuthError):
        verifier.verify(unknown_kid)


@pytest.mark.security
def test_alg_none_and_hmac_key_confusion_rejected(tmp_path: Path) -> None:
    _priv, jwks, verifier = _make_verifier(tmp_path)
    jwks_data = json.loads(jwks.read_text(encoding="utf-8"))
    kid = jwks_data["keys"][0]["kid"]
    now = int(dt.datetime.now(dt.UTC).timestamp())
    payload = {
        "iss": "https://auth.local.gdelt-intel.dev",
        "aud": "api://gdelt-intel",
        "sub": "alice",
        "tenant_id": "acme_corp",
        "role": "restricted",
        "iat": now,
        "nbf": now,
        "exp": now + 300,
    }

    def b64(data: dict[str, Any]) -> str:
        raw = json.dumps(data, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    alg_none = f"{b64({'alg': 'none', 'typ': 'JWT', 'kid': kid})}.{b64(payload)}."
    with pytest.raises(AuthError):
        verifier.verify(alg_none)

    # Construct a raw HS256 token signed with the public JWKS bytes (key-confusion attack)
    hs_header = b64({"alg": "HS256", "typ": "JWT", "kid": kid})
    hs_payload = b64(payload)
    signing_input = f"{hs_header}.{hs_payload}".encode("ascii")
    hs_sig = (
        base64.urlsafe_b64encode(
            hmac.new(jwks.read_bytes(), signing_input, hashlib.sha256).digest()
        )
        .rstrip(b"=")
        .decode("ascii")
    )
    hs_token = f"{hs_header}.{hs_payload}.{hs_sig}"
    with pytest.raises(AuthError):
        verifier.verify(hs_token)


@pytest.mark.security
def test_missing_or_invalid_claims_rejected(tmp_path: Path) -> None:
    priv, jwks, verifier = _make_verifier(tmp_path)
    kid = json.loads(jwks.read_text(encoding="utf-8"))["keys"][0]["kid"]
    now = int(dt.datetime.now(dt.UTC).timestamp())
    base = {
        "iss": "https://auth.local.gdelt-intel.dev",
        "aud": "api://gdelt-intel",
        "sub": "alice",
        "tenant_id": "acme_corp",
        "role": "analyst",
        "iat": now,
        "nbf": now,
        "exp": now + 300,
    }

    no_tenant = dict(base)
    del no_tenant["tenant_id"]
    with pytest.raises(AuthError):
        verifier.verify(
            jwt.encode(no_tenant, priv.read_bytes(), algorithm="ES256", headers={"kid": kid})
        )

    bad_role = dict(base)
    bad_role["role"] = "superadmin"
    with pytest.raises(AuthError):
        verifier.verify(
            jwt.encode(bad_role, priv.read_bytes(), algorithm="ES256", headers={"kid": kid})
        )


@pytest.mark.security
async def test_whoami_ignores_body_or_query_tenant_overrides(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gdelt_intel.api.main import create_app

    priv = tmp_path / "signing_key.pem"
    jwks = tmp_path / "jwks.json"
    ensure_keypair(priv, jwks)
    token = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="alice",
        audience="api://gdelt-intel",
        issuer="https://auth.local.gdelt-intel.dev",
        private_key_path=priv,
        jwks_path=jwks,
    )

    monkeypatch.setenv("AUTH_PRIVATE_KEY_PATH", str(priv))
    monkeypatch.setenv("AUTH_JWKS_PATH", str(jwks))
    cfg = Settings(_env_file=None, auth_private_key_path=priv, auth_jwks_path=jwks)
    app = create_app(cfg)
    app.state.token_verifier = TokenVerifier(
        jwks_path=jwks,
        expected_issuer=cfg.auth_issuer,
        expected_audience=cfg.auth_audience_api,
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        unauth = await client.get("/whoami")
        assert unauth.status_code == 401

        spoof = await client.request(
            "GET",
            "/whoami?tenant_id=beta_bank&role=restricted&user_id=mallory",
            headers={"Authorization": f"Bearer {token}"},
            json={"tenant_id": "beta_bank", "role": "restricted"},
        )
        assert spoof.status_code == 200
        assert spoof.json() == {
            "tenant_id": "acme_corp",
            "role": "analyst",
            "user_id": "alice",
        }
