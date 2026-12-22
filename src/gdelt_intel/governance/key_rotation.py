"""ES256 signing key rotation with overlap grace period in JWKS (§P7.5)."""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def _b64url_uint(value: int, length: int = 32) -> str:
    raw = value.to_bytes(length, byteorder="big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _compute_kid(public_key: ec.EllipticCurvePublicKey) -> str:
    der = public_key.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return hashlib.sha256(der).hexdigest()[:16]


def rotate_signing_key(private_key_path: Path, jwks_path: Path) -> str:
    """Generate a new ES256 key, activate it for minting, and preserve prior JWKs for overlap."""
    private_key_path.parent.mkdir(parents=True, exist_ok=True)
    jwks_path.parent.mkdir(parents=True, exist_ok=True)

    existing_keys: list[dict[str, Any]] = []
    if jwks_path.exists():
        raw = json.loads(jwks_path.read_text(encoding="utf-8"))
        for item in raw.get("keys", []):
            if isinstance(item, dict) and item.get("kid"):
                existing_keys.append(item)

    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()
    numbers = public_key.public_numbers()
    new_kid = _compute_kid(public_key)

    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    private_key_path.write_bytes(pem)
    private_key_path.chmod(0o600)

    new_jwk: dict[str, Any] = {
        "kty": "EC",
        "crv": "P-256",
        "alg": "ES256",
        "use": "sig",
        "kid": new_kid,
        "x": _b64url_uint(numbers.x, 32),
        "y": _b64url_uint(numbers.y, 32),
    }
    merged = [new_jwk, *[k for k in existing_keys if k.get("kid") != new_kid]]
    jwks_path.write_text(json.dumps({"keys": merged}, indent=2) + "\n", encoding="utf-8")
    return new_kid


def retire_signing_keys(jwks_path: Path, *, keep_kid: str) -> list[str]:
    """Remove all JWKs except `keep_kid` once old-key tokens have expired; return removed kids."""
    raw = json.loads(jwks_path.read_text(encoding="utf-8"))
    keys = [k for k in raw.get("keys", []) if isinstance(k, dict)]
    kept = [k for k in keys if k.get("kid") == keep_kid]
    if not kept:
        raise ValueError(f"keep_kid={keep_kid!r} not found in JWKS; refusing to empty keyset")
    removed = [str(k.get("kid")) for k in keys if k.get("kid") != keep_kid]
    jwks_path.write_text(json.dumps({"keys": kept}, indent=2) + "\n", encoding="utf-8")
    return removed
