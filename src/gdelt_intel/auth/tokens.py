"""Local ES256 key generation, JWT minting, and strict JWKS-based JWT verification."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any, cast

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from jwt import InvalidTokenError
from pydantic import BaseModel, ConfigDict

from gdelt_intel.auth.context import RequestAuthContext, Role

ALLOWED_ALGORITHMS = ("ES256",)
VALID_ROLES: frozenset[str] = frozenset({"public", "analyst", "restricted"})


class VerifiedTokenClaims(BaseModel):
    """Verified ES256 JWT identity context, scopes, and timestamps."""

    model_config = ConfigDict(frozen=True)

    auth_ctx: RequestAuthContext
    scopes: frozenset[str] = frozenset()
    is_admin: bool = False
    iat: int
    exp: int


class AuthError(Exception):
    """Raised when a bearer token fails verification or lacks required claims."""


def _b64url_uint(value: int, length: int = 32) -> str:
    raw = value.to_bytes(length, byteorder="big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _compute_kid(public_key: ec.EllipticCurvePublicKey) -> str:
    der = public_key.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return hashlib.sha256(der).hexdigest()[:16]


def ensure_keypair(private_key_path: Path, jwks_path: Path) -> str:
    """Create an ES256 signing keypair and JWKS file if missing; return active kid.

    A private key that is there already is kept: several copies of the app share one, so that each
    accepts the badges the others gave out.
    """
    if private_key_path.exists() and jwks_path.exists():
        jwks = json.loads(jwks_path.read_text(encoding="utf-8"))
        keys = jwks.get("keys", [])
        if keys and isinstance(keys[0], dict) and "kid" in keys[0]:
            return str(keys[0]["kid"])

    private_key_path.parent.mkdir(parents=True, exist_ok=True)
    jwks_path.parent.mkdir(parents=True, exist_ok=True)

    if private_key_path.exists():
        found = serialization.load_pem_private_key(private_key_path.read_bytes(), password=None)
        if not isinstance(found, ec.EllipticCurvePrivateKey) or found.curve.name != "secp256r1":
            raise ValueError("The signing key must be an EC key on the curve P-256")
        private_key = found
    else:
        private_key = ec.generate_private_key(ec.SECP256R1())
        pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        private_key_path.write_bytes(pem)
        private_key_path.chmod(0o600)
    public_key = private_key.public_key()
    numbers = public_key.public_numbers()
    kid = _compute_kid(public_key)

    jwk = {
        "kty": "EC",
        "crv": "P-256",
        "alg": "ES256",
        "use": "sig",
        "kid": kid,
        "x": _b64url_uint(numbers.x, 32),
        "y": _b64url_uint(numbers.y, 32),
    }
    jwks_path.write_text(json.dumps({"keys": [jwk]}, indent=2) + "\n", encoding="utf-8")
    return kid


def mint_token(
    *,
    tenant_id: str,
    role: Role,
    user_id: str,
    audience: str,
    issuer: str,
    private_key_path: Path,
    jwks_path: Path,
    ttl_sec: int = 900,
    nbf_offset_sec: int = 0,
    scopes: list[str] | None = None,
    admin: bool = False,
    now: dt.datetime | None = None,
) -> str:
    """Mint a signed ES256 JWT with kid header and standard identity claims."""
    kid = ensure_keypair(private_key_path, jwks_path)
    private_pem = private_key_path.read_bytes()
    issued_at = now or dt.datetime.now(dt.UTC)
    nbf_at = issued_at + dt.timedelta(seconds=nbf_offset_sec)
    exp_at = issued_at + dt.timedelta(seconds=ttl_sec)

    payload: dict[str, Any] = {
        "iss": issuer,
        "aud": audience,
        "sub": user_id,
        "tenant_id": tenant_id,
        "role": role,
        "iat": int(issued_at.timestamp()),
        "nbf": int(nbf_at.timestamp()),
        "exp": int(exp_at.timestamp()),
    }
    if scopes is not None:
        payload["scope"] = " ".join(scopes)
    if admin:
        payload["admin"] = True

    return jwt.encode(payload, private_pem, algorithm="ES256", headers={"kid": kid})


class TokenVerifier:
    """Verifies ES256 bearer JWTs against a local JWKS and produces RequestAuthContext."""

    def __init__(
        self,
        *,
        jwks_path: Path,
        expected_issuer: str,
        expected_audience: str,
        leeway_sec: int = 30,
        reload_cooldown_sec: float = 30.0,
    ) -> None:
        self._jwks_path = jwks_path
        self._expected_issuer = expected_issuer
        self._expected_audience = expected_audience
        self._leeway_sec = leeway_sec
        self._reload_cooldown_sec = max(0.0, float(reload_cooldown_sec))
        self._reload_lock = threading.Lock()
        # Allow an immediate reload on the first key rotation after startup, then rate-limit.
        self._last_reload_monotonic = time.monotonic() - self._reload_cooldown_sec
        self._keys_by_kid: dict[str, ec.EllipticCurvePublicKey] = {}
        self.reload_jwks()

    def reload_jwks(self) -> None:
        """Load EC public keys from the configured JWKS file keyed by kid."""
        if not self._jwks_path.exists():
            raise FileNotFoundError(f"JWKS file not found: {self._jwks_path}")
        raw = json.loads(self._jwks_path.read_text(encoding="utf-8"))
        loaded: dict[str, ec.EllipticCurvePublicKey] = {}
        for jwk_dict in raw.get("keys", []):
            kid = jwk_dict.get("kid")
            if isinstance(kid, str) and kid:
                key_obj = jwt.algorithms.ECAlgorithm.from_jwk(json.dumps(jwk_dict))
                if isinstance(key_obj, ec.EllipticCurvePublicKey):
                    loaded[kid] = key_obj
        if not loaded:
            raise ValueError("JWKS contains no valid EC signing keys")
        self._keys_by_kid = loaded

    def _lookup_key_with_reload(self, kid: str) -> ec.EllipticCurvePublicKey | None:
        """Return public key for `kid`, reloading JWKS once per cooldown if missing."""
        public_key = self._keys_by_kid.get(kid)
        if public_key is not None:
            return public_key
        with self._reload_lock:
            public_key = self._keys_by_kid.get(kid)
            if public_key is not None:
                return public_key
            now_mono = time.monotonic()
            if (now_mono - self._last_reload_monotonic) >= self._reload_cooldown_sec:
                self._last_reload_monotonic = now_mono
                try:
                    self.reload_jwks()
                except Exception:
                    return None
        return self._keys_by_kid.get(kid)

    def verify(self, token: str) -> RequestAuthContext:
        """Validate signature, algorithm, kid, iss, aud, exp, nbf, and identity claims."""
        return self.verify_with_claims(token).auth_ctx

    def verify_with_claims(
        self,
        token: str,
        *,
        max_ttl_sec: int | None = None,
    ) -> VerifiedTokenClaims:
        """Validate ES256 JWT and return `RequestAuthContext`, parsed scopes, and TTL bounds."""
        if not token or not token.strip():
            raise AuthError("Missing bearer token")

        try:
            header = jwt.get_unverified_header(token)
        except InvalidTokenError as exc:
            raise AuthError("Malformed token header") from exc

        alg = header.get("alg")
        if alg not in ALLOWED_ALGORITHMS:
            raise AuthError(f"Disallowed JWT algorithm: {alg!r}")

        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise AuthError("Missing JWT kid header")

        public_key = self._lookup_key_with_reload(kid)
        if public_key is None:
            raise AuthError("Unknown JWT kid")

        try:
            claims = jwt.decode(
                token,
                key=public_key,
                algorithms=list(ALLOWED_ALGORITHMS),
                issuer=self._expected_issuer,
                audience=self._expected_audience,
                leeway=self._leeway_sec,
                options={
                    "require": ["exp", "iat", "nbf", "iss", "aud", "sub", "tenant_id", "role"],
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iss": True,
                    "verify_aud": True,
                },
            )
        except InvalidTokenError as exc:
            raise AuthError("Token verification failed") from exc

        tenant_id = claims.get("tenant_id")
        role = claims.get("role")
        user_id = claims.get("sub")
        iat_val = int(claims["iat"])
        exp_val = int(claims["exp"])

        if exp_val <= iat_val:
            raise AuthError("Token exp must exceed iat")
        if max_ttl_sec is not None and (exp_val - iat_val) > max_ttl_sec:
            raise AuthError("Token TTL exceeds maximum allowed lifetime")

        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise AuthError("Invalid or missing tenant_id claim")
        if not isinstance(role, str) or role not in VALID_ROLES:
            raise AuthError("Invalid or missing role claim")
        if not isinstance(user_id, str) or not user_id.strip():
            raise AuthError("Invalid or missing sub claim")

        raw_scope = claims.get("scope", "")
        if isinstance(raw_scope, str):
            scopes = frozenset(part.strip() for part in raw_scope.split() if part.strip())
        elif isinstance(raw_scope, list):
            scopes = frozenset(str(part).strip() for part in raw_scope if str(part).strip())
        else:
            scopes = frozenset()

        auth_ctx = RequestAuthContext(
            tenant_id=tenant_id.strip(),
            role=cast(Role, role),
            user_id=user_id.strip(),
        )
        return VerifiedTokenClaims(
            auth_ctx=auth_ctx,
            scopes=scopes,
            is_admin=claims.get("admin") is True,
            iat=iat_val,
            exp=exp_val,
        )
