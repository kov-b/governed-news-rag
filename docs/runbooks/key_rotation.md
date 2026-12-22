# Key Rotation Runbook — ES256 JWT Signing Keys (`kid` Overlap)

> **Goal:** Rotate active API & MCP ES256 signing keys with zero downtime for in-flight tokens (`TTL <= 900 s`).

## 1. Phase 1 — Generate & Prepend New Key (`kid_new` + `kid_old` Active in JWKS)

```python
from pathlib import Path
from gdelt_intel.config import Settings
from gdelt_intel.governance.key_rotation import rotate_signing_key

cfg = Settings()
new_kid = rotate_signing_key(cfg.auth_private_key_path, cfg.auth_jwks_path)
print("Activated new kid:", new_kid)
```

- `auth_private_key_path` (`.secrets/signing_key.pem`, mode `0600`) now signs all newly minted API (`aud="api://"`) and down-scoped MCP (`aud="mcp://"`) JWTs with header `kid = <new_kid>`.
- `auth_jwks_path` (`.secrets/jwks.json`) keeps `<old_kid>` after `<new_kid>` so already-issued tokens continue to verify cleanly.

## 2. Reload Running Verifiers

- Trigger verifier reload (`TokenVerifier.reload_jwks()`) or rolling restart of API/MCP workers so both `<new_kid>` and `<old_kid>` public keys are resident in memory.

## 3. Overlap Grace Period

- Wait at least `max(AUTH_TOKEN_TTL_SEC, MCP_TOKEN_TTL_SEC) + clock_skew_leeway` (`900 s + 30 s = 930 s`, default `16 min` operationally) until every `<old_kid>` token has naturally expired.

## 4. Phase 2 — Retire `<old_kid>`

```python
from gdelt_intel.config import Settings
from gdelt_intel.governance.key_rotation import retire_signing_keys

cfg = Settings()
removed = retire_signing_keys(cfg.auth_jwks_path, keep_kid="<new_kid>")
print("Retired kids:", removed)
```

- Reload verifiers once more; any stale or stolen token carrying `<old_kid>` is immediately rejected (`401 Unknown JWT kid`, `tests/unit/test_governance_unit.py`).
