"""Unit tests for deterministic temporal/ISO2 country query parser (>= 35 cases)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import pytest

from gdelt_intel.retrieval.query_parser import calendar_note, no_such_day, parse_query_filters

REF = dt.date(2026, 12, 9)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("query", "expected_from", "expected_to", "expected_countries"),
    [
        # 1-6: Explicit ISO dates & ranges
        ("Events on 2026-12-07 in India", dt.date(2026, 12, 7), dt.date(2026, 12, 7), ["IN"]),
        (
            "Protests between 2026-12-05 and 2026-12-08",
            dt.date(2026, 12, 5),
            dt.date(2026, 12, 8),
            [],
        ),
        (
            "Events 2026-12-05 to 2026-12-08 in Poland",
            dt.date(2026, 12, 5),
            dt.date(2026, 12, 8),
            ["PL"],
        ),
        (
            "Shipping delays 2026-12-06 - 2026-12-09 for Japan",
            dt.date(2026, 12, 6),
            dt.date(2026, 12, 9),
            ["JP"],
        ),
        ("What happened on 2026-12-08?", dt.date(2026, 12, 8), dt.date(2026, 12, 8), []),
        ("2018-02-30 bogus date policy", None, None, []),
        # 7-14: Natural & relative date windows
        ("Protests in the last 48 hours in Spain", dt.date(2026, 12, 7), REF, ["ES"]),
        ("Developments over the past 24 hours in Turkey", dt.date(2026, 12, 8), REF, ["TR"]),
        ("Alerts over the last 5 days in Mexico", dt.date(2026, 12, 4), REF, ["MX"]),
        ("Incidents during the past 2 weeks in Brazil", dt.date(2026, 11, 25), REF, ["BR"]),
        ("GDELT activity since 3 December in Ukraine", dt.date(2026, 12, 3), REF, ["UA"]),
        ("Customs alerts since December 4 in Netherlands", dt.date(2026, 12, 4), REF, ["NL"]),
        (
            "What diplomatic talks took place yesterday in Kenya?",
            dt.date(2026, 12, 8),
            dt.date(2026, 12, 8),
            ["KE"],
        ),
        ("Any urgent bulletins issued today in Singapore?", REF, REF, ["SG"]),
        # 15-19: Month-day-year & Month-year
        (
            "Diplomatic engagement on December 7, 2026 in Chennai",
            dt.date(2026, 12, 7),
            dt.date(2026, 12, 7),
            [],
        ),
        (
            "Negotiations held 6 December 2026 involving Germany",
            dt.date(2026, 12, 6),
            dt.date(2026, 12, 6),
            ["DE"],
        ),
        (
            "Briefings effective Dec 5 2026 in France",
            dt.date(2026, 12, 5),
            dt.date(2026, 12, 5),
            ["FR"],
        ),
        (
            "All political events recorded in December 2026 in India",
            dt.date(2026, 12, 1),
            dt.date(2026, 12, 31),
            ["IN"],
        ),
        (
            "Events from November 2026 in Taiwan",
            dt.date(2026, 11, 1),
            dt.date(2026, 11, 30),
            ["TW"],
        ),
        # 20-29: Country names, demonyms & explicit contextual uppercase ISO2
        (
            "Consultations targeting parliament in IN during December 2026",
            dt.date(2026, 12, 1),
            dt.date(2026, 12, 31),
            ["IN"],
        ),
        ("Supply chain thresholds in Thailand (TH)", None, None, ["TH"]),
        ("Strategic challenges in NL vs conflict in PK", None, None, ["NL", "PK"]),
        ("American entities cooperating in New York", None, None, ["US"]),
        ("British military activity reported near London", None, None, ["GB"]),
        ("Turkish business associations issued statements", None, None, ["TR"]),
        ("South Korea port congestion updates", None, None, ["KR"]),
        (
            "North Korea missile statements in Dec 2026",
            dt.date(2026, 12, 1),
            dt.date(2026, 12, 31),
            ["KP"],
        ),
        ("United States and United Kingdom joint statement", None, None, ["GB", "US"]),
        ("DR Congo copper export security alerts", None, None, ["CD"]),
        # 30-35: Anti-false-positive checks ("in", "IT", "NO", "AI", Georgia/Congo/Korea)
        ("Diplomatic cooperation in New York", None, None, []),
        ("Port dwell thresholds in IT systems or AI pipelines", None, None, []),
        ("No updates reported in Q4 logistics buffers", None, None, []),
        ("Elections in Georgia yesterday", dt.date(2026, 12, 8), dt.date(2026, 12, 8), []),
        ("Negotiations in Congo on 2026-12-07", dt.date(2026, 12, 7), dt.date(2026, 12, 7), []),
        ("Trade policy shifts in Korea", None, None, []),
    ],
)
def test_parse_query_filters_35_phrasings(
    query: str,
    expected_from: dt.date | None,
    expected_to: dt.date | None,
    expected_countries: list[str],
) -> None:
    parsed = parse_query_filters(query, reference_date=REF)
    assert parsed.date_from == expected_from
    assert parsed.date_to == expected_to
    assert parsed.countries == expected_countries


@pytest.mark.unit
def test_parse_query_filters_ambiguity_notes_and_unambiguous_disambiguation() -> None:
    georgia = parse_query_filters("Military cooperation in Georgia", reference_date=REF)
    assert georgia.countries == []
    assert any("Georgia" in n for n in georgia.notes)

    tbilisi = parse_query_filters("Diplomatic cooperation in Tbilisi, Georgia", reference_date=REF)
    assert tbilisi.countries == ["GE"]

    congo = parse_query_filters("Consultations in Congo", reference_date=REF)
    assert congo.countries == []
    assert any("Congo" in n for n in congo.notes)

    brazzaville = parse_query_filters("Republic of the Congo shipping alerts", reference_date=REF)
    assert brazzaville.countries == ["CG"]

    korea = parse_query_filters("Trade negotiations in Korea", reference_date=REF)
    assert korea.countries == []
    assert any("Korea" in n for n in korea.notes)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("question", "first", "last"),
    [
        ("What happened in France last week?", (12, 6), (12, 13)),
        ("What happened in Gaza this week?", (12, 6), (12, 13)),
        ("What did the president do in December?", (12, 1), (12, 31)),
        ("How many protests were there last month?", (11, 1), (11, 30)),
        ("What happened this month?", (12, 1), (12, 13)),
        ("Floods since November", (11, 1), (12, 13)),
        ("What happened on Monday in Paris?", (12, 7), (12, 7)),
        ("What happened on Sunday?", (12, 13), (12, 13)),
        ("What happened this weekend?", (12, 12), (12, 13)),
        ("What happened last weekend?", (12, 5), (12, 6)),
        ("What happened three days ago?", (12, 10), (12, 10)),
        ("Storms in early December", (12, 1), (12, 10)),
        ("Strikes in late November", (11, 21), (11, 30)),
        ("Anything big in the last couple weeks?", (11, 29), (12, 13)),
        ("How many attacks in the last two weeks?", (11, 29), (12, 13)),
        ("News from the past few days", (12, 10), (12, 13)),
        ("Protests in the first week of December", (12, 1), (12, 7)),
        ("Protests in the first week of December 2026", (12, 1), (12, 7)),
        ("Storms in early December 2026", (12, 1), (12, 10)),
        ("Protests in the last week of November", (11, 24), (11, 30)),
        ("New sanctions since the end of November", (11, 21), (12, 13)),
        ("late November 2026 and early December 2026", (11, 21), (12, 10)),
        ("India in the last days of November", (11, 24), (11, 30)),
        ("Protests in November versus December", (11, 1), (12, 31)),
        ("More in November or in December?", (11, 1), (12, 31)),
        ("late November and early December", (11, 21), (12, 10)),
        ("What may happen in December?", (12, 1), (12, 31)),  # "may" is no month here
        ("a march in December", (12, 1), (12, 31)),
        ("What happened in Iran in the last two weeks, as of 2026-12-13?", (11, 29), (12, 13)),
    ],
)
def test_dates_as_people_say_them(
    question: str, first: tuple[int, int], last: tuple[int, int]
) -> None:
    """ "Last week" was ignored without a word, and the answer came from any week."""
    sunday = dt.date(2026, 12, 13)
    found = parse_query_filters(question, reference_date=sunday)
    assert (found.date_from, found.date_to) == (dt.date(2026, *first), dt.date(2026, *last))
    note = calendar_note(question, reference_date=sunday)
    assert "Today is 2026-12-13" in note and str(found.date_from) in note


@pytest.mark.unit
@pytest.mark.parametrize(
    ("question", "first", "last"),
    [
        ("How many events between 20 and 26 November 2026?", (2026, 11, 20), (2026, 11, 26)),
        ("How many events between 20 and 26 November?", (2026, 11, 20), (2026, 11, 26)),
        ("news from 28 November to 3 December", (2026, 11, 28), (2026, 12, 3)),
        ("news from November 28 to December 3, 2026", (2026, 11, 28), (2026, 12, 3)),
        ("November 20-26, 2026", (2026, 11, 20), (2026, 11, 26)),
        ("between the 20th and 26th of November", (2026, 11, 20), (2026, 11, 26)),
        ("between November 20th and November 26th", (2026, 11, 20), (2026, 11, 26)),
        ("from 28 December 2025 to 3 January 2026", (2025, 12, 28), (2026, 1, 3)),
        ("from 28 December to 3 January", (2025, 12, 28), (2026, 1, 3)),
        ("on December 5th", (2026, 12, 5), (2026, 12, 5)),
        ("on the 5th of December", (2026, 12, 5), (2026, 12, 5)),
        # not sure of the day: four days on either side
        ("police in the park around the 19th of November", (2026, 11, 15), (2026, 11, 23)),
        ("sometime around 20 November", (2026, 11, 16), (2026, 11, 24)),
        ("an article circa November 10", (2026, 11, 6), (2026, 11, 14)),
        ("a walk around Paris on 5 December", (2026, 12, 5), (2026, 12, 5)),
        ("tell me about 5 December", (2026, 12, 5), (2026, 12, 5)),
        # not a range: one date, and a number that has nothing to do with it
        ("7 people and 3 dogs on 5 December", (2026, 12, 5), (2026, 12, 5)),
        ("ACM-2048 to 5 December", (2026, 12, 5), (2026, 12, 5)),
    ],
)
def test_named_dates_and_the_time_between_them(
    question: str, first: tuple[int, int, int], last: tuple[int, int, int]
) -> None:
    """ "Between 20 and 26 November" was read as the 26th alone, so a week's count was a day's."""
    found = parse_query_filters(question, reference_date=dt.date(2026, 12, 13))
    assert (found.date_from, found.date_to) == (dt.date(*first), dt.date(*last))
    assert calendar_note(question, reference_date=dt.date(2026, 12, 13)) == ""


@pytest.mark.unit
@pytest.mark.parametrize("asked", ["as of 2026-12-13", "as of 13 December", "as of today"])
def test_when_somebody_asks_is_not_what_they_ask_about(asked: str) -> None:
    question = f"Has the plan for the chassis been met {asked}?"
    assert parse_query_filters(question, reference_date=dt.date(2026, 12, 13)).date_from is None


@pytest.mark.unit
def test_a_month_that_has_not_come_yet_is_last_years() -> None:
    found = parse_query_filters("floods in March", reference_date=dt.date(2027, 1, 5))
    assert found.date_from == dt.date(2026, 3, 1)


@pytest.mark.unit
def test_the_questions_of_the_final_test_are_read_as_they_were() -> None:
    """Otherwise its numbers would describe another program. Change this only with a new test."""
    read = hashlib.sha256()
    day = dt.date(2026, 12, 13)
    for split in ("dev", "test"):
        path = Path(f"evals/datasets/questions/{split}.jsonl")
        for row in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
            for text in (row["question"], *(turn["question"] for turn in row["prior_turns"] or [])):
                assert calendar_note(text, reference_date=day) == ""
                p = parse_query_filters(text, reference_date=day)
                seen = [str(p.date_from), str(p.date_to), p.countries, p.root_code]
                read.update(json.dumps(seen).encode())
    assert read.hexdigest() == "b9abf5a1439337062406618dd644d855d93f70d99bc74b42ab4bec38b8e8502d"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("asked", "first", "last"),
    [
        ("How many people may 20 protests affect", None, None),
        ("Which of the 20 may change", None, None),
        ("what happened may 20 in france", "2026-05-20", "2026-05-20"),
        ("What happened in January and February 2026?", "2026-01-01", "2026-02-28"),
        ("from November 2025 to January 2026", "2025-11-01", "2026-01-31"),
        ("news between 5 December and 3 December", "2026-12-03", "2026-12-05"),
        # neither of these may end in an error
        ("What happened between 2026-11-31 and 2026-12-02?", None, None),
        ("from 2026-13-01 to 2026-12-02", None, None),
    ],
)
def test_dates_that_were_misread(asked: str, first: str | None, last: str | None) -> None:
    found = parse_query_filters(asked, reference_date=dt.date(2026, 12, 13))
    if "2026-1" not in asked:
        assert found.date_from == (first and dt.date.fromisoformat(first))
        assert found.date_to == (last and dt.date.fromisoformat(last))


@pytest.mark.unit
def test_a_month_and_a_number_of_people() -> None:
    """All of November, and not a day that doesn't exist."""
    asked = "In November 31 people were arrested in Kenya, why?"
    found = parse_query_filters(asked, reference_date=dt.date(2026, 12, 13))
    assert (found.date_from, found.date_to) == (dt.date(2026, 11, 1), dt.date(2026, 11, 30))
    asked = "In November 12 people were arrested in Kenya, why?"
    found = parse_query_filters(asked, reference_date=dt.date(2026, 12, 13))
    assert (found.date_from, found.date_to) == (dt.date(2026, 11, 1), dt.date(2026, 11, 30))


@pytest.mark.unit
@pytest.mark.parametrize(
    ("asked", "day"),
    [
        ("What happened between 2026-11-31 and 2026-12-02?", "2026-11-31"),
        ("from 2026-13-01 to 2026-12-02", "2026-13-01"),
        ("What happened on the 31st of November?", "31 November 2026"),
        ("on February 30, 2026", "30 February 2026"),
        ("on 29 February 2028", ""),
        ("on 29 February 2026", "29 February 2026"),
        ("between 1 and 31 December 2026", ""),
        ("What does ACM-2048 say?", ""),
        # a month, and a number of people. Nobody asks about a day that way
        ("In November 31 people were arrested in Kenya, why?", ""),
        ("In February 30 soldiers died, where?", ""),
        ("Why were in November 31 of them arrested?", ""),
        # and these are days
        ("What happened on 31 November?", "31 November 2026"),
        ("What happened November 31?", "31 November 2026"),
        ("What happened on November 31 in Kenya?", "31 November 2026"),
        ("On November 31 people protested, where?", "31 November 2026"),
        ("news for 31 November in Kenya", "31 November 2026"),
        ("What happened in Kenya, November 31, 2026?", "31 November 2026"),
    ],
)
def test_a_day_that_no_calendar_has(asked: str, day: str) -> None:
    assert no_such_day(asked, reference_date=dt.date(2026, 12, 13)) == day


@pytest.mark.parametrize(
    ("place", "countries"),
    [
        # A name with a country in it, that isn't that country
        ("New Mexico", []),
        ("the Gulf of Mexico", []),
        ("the Indian Ocean", []),
        ("the South China Sea", []),
        ("the East China Sea", []),
        ("the Sea of Japan", []),
        # Or that is in another one. GDELT files some news of Northern Ireland under Donegal: with
        # GB alone, as this line said before, the bomb alerts of December 2026 weren't found
        ("Northern Ireland", ["GB", "IE"]),
        ("Inner Mongolia", ["CN"]),
        # The countries themselves are read as before, also beside such a name
        ("Mexico", ["MX"]),
        ("Mexico City", ["MX"]),
        ("Ireland", ["IE"]),
        ("Mongolia", ["MN"]),
        ("Mexico and New Mexico", ["MX"]),
        ("Northern Ireland and Ireland", ["GB", "IE"]),
        ("Vietnam and the South China Sea", ["VN"]),
        ("South Sudan", ["SS"]),
        ("Papua New Guinea", ["PG"]),
    ],
)
def test_a_name_with_a_country_in_it_isnt_that_country(place: str, countries: list[str]) -> None:
    """Whoever asked about New Mexico got the news of Mexico."""
    assert parse_query_filters(f"How many events in {place} last week?").countries == countries
