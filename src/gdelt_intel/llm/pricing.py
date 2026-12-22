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
    currency: str = "USD"
    models: dict[str, ModelPrice]

    @classmethod
    def load(cls, path: Path | None = None) -> PricingCatalog:
        """Read and validate YAML pricing table from disk."""
        target = path or _DEFAULT_PRICING_PATH
        raw = yaml.safe_load(target.read_text(encoding="utf-8"))
        return cls.model_validate(raw)

    def normalize_model(self, model: str) -> str:
        """Strip optional `models/` or provider prefixes before catalog lookup."""
        return model.removeprefix("models/").strip()

    def get_price(self, model: str) -> ModelPrice:
        """Return pricing entry or raise `KeyError` on uncatalogued models."""
        key = self.normalize_model(model)
        if key not in self.models:
            raise KeyError(f"Model {key!r} is missing from config/pricing.yaml")
        return self.models[key]

    def compute_cost_usd(self, usage: LLMUsage) -> float:
        """Compute API USD cost for a single `LLMUsage` call (0.0 for local/cached/fake)."""
        if usage.cached:
            return 0.0
        price = self.get_price(usage.model)
        in_cost = (usage.input_tokens / 1_000_000.0) * price.input_per_1m_usd
        out_cost = (usage.output_tokens / 1_000_000.0) * price.output_per_1m_usd
        return round(in_cost + out_cost, 10)
