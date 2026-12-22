---
description: Rebuild the metrics ledger and re-verify every claim in the docs.
---
# /refresh-claims
1. `uv run python scripts/build_ledger.py`
2. `uv run python scripts/claims.py verify README.md BENCHMARKS.md docs/*.md docs/**/*.md`
3. `uv run python scripts/claims.py lint README.md BENCHMARKS.md`
4. Report any mismatch; never "fix" a mismatch by editing the JSON.
