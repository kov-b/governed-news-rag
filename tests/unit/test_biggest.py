""" "What's the biggest story this week?" is answered from the counts, by code."""

from __future__ import annotations

from typing import Any

import pytest
from test_understanding import DECLINE, _ask, _Claude, _item, _Tools

from gdelt_intel.agent import Intent, biggest

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "question",
    [
        "What's the biggest story this week?",
        "what's the biggest story in the whole demo, by articles?",
        "What is the top story today?",
        "Which story was the most covered last week?",
        "main news from Peru in December",
        "Show me the top headlines from 7 to 13 December",
        "hi, what were the most reported stories in India and Pakistan?",
        "Biggest news right now?",
        "Give us the top story in the USA",
    ],
)
def test_it_is_asked_for(question: str) -> None:
    assert biggest.is_asked_for(question)


@pytest.mark.parametrize(
    "question",
    [
        "What's the biggest story about the strike in Kenya?",
        "What is the largest storage limit?",
        "Which country had the most reported stories?",
        "Why was that the biggest story this week?",
        "What did the main news sites say about the election?",
        "What's the biggest earthquake this week?",
        "Is there news about the main port?",
        "What isn't in the top news?",
        "What happened this week?",
        "Top story in the US?",  # the words don't name it as a country, and "us" isn't everybody
        "Top story in Europe?",
    ],
)
def test_with_anything_besides_it_is_another_question(question: str) -> None:
    assert not biggest.is_asked_for(question)


def _story(
    n: int, title: str, sites: int, articles: int, day: str = "2026-12-07"
) -> dict[str, Any]:
    number = f"00000000-0000-0000-0000-{n:012d}"
    return {
        "source_id": number,
        "doc_id": number,
        "tenant_id": "global_public",
        "access_role": "public",
        "cluster_id": f"cls_{n}",
        "event_date": day,
        "title": title,
        "num_sources": sites,
        "num_articles": articles,
    }


GOVERNMENT = _story(1, "Eisenkot says he has formed a new government \u2013", 13, 80)
AGAIN = _story(2, "Opposition leader Eisenkot formed a new government", 13, 74)
MOSQUE = _story(3, "Teenager kills one at a mosque in Milwaukee", 13, 61, "2026-12-12")
LAWYERS = _story(4, "Arkansas Suspends 82 Attorneys", 1, 270, "2026-12-09")


class _Counts(_Tools):
    """Names three stories, and beside them the one with the most articles."""

    async def call_tool(self, name: str, arguments: dict[str, Any], **_: Any) -> dict[str, Any]:
        self.calls.append((name, arguments))
        return {
            "counted": {k: arguments[k] for k in ("date_from", "date_to")},
            "buckets": [],
            "total_events": 675,
            "events": [],
            "most_reported": [GOVERNMENT, AGAIN, MOSQUE],
            "most_articles": LAWYERS,
        }


async def test_code_names_it_with_both_numbers_and_claude_is_not_asked() -> None:
    """The live page gave six dated headlines, and not which one is the biggest."""
    claude, tools = _Claude(Intent(task="timeline")), _Counts()
    result = await _ask("What's the biggest story this week?", claude, tools)
    assert result["answer"]["rendered_text"] == (
        "\u201cEisenkot says he has formed a new government\u201d was carried by the most news "
        "sites from 6 to 13 December: 13 sites, 80 articles. [1] By articles alone it is "
        "\u201cArkansas Suspends 82 Attorneys\u201d: 270 articles, all on one site. [2] Then "
        "\u201cTeenager kills one at a mosque in Milwaukee\u201d: 13 sites, 61 articles. [3]"
    )
    assert result["flags"]["answered_by"] == "code"
    assert [c["title"] for c in result["answer"]["citations"]] == [
        s["title"] for s in (GOVERNMENT, LAWYERS, MOSQUE)
    ]
    assert "CitationResponse" not in [name for name, _ in claude.requests]
    assert [name for name, _ in tools.calls] == ["query_event_metrics"]


async def test_who_asks_by_articles_hears_that_one_first() -> None:
    """The page called a tie of three stories with 10 articles "the most of any"."""
    question = "what's the biggest story in the whole demo, by articles?"
    result = await _ask(question, _Claude(Intent()), _Counts())
    first, second, *_ = result["answer"]["sentences"]
    assert "82 Attorneys\u201d has the most articles from" in first["text"]
    assert "Eisenkot" in second["text"] and "13 sites, 80 articles" in second["text"]


async def test_a_day_with_few_stories_and_a_place_without_any() -> None:
    class _Few(_Counts):
        async def call_tool(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            found = await super().call_tool(*args, **kwargs)
            stories = [LAWYERS, MOSQUE] if self.events else []
            return found | {"most_reported": [], "most_articles": None, "events": stories}

    few = await _ask(
        "Top story in the United States on 9 December?", _Claude(Intent()), _Few(events=2)
    )
    said = few["answer"]["rendered_text"]
    assert "sites on 9 December (United States): 13 sites, 61 articles." in said
    assert "By articles alone it is \u201cArkansas" in said
    none = await _ask("Top story in Peru on 9 December?", _Claude(Intent()), _Few(events=0))
    assert none["abstained"]


# ---------- what Claude says of stories ----------


@pytest.mark.parametrize(
    ("claude", "said"),
    [
        ("The biggest story this week was a strike.", "One story this week was a strike."),
        ("I found that the top story is a strike.", "I found that one story is a strike."),
        ("The most-covered headlines are about ports.", "Some of the headlines are about ports."),
        ("The main news is a strike.", "Some of the news is a strike."),
        # A figure doesn't make it true: there was one of 270
        ("A tie of three stories with 10 articles, the most of any.", ""),
        ("It has the most articles, with 10.", ""),
        # nothing of this ranks a story
        ("The largest port closed.", "The largest port closed."),
        ("Most of the coverage was calm.", "Most of the coverage was calm."),
    ],
)
def test_claude_does_not_call_a_story_the_biggest(claude: str, said: str) -> None:
    assert biggest.without_a_rank(claude, "Headline: a strike") == said


def test_what_a_source_says_itself_stays() -> None:
    said = "He called it the biggest story of his life."
    assert biggest.without_a_rank(said, 'Headline: "The biggest story of his life"') == said


async def test_an_answer_that_is_nothing_but_a_rank_is_none() -> None:
    news = _Tools([_item(source_type="gdelt_event", tenant_id="global_public", title="A strike")])
    question = "What is the biggest story about the strike in Kenya?"
    asked = await _ask(question, _Claude(Intent(), "The biggest story is a walkout."), news)
    assert asked["answer"]["sentences"][0]["text"] == "One story is a walkout."
    asked = await _ask(question, _Claude(Intent(), "It has the most articles of any."), news)
    assert asked["abstained"]
    assert asked["answer"]["rendered_text"].startswith(f"{DECLINE} {biggest.CANT_RANK}")


@pytest.mark.parametrize(
    ("title", "link", "headline"),
    [
        (
            "Eisenkot forms a government \u2013 Pottsville Republican Herald",
            "https://www.republicanherald.com/2026/x",
            "Eisenkot forms a government",
        ),
        ("Talks begin - and end", "https://news.example.org/x", "Talks begin - and end"),
        ("Port \u2013 Rubio", "", "Port \u2013 Rubio"),
        ("A \u201cwalkout\u201d in Lima", "", "A 'walkout' in Lima"),
    ],
)
def test_the_name_of_the_paper_is_no_part_of_the_headline(
    title: str, link: str, headline: str
) -> None:
    assert biggest._headline({"title": title, "source_uri": link}) == f"\u201c{headline}\u201d"
