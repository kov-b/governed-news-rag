"""Questions about all limits: code compares them, and leaves everything else to the search."""

from __future__ import annotations

import pytest

from gdelt_intel.agent.limits import Limit, _joined, answer, might_be, read

pytestmark = pytest.mark.unit

_BUSAN = "Busan Transshipment Pier"
_LIMITS = sorted(
    [
        Limit("ACM-2066", _BUSAN, 970, "tonnes", {}),
        Limit("ACM-2026", _BUSAN, 265, "tonnes", {}),
        Limit("ACM-2126", _BUSAN, 840, "tonnes", {}),
        Limit("ACM-2050", "Rotterdam Europort Hub", 960, "tonnes", {}),
        Limit("ACM-2104", "Gdansk Deepwater Yard", 758, "percent", {}),
        Limit("ACM-2001", "Hamburg Container Terminal", 288.5, "containers", {}),
        Limit("ACM-2028", "Antwerp Chemical Berth", 840, "hours", {}),
        Limit("ACM-2068", "Antwerp Chemical Berth", 647, "hours", {}),
        Limit("BTB-2034", "New York Fedwire Gateway", 856, "USD_million", {}),
        Limit("BTB-2014", "New York Fedwire Gateway", 555, "USD_million", {}),
        Limit("BTB-2016", "Sao Paulo Trade Finance Desk", 879, "USD_million", {}),
    ],
    key=lambda x: (x.value, x.record),
)


def _said(question: str) -> str:
    asked = read(question, _LIMITS) if might_be(question) else None
    found = answer(asked, _LIMITS) if asked else None
    return found[0] if found else ""


@pytest.mark.parametrize(
    ("question", "part"),
    [
        ("What is the highest ceiling at Antwerp?", "840 hours, in ACM-2028"),
        ("What's the lowest limit for Busan?", "265 tonnes, in ACM-2026"),
        ("Is any Busan limit above 900 tonnes?", "Yes, 1 of the 3 limits"),
        ("Is any Busan limit above 990 tonnes?", "No, none of the 3 limits"),
        ("Does Busan ever go beyond 950 tonnes?", "970 tonnes in ACM-2066"),
        ("Do all Busan limits stay under 900 tonnes?", "No, 1 of the 3 limits"),
        ("What reserve limit applies to Antwerp?", "2 records that you may read"),
        ("What is the average of the limits in ACM-2028 and ACM-2068?", "743.5 hours"),
        ("How many memos do we have about Busan?", "3 of the records that you may read"),
        ("Which of our sites has the strictest storage limit?", "5 different units"),
        ("What is the highest New York limit?", "856 million US dollars, in BTB-2034"),
        ("What is the highest limit in São Paulo?", "One record that you may read sets a limit"),
        ("Is the lowest limit at Busan below 100 tonnes?", "265 tonnes, in ACM-2026"),
        ("How many tonnes is the highest limit at Busan?", "970 tonnes, in ACM-2066"),
        ("How many limits at Busan are above 500 tonnes?", "2 of the 3 limits"),
        (
            "Which of our sites has the highest limit in hours?",
            "at Antwerp Chemical Berth (ACM-2028)",
        ),
        ("hey, what's the lowest limit in busan pls", "265 tonnes, in ACM-2026"),
        ("Is every Busan limit over 200 tonnes?", "Yes, each of the 3 limits"),
        ("Does Busan go over 1,000 tonnes?", "No, none of the 3 limits"),
        ("What is our highest limit in dollars?", "at Sao Paulo Trade Finance Desk (BTB-2016)"),
    ],
)
def test_code_compares_all_of_them(question: str, part: str) -> None:
    assert part in _said(question)


@pytest.mark.parametrize(
    "question",
    [
        # the first version answered most of these with confidence: "Is it safe ...?" got a "Yes"
        "What is the second highest limit at Busan?",
        "What are the three highest limits at Antwerp?",
        "Is any Busan limit above 900 hours?",
        "What was the highest Busan limit in November?",
        "What is the highest limit in Busan, and is there a strike there?",
        "Which limits at Rotterdam start in December?",
        "What is the limit at Busan for dangerous goods?",
        "Compare the highest limits of Busan and Rotterdam",
        "What is the highest limit for public files at Busan?",
        "What limit does Hamburg have for reefers?",
        "Did the Busan limit change last week?",
        "Is there no limit at Busan above 900 tonnes?",
        "What is the average limit at Hamburg and how many are there?",
        "Can we store more than 900 tonnes in Busan?",
        "What is the difference between the highest and the lowest limit at Busan?",
        "Is it safe to go above 900 tonnes at Busan?",
        "Do we have to set a limit for Busan?",
        "What does the limit for Busan apply to?",
        "Does the Busan limit apply to all sites?",
        "What is the Busan limit for?",
        "Does every site have a limit?",
        "What is the average of the limits in ACM-2048 and ACM-2066?",
        "What is the average of ACM-2048 and ACM-2138?",
        "Is the Busan limit 970 tonnes?",
        "Which limits do Antwerp and Hamburg have?",
        "What is the maximum limit at Busan if the power fails?",
        "Should the highest limit at Busan be lower?",
        "Who set the highest limit at Busan?",
        "What is the highest limit at Los Angeles?",
        "What reserve limit does record ACM-2066 set?",
        "What reserve limits do records ACM-2066 and ACM-2028 set?",
        "What is the standard carrier liability limit in Busan?",
        "What is the speed limit at the Antwerp berth?",
        "How long may a container wait in Busan?",
        "What happened in Busan last week?",
        "Who approves a limit above 500 tonnes at Busan?",
        "How many people died in Busan above 900 metres?",
        "What is the largest city in Brazil?",
        "What do the new limits on dealing with Canadians cover, according to a senator?",
        "What is the average of the limits in ACM-2066 and ACM-2028?",  # tonnes and hours
        "What is the average of the limits in ACM-2066 and ACM-2999?",  # one isn't there for them
    ],
)
def test_everything_else_goes_on_to_the_search(question: str) -> None:
    assert _said(question) == ""


def test_a_sentence_that_stands_across_two_pages_is_whole_again() -> None:
    one = "Audited control record ACM-2073 for Suez North Staging (EG) mandates a binding ceil"
    other = "for Suez North Staging (EG) mandates a binding ceiling of 265 USD effective today"
    assert _joined(one, other).endswith("mandates a binding ceiling of 265 USD effective today")
    assert _joined(one, other).count("Suez") == 1


def test_most_questions_never_read_the_files_for_this() -> None:
    for question in ("What happened in Kenya yesterday?", "Who approved the strike plan?", "Hello"):
        assert not might_be(question)


@pytest.mark.parametrize(
    ("question", "says"),
    [
        ("And the lowest limit at Busan?", "265 tonnes, in ACM-2026"),
        ("so what is the highest limit at Rotterdam", "960 tonnes in ACM-2050"),
        ("ok and now the highest limit in Antwerp?", "840 hours, in ACM-2028"),
        ("Also, is any Busan limit above 900 tonnes?", "Yes, 1 of the 3 limits"),
    ],
)
def test_a_second_question_may_begin_with_and(question: str, says: str) -> None:
    assert says in _said(question)


@pytest.mark.parametrize(
    "question", ["and the lowest?", "And why?", "so far, the lowest at Busan?"]
)
def test_what_a_second_question_leaves_out_is_not_guessed(question: str) -> None:
    assert _said(question) == ""


@pytest.mark.parametrize(
    ("question", "says"),
    [
        ("list all Busan limits", "3 records"),
        ("What are all the limits for Antwerp?", "2 records"),
        ("Show me all of our reserve limits at Busan please", "3 records"),
        ("What is the max limit at Busan?", "970 tonnes, in ACM-2066"),
        ("min limit busan", "265 tonnes, in ACM-2026"),
    ],
)
def test_all_limits_of_a_site_are_all_of_them(question: str, says: str) -> None:
    """The search brought one file for "list all jurong limits", and there are 7."""
    assert says in _said(question)


@pytest.mark.parametrize(
    "question",
    [
        "Does the Busan limit apply to all sites?",
        "Which limits of all the files on Busan apply?",
        "What do all Busan limits have to do with the strike?",
        "Show me all the files about Busan",
    ],
)
def test_all_of_something_else_goes_to_the_search(question: str) -> None:
    assert _said(question) == ""


def test_one_record_sets_a_limit() -> None:
    said = _said("How many memos do we have about Hamburg?")
    assert said.startswith("1 of the records that you may read sets a limit for Hamburg")
