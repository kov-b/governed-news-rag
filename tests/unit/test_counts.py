"""A figure from the count tool belongs to what the sentence names (agent/counts.py).

Any sum or difference of two counts was accepted before. So a right total of three countries was
taken out, and in a table of 50 countries most wrong figures got through for each of them.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from gdelt_intel.agent.counts import in_words
from gdelt_intel.agent.guardrails import states_what_nobody_says, takes_it_from_the_question

pytestmark = pytest.mark.unit


def table(
    group_by: str,
    counts: dict[str, int],
    *,
    country: str = "all countries",
    kind: str = "all types",
) -> str:
    """What Claude gets from `query_event_metrics` (agent/steps/tools.py)."""
    return json.dumps(
        {
            "counted": {
                "date_from": "2026-11-14",
                "date_to": "2026-12-13",
                "country": country,
                "event_type": kind,
                "actor": "all actors",
            },
            "group_by": group_by,
            "buckets": [
                {
                    "bucket": name,
                    "event_count": n,
                    "total_mentions": n * 9 + 1,
                    "total_articles": n * 8,
                    "mean_tone": -2.5,
                }
                for name, n in counts.items()
            ],
            "total_events": sum(counts.values()),
            "total_mentions": sum(n * 9 + 1 for n in counts.values()),
            "more_buckets": False,
        }
    )


COUNTRIES = table(
    "country",
    {
        "United States (US)": 780,
        "India (IN)": 774,
        "Kenya (KE)": 203,
        "Israel (IL)": 123,
        "Chile (CL)": 120,
    },
)
DAYS = table(
    "day",
    {"2026-11-14": 140, "2026-11-15": 135, "2026-11-16": 260, "2026-11-17": 118},
    country="France (FR)",
)
KINDS = table("root_code", {"14": 310, "19": 150, "04": 140})


def kept(says: str, *texts: str, question: str = "How many events?") -> bool:
    ids = [f"metrics:{n}" for n in range(1, len(texts) + 1)]
    passages: dict[str, Any] = {i: {"source_type": "gdelt_metrics", "title": "Counts"} for i in ids}
    held = dict(zip(ids, texts, strict=True))
    return not (
        states_what_nobody_says(says, question, passages, held)
        or takes_it_from_the_question(says, question, passages, held)
    )


@pytest.mark.parametrize(
    "says",
    [
        "The United States, India and Israel had 1677 events together.",
        "The United States, India, Kenya, Israel and Chile had 2,000 events.",
        "India had 774 events.",
        "India's 774 events drew 6,967 mentions.",
        "There were 774 events in India (IN) and 123 in Israel.",
        "I found 2,000 events between 2026-11-14 and 2026-12-13.",
        "Of the 2,000 events, 774 were in India.",
        "There were 2,000 events in total, and India had 774 of them.",
        "India had 39% of all events.",
        "India had 571 more events than Kenya.",
        "The United States (780) and India (774) are ahead of Kenya with 203.",
        "The other countries had 1,226 events, and India 774.",
        "The three countries with the most events had 1,757 together.",
        "The highest count of any country was 780.",
        "India had about 770 events.",
        "The United States and India together had 1,554 events, Kenya 203.",
        "I found no events in Peru, among 2,000 in total.",
    ],
)
def test_right_figures_by_country_stay(says: str) -> None:
    assert kept(says, COUNTRIES)


@pytest.mark.parametrize(
    "says",
    [
        "India had 780 events.",  # that is the United States
        "India had 897 events.",  # India and Israel added up, and nobody said so
        "India had 651 events.",  # a difference that nobody words as one
        "India had 2,000 events.",
        "India had 2,000 events in total.",
        "Peru had 774 events.",  # a country the tool never counted
        "I found 774 events in total.",
        "I found 326 events.",
        "The United States, India and Israel had 1,554 events together.",  # without Israel
        "India had 61% of all events.",
        "India had 774 events and Israel had 780.",
        "Kenya had 774 events, and India 203.",
    ],
)
def test_the_figure_of_somebody_else_goes(says: str) -> None:
    assert not kept(says, COUNTRIES)


@pytest.mark.parametrize(
    ("says", "right"),
    [
        ("France had 653 events.", True),
        ("I found 653 events in France between 14 November and 13 December 2026.", True),
        ("I found 653 protests in France from 2026-11-14 to 2026-12-13, counted in all.", True),
        ("I found 5,881 mentions across 653 events in France in that time.", True),
        ("For France the total mentions sum is 5,881 across 653 events.", True),
        ("I found 653 mentions in France.", False),
        ("I found 535 events in France between 14 November and 13 December 2026.", False),
        ("On 14 November there were 140 events.", True),
        ("On 14 November there were 135 events.", False),
        ("On November 14 and 15 there were 275 events.", True),
        ("From 14 to 16 November there were 535 events.", True),
        ("Between 2026-11-14 and 2026-11-16 there were 535 events.", True),
        ("Between 2026-11-14 and 2026-11-16 there were 653 events.", False),
        ("The daily counts sum to 653, with a peak of 260 on 2026-11-16.", True),
        ("The daily counts were 140, 135, 260 and 118.", True),
        ("The number rose from 135 on 15 November to 260 the day after.", True),
        ("It rose by 125 from 15 to 16 November.", True),
        ("The busiest day had 260 events and the quietest 118.", True),
        ("The busiest day had 275 events.", False),
        ("On 20 November there were 260 events.", False),
        ("Germany had 653 events.", False),
    ],
)
def test_days(says: str, right: bool) -> None:
    assert kept(says, DAYS) is right


@pytest.mark.parametrize(
    ("says", "right"),
    [
        ("There were 310 protests.", True),
        ("There were 150 protests.", False),
        ("Protests (310) and fights (150) make 460 events.", True),
        ("CAMEO root code 19 (Fight) had 150 events.", True),
        ("Consultations came to 140, or 23% of 600.", True),
    ],
)
def test_kinds_of_events(says: str, right: bool) -> None:
    assert kept(says, KINDS) is right


def test_two_counts_side_by_side() -> None:
    """ "How many events in Ukraine and Russia?" is two calls, one for each country."""
    ukraine = table("day", {"2026-11-14": 300, "2026-11-15": 210}, country="Ukraine (UA)")
    russia = table("day", {"2026-11-14": 401, "2026-11-15": 108}, country="Russia (RU)")
    assert kept("Ukraine had 510 events and Russia 509.", ukraine, russia)
    assert kept("Together Ukraine and Russia had 1,019 events.", ukraine, russia)
    assert kept("On 14 November there were 401 events in Russia.", ukraine, russia)
    assert not kept("Ukraine had 509 events.", ukraine, russia)
    assert not kept("On 14 November there were 401 events in Ukraine.", ukraine, russia)


def test_a_figure_out_of_the_question_needs_the_right_row_too() -> None:
    asked = "Did India really have 780 events?"
    assert not kept("Yes, India had 780 events.", COUNTRIES, question=asked)
    assert kept("No, India had 774 events.", COUNTRIES, question=asked)


@pytest.mark.parametrize(
    "says",
    [
        "Encontr\u00e9 2.000 eventos en total.",
        "Ich habe 2.000 Ereignisse gefunden.",
        "Indien hatte 774 Ereignisse.",
        "J\u2019ai trouv\u00e9 2\u202f000 \u00e9v\u00e9nements.",
    ],
)
def test_answers_in_other_languages_are_not_taken_apart(says: str) -> None:
    """Their names of countries aren't known here, and they write figures in their own way."""
    assert kept(says, COUNTRIES)


@pytest.mark.parametrize("group_by", ["day", "month", "country", "root_code"])
def test_nothing_counted_is_an_answer_too(group_by: str) -> None:
    assert kept("I found no events in Chile in that time.", table(group_by, {}))
    assert not kept("I found 120 events in Chile in that time.", table(group_by, {}))


WITH_ARTICLES = json.dumps(
    {
        "counted": {
            "date_from": "2026-12-07",
            "date_to": "2026-12-13",
            "country": "all countries",
            "event_type": "all types",
            "actor": "all actors",
        },
        "group_by": "country",
        "buckets": [
            {"bucket": "United States (US)", "event_count": 160, "total_articles": 2261},
            {"bucket": "Israel (IL)", "event_count": 49, "total_articles": 891},
            {"bucket": "India (IN)", "event_count": 36, "total_articles": 333},
        ],
        "total_events": 717,
        "total_mentions": 9000,
        "more_buckets": True,
    }
)


@pytest.mark.parametrize(
    ("says", "right"),
    [
        ("The United States had 160 stories.", True),
        ("The United States had 2,261 stories.", False),
        ("The United States had 2,261 news items.", False),
        ("The countries with the most stories were the United States with 2,261.", False),
        ("The countries with the most stories were the United States with 160.", True),
        ("The countries with the most events were the United States with 2,261.", False),
        ("The top three by number of stories: United States (2,261).", False),
        ("The top three by stories were the United States (160), Israel (49), India (36).", True),
        ("The top three by stories were the United States (2,261), Israel (891).", False),
        ("Israel had more stories than India: 49 against 36.", True),
        ("The United States had 2,261 articles.", True),
        ("The United States had 160 articles.", False),
        ("The most articles came from the United States, with 2,261.", True),
        ("The United States had the most stories, 160, and 2,261 articles about them.", True),
    ],
)
def test_the_articles_about_stories_are_not_stories(says: str, right: bool) -> None:
    """Seen live on 30 December: "stories: 2,261 for the United States", where it was 160."""
    assert kept(says, WITH_ARTICLES) is right


def test_a_sentence_of_our_own_says_only_what_it_can() -> None:
    peru = table("day", {"2026-12-08": 1, "2026-12-10": 7}, country="Peru (PE)")
    said = in_words(peru, "How many stories are there about Peru?")
    assert said and said.startswith("Counted by code: 8 stories about Peru between ")
    every = json.loads(WITH_ARTICLES)
    question = "Which three countries had the most stories?"
    assert "Israel (49) and India (36)." in str(in_words(json.dumps(every), question))
    # another measure, the other end, or only a part of the events: that needs other words
    assert in_words(json.dumps(every), "Which country had the most articles?") is None
    assert in_words(json.dumps(every), "Which countries had the fewest stories?") is None
    every["counted"]["event_type"] = "14 (Protest)"
    assert in_words(json.dumps(every), question) is None
    assert in_words("no table", question) is None
