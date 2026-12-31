"""A limit is given to the place and the record that it belongs to, or it isn't given."""

from __future__ import annotations

from typing import Any

import pytest

from gdelt_intel.agent.limit_rows import are_in_their_place, figure_in

pytestmark = pytest.mark.unit


def row(record: str, place: str, limit: float) -> dict[str, Any]:
    return {"record": record, "place": place, "limit": limit}


R904 = row("ACM-2000", "Rotterdam Europort Hub", 904.0)
R960 = row("ACM-2050", "Rotterdam Europort Hub", 960.0)
B970 = row("ACM-2066", "Busan Transshipment Pier", 970.0)
A882 = row("ACM-2003", "Antwerp Chemical Berth", 882.0)
J840 = row("ACM-2041", "Jurong Logistics Annex", 840.0)
KNOWN = [R904, R960, B970, A882, J840]
WHICH = "which places may hold more than 800 tonnes?"


@pytest.mark.parametrize(
    ("sentence", "cited", "asked"),
    [
        ("Busan may hold 970 tonnes (ACM-2066).", [B970], WHICH),
        ("The highest is 970 tonnes, at Busan.", [B970], WHICH),
        ("Busan with 970, and Rotterdam with 960 and 904 tonnes.", [B970, R960, R904], WHICH),
        ("970 tonnes in Busan, 960 and 904 in Rotterdam.", [B970, R960, R904], WHICH),
        ("Busan and Rotterdam, with 970 and 960 tonnes.", [B970, R960], WHICH),
        ("ACM-2066 sets 970 tonnes, ACM-2050 sets 960, ACM-2000 904.", [B970, R960, R904], WHICH),
        ("Rotterdam has 904 (ACM-2000) and 960 (ACM-2050).", [R904, R960], WHICH),
        ("Rotterdam's two (ACM-2000 and ACM-2050) are 904 and 960.", [R904, R960], WHICH),
        ("Antwerp can wait longer than Jurong: 882 hours against 840.", [A882, J840], WHICH),
        ("Yes. Antwerp can wait longer than Jurong, with 882 hours.", [A882], WHICH),
        # the only place that was asked about needn't be named again
        ("There are two: 904 and 960 tonnes.", [R904, R960], "what are the limits for rotterdam?"),
        # code can't read the place, and it can read the record
        ("ロッテルダムの上限は960トンです (ACM-2050)。", [R960], "ロッテルダムの上限は?"),
        ("Rotterdam has several limits.", [R960], WHICH),  # no figure, so nothing to change round
    ],
)
def test_a_limit_with_its_own_place_stays(
    sentence: str, cited: list[dict[str, Any]], asked: str
) -> None:
    assert are_in_their_place(sentence, asked, cited, KNOWN)


@pytest.mark.parametrize(
    ("sentence", "cited"),
    [
        ("Rotterdam may hold 970 tonnes.", [B970]),
        ("Rotterdam may hold 970 tonnes (ACM-2066).", [B970]),
        ("Busan may hold 970 tonnes (ACM-2050).", [B970]),
        ("Busan with 960, and Rotterdam with 970 tonnes.", [B970, R960]),
        ("960 tonnes in Busan, 970 in Rotterdam.", [B970, R960]),
        ("Busan 960 (ACM-2066), Rotterdam 970 (ACM-2050) and 904 (ACM-2000).", [B970, R960, R904]),
        ("Rotterdam has 960 (ACM-2000) and 904 (ACM-2050).", [R904, R960]),
        ("Hamburg may hold 960 tonnes.", [R960]),  # a place that no row has
        ("You may store 960 tonnes.", [R960]),  # where?
        ("釜山は960トンです。", [R960]),
    ],
)
def test_a_limit_with_somebody_elses_place_goes_back(
    sentence: str, cited: list[dict[str, Any]]
) -> None:
    """Every one of these passed when a row proved its figure alone."""
    assert not are_in_their_place(sentence, WHICH, cited, KNOWN)


def test_how_a_figure_may_be_written() -> None:
    for written in ("1,050", "1050", "1.050", "1050.0"):
        assert figure_in(f"It is {written} tonnes.", 1050.0)
    assert figure_in("895,1 percent", 895.1) and figure_in("895.1%", 895.1)
    assert not figure_in("ACM-1050 says 10,500 and 1,050.5", 1050.0)
    assert figure_in("上限は960トンです", 960.0)  # no blank before it, and none after
