"""Unit tests for GDELT CAMEO, QuadClass, and FIPS/CAMEO country mappings."""

from __future__ import annotations

import pytest

from gdelt_intel.ingestion.reference import load_reference_tables


@pytest.mark.unit
def test_fips_to_iso2_critical_mappings() -> None:
    tables = load_reference_tables()
    assert tables.fips_country_to_iso2("UK") == "GB"
    assert tables.fips_country_to_iso2("GM") == "DE"
    assert tables.fips_country_to_iso2("CH") == "CN"
    assert tables.fips_country_to_iso2("SZ") == "CH"
    assert tables.fips_country_to_iso2("RS") == "RU"
    assert tables.fips_country_to_iso2("AS") == "AU"
    assert tables.fips_country_to_iso2("AU") == "AT"
    assert tables.fips_country_to_iso2("UP") == "UA"
    assert tables.fips_country_to_iso2("JA") == "JP"
    assert tables.fips_country_to_iso2("KS") == "KR"
    assert tables.country_name("GB") == "United Kingdom"
    assert tables.country_name("CN") == "China"


@pytest.mark.unit
def test_cameo_event_and_country_lookups() -> None:
    tables = load_reference_tables()
    assert tables.cameo_description("141") is not None
    assert tables.root_description("14") == "PROTEST"
    assert tables.quad_class_name(4) == "Material Conflict"
    assert tables.actor_country_to_iso2("USA") == "US"
    assert tables.actor_country_to_iso2("ROM") == "RO"
    assert tables.actor_country_to_iso2("SEN") == "SN"
    assert tables.cameo_description(None) is None
    assert tables.fips_country_to_iso2(None) is None
