"""Cached lookups for CAMEO event codes, QuadClass names, and FIPS/CAMEO -> ISO2 mappings."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_DEFAULT_REF_DIR = Path(__file__).resolve().parents[3] / "data" / "reference"


@dataclass(frozen=True, slots=True)
class ReferenceTables:
    """In-memory read-only GDELT CAMEO and country lookup tables."""

    cameo_codes: dict[str, str]
    cameo_root_codes: dict[str, str]
    quad_classes: dict[str, str]
    fips_to_iso2: dict[str, str]
    cameo_country_to_iso2: dict[str, str]
    iso2_to_name: dict[str, str]

    def cameo_description(self, code: str | None) -> str | None:
        if not code:
            return None
        return self.cameo_codes.get(code.strip())

    def root_description(self, root_code: str | None) -> str | None:
        if not root_code:
            return None
        return self.cameo_root_codes.get(root_code.strip())

    def quad_class_name(self, quad_class: int | str | None) -> str | None:
        if quad_class is None:
            return None
        return self.quad_classes.get(str(quad_class).strip())

    def fips_country_to_iso2(self, fips_code: str | None) -> str | None:
        if not fips_code:
            return None
        return self.fips_to_iso2.get(fips_code.strip().upper())

    def actor_country_to_iso2(self, cameo_country: str | None) -> str | None:
        if not cameo_country:
            return None
        return self.cameo_country_to_iso2.get(cameo_country.strip().upper())

    def country_name(self, iso2: str | None) -> str | None:
        if not iso2:
            return None
        return self.iso2_to_name.get(iso2.strip().upper())


@lru_cache(maxsize=4)
def load_reference_tables(ref_dir: Path | None = None) -> ReferenceTables:
    """Load CAMEO and country reference JSONs from `data/reference/`."""
    base = ref_dir or _DEFAULT_REF_DIR
    cameo_raw = json.loads((base / "cameo_events.json").read_text(encoding="utf-8"))
    countries_raw = json.loads((base / "countries.json").read_text(encoding="utf-8"))
    return ReferenceTables(
        cameo_codes=dict(cameo_raw["codes"]),
        cameo_root_codes=dict(cameo_raw["root_codes"]),
        quad_classes=dict(cameo_raw["quad_classes"]),
        fips_to_iso2=dict(countries_raw["fips_to_iso2"]),
        cameo_country_to_iso2=dict(countries_raw["cameo_country_to_iso2"]),
        iso2_to_name=dict(countries_raw["iso2_to_name"]),
    )
