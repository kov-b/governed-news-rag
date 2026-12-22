"""Deterministic on-disk LLM response cache gated strictly by `EVAL_LLM_CACHE=true`."""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any

from gdelt_intel.llm.base import LLMUsage


class EvalDiskCache:
    """File-backed evaluation cache keyed by SHA-256 of `(model, params, prompt)`."""

    def __init__(self, *, enabled: bool, cache_dir: Path = Path(".cache/eval_llm")) -> None:
        self.enabled = enabled
        self.cache_dir = cache_dir

    @staticmethod
    def build_key(
        *,
        model: str,
        temperature: float,
        system_instruction: str | None,
        prompt: str,
        schema_signature: str,
        max_output_tokens: int | None,
    ) -> str:
        """Compute deterministic content-addressed key for an LLM request."""
        canonical = json.dumps(
            {
                "model": model,
                "temperature": temperature,
                "system_instruction": system_instruction or "",
                "prompt": prompt,
                "schema_signature": schema_signature,
                "max_output_tokens": max_output_tokens,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    async def get(self, key: str) -> tuple[str, LLMUsage] | None:
        """Read cached response payload asynchronously if caching is enabled."""
        if not self.enabled:
            return None

        def _read() -> tuple[str, LLMUsage] | None:
            path = self.cache_dir / f"{key}.json"
            if not path.is_file():
                return None
            data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            usage = LLMUsage.model_validate(data["usage"]).model_copy(
                update={"cached": True, "latency_ms": 0.0}
            )
            return str(data["text"]), usage

        return await asyncio.to_thread(_read)

    async def set(self, key: str, *, text: str, usage: LLMUsage) -> None:
        """Persist response atomically so repeated eval iterations stay deterministic."""
        if not self.enabled:
            return

        def _write() -> None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            path = self.cache_dir / f"{key}.json"
            payload = {"text": text, "usage": usage.model_dump(mode="json")}
            path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

        await asyncio.to_thread(_write)
