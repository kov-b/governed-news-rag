"""Partition-isolated Redis semantic cache with RLS re-authorization (§P6.1, S7)."""

from __future__ import annotations

from gdelt_intel.cache.semantic_cache import (
    CacheLookupResult,
    SemanticCache,
    SemanticCacheEntry,
    build_partition_key,
    compute_filters_hash,
    fetch_tenant_epoch,
)

__all__ = [
    "CacheLookupResult",
    "SemanticCache",
    "SemanticCacheEntry",
    "build_partition_key",
    "compute_filters_hash",
    "fetch_tenant_epoch",
]
