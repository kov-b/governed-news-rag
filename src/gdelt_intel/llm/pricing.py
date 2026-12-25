"""Config-driven token pricing loader (`config/pricing.yaml`)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from gdelt_intel.llm.base import LLMUsage

_DEFAULT_PRICING_PATH = Path(__file__).resolve().parents[3] / "config" / "pricing.yaml"


class ModelPrice(BaseModel):
    """USD price per 1M tokens for one model identifier."""

    input_per_1m_usd: float = Field(ge=0.0)
    output_per_1m_usd: float = Field(ge=0.0)
    notes: str = ""


class PricingCatalog(BaseModel):
    """Catalog loaded from `config/pricing.yaml` so rates are never hard-coded in Python."""

    schema_version: str
    source_url: str
    retrieved_at: str
    vertex_source_url: str = ""
    vertex_retrieved_at: str = ""
    currency: str = "USD"
    #: what Claude's cache costs, as a share of the price of the same tokens read afresh
    cache_read_share: float = Field(default=1.0, ge=0.0)
    cache_write_share: float = Field(default=1.0, ge=0.0)
    models: dict[str, ModelPrice]

    @classmethod
    def load(cls, path: Path | None = None) -> PricingCatalog:
        """Read and validate YAML pricing table from disk."""
        target = path or _DEFAULT_PRICING_PATH
        raw = yaml.safe_load(target.read_text(encoding="utf-8"))
        return cls.model_validate(raw)

    def normalize_model(self, model: str) -> str:
        """Strip optional `models/` prefixes before catalog lookup."""
        return model.removeprefix("models/").strip()

    def get_price(self, model: str, *, provider: str | None = None) -> ModelPrice:
        """Return pricing entry (checking `vertex/<model>` when provider='vertex')."""
        key = self.normalize_model(model)
        if provider and provider.strip().lower() == "vertex":
            vkey = key if key.startswith("vertex/") else f"vertex/{key}"
            if vkey in self.models:
                return self.models[vkey]
        if key not in self.models:
            raise KeyError(f"Model {key!r} is missing from config/pricing.yaml")
        return self.models[key]

    def compute_cost_usd(self, usage: LLMUsage, *, provider: str | None = None) -> float:
        """Compute API USD cost for a single `LLMUsage` call (0.0 for local/cached/fake)."""
        if usage.cached:
            return 0.0
        price = self.get_price(usage.model, provider=provider)
        read, written = usage.cache_read_tokens, usage.cache_write_tokens
        afresh = usage.input_tokens - read - written
        tokens = afresh + read * self.cache_read_share + written * self.cache_write_share
        in_cost = (tokens / 1_000_000.0) * price.input_per_1m_usd
        out_cost = (usage.output_tokens / 1_000_000.0) * price.output_per_1m_usd
        return round(in_cost + out_cost, 10)

    def spend_usd(self, usage: LLMUsage) -> float:
        """Cost of one call for the daily spending limit, which must never undercount.

        A model with no listed price counts at the highest listed rate: a limit that treats an
        unknown price as free doesn't limit anything.
        """
        try:
            return self.compute_cost_usd(usage)
        except KeyError:
            dearest = max(self.models.values(), key=lambda price: price.output_per_1m_usd)
            return round(
                usage.input_tokens / 1_000_000.0 * dearest.input_per_1m_usd
                + usage.output_tokens / 1_000_000.0 * dearest.output_per_1m_usd,
                10,
            )
