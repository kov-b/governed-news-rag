""" "What's the biggest story this week?" Code says which, from the counts, and Claude isn't asked.

It is the first thing that many people ask. Claude got six dated headlines without their numbers, or
picked ten by their words, and called a story of 10 articles the biggest. There is one of 270. The
database knows how many news sites carried each story and how many articles they had, and nothing
else here can say what is big. A question with more in it, such as "the biggest story about the
strike in Kenya", goes on to the search.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Sequence
from typing import Any

from gdelt_intel.retrieval.query_parser import country_names, parse_query_filters

_STORY = r"(?:news )?(?:stor(?:y|ies)|news|headlines?|events?)"
_BIG = r"(?:biggest|top|main|largest|most[- ](?:covered|reported)|most widely (?:covered|reported))"
_ASKS = re.compile(rf"\b{_BIG} {_STORY}\b|\b{_STORY} (?:was|is|were|are|got) (?:the )?{_BIG}\b")
_COUNTRIES_NOT_STORIES = re.compile(r"\b(?:country|countries|place|places|nation|nations)\b")
#: All else that such a question may hold: a time, a place, and small words.
_BESIDES = frozenset(
    "a an the of in on at for from to and or by with this that these last past next few whole "
    "entire all day days week weeks month months today yesterday now right currently so far ever "
    "recent recently since between until during january february march april may june july august "
    "september october november december monday tuesday wednesday thursday friday saturday sunday "
    "what whats which is was were are s do does did you we have has had got know tell show give me "
    "name please pls hi hello hey ok okay there here demo data collection world global globally "
    "worldwide international overall article articles site sites newspapers papers media press "
    "coverage carried covered reported one single".split()
)
_BIG_WORDS = frozenset("biggest top main largest most widely story stories news headline".split())
_BIG_WORDS |= {"headlines", "event", "events"}


def is_asked_for(question: str) -> bool:
    """Whether this and nothing else is asked. One word more, and somebody means something else."""
    low = " ".join(question.lower().replace("\u2019", "'").split())
    low = re.sub(r"\b(give|show|tell) us\b", r"\1", low)  # and not "in the US", which is a place
    if not _ASKS.search(low) or _COUNTRIES_NOT_STORIES.search(low):
        return False
    rest = country_names().sub(" ", low)
    words = set(re.findall(r"[^\W\d_]+", re.sub(r"\b\d+(?:st|nd|rd|th)?\b", " ", rest)))
    return not words - _BESIDES - _BIG_WORDS


def days_asked_for(question: str, today: dt.date) -> tuple[dt.date, dt.date] | None:
    """The days that the question names itself. Without any, all days are meant."""
    found = parse_query_filters(question, reference_date=today)
    if found.date_from is None:
        return None
    return found.date_from, min(found.date_to or found.date_from, max(today, found.date_from))


_WORDS = re.compile(r"[^\W\d_]{6,}")


def _same_story(one: dict[str, Any], other: dict[str, Any]) -> bool:
    """Three of the first ten were about the same new government."""
    words = [set(_WORDS.findall(str(x["title"]).lower())) for x in (one, other)]
    return one["event_date"] == other["event_date"] and len(words[0] & words[1]) > 1


def _headline(story: dict[str, Any]) -> str:
    title = " ".join(str(story["title"]).split()).strip(" -\u2013\u2014|")
    return "\u201c" + title.replace("\u201c", "'").replace("\u201d", "'") + "\u201d"


def _numbers(story: dict[str, Any]) -> str:
    sites, articles = int(story["num_sources"]), int(story["num_articles"])
    many = f"{articles:,} article{'' if articles == 1 else 's'}"
    if sites == 1:
        return f"{many}, all on one news site" if articles > 1 else f"{many} on one news site"
    return f"{sites:,} news sites, {many}"


_A_RANK = re.compile(rf"\b(?:the |its |their )?{_BIG} ({_STORY})\b", re.IGNORECASE)
_THE_MOST = re.compile(
    r"\bthe most (?:articles?|coverage|sources|(?:news )?sites)\b|\bmost of any\b"
    r"|\bmore (?:articles|coverage) than any\b",
    re.IGNORECASE,
)
CANT_RANK = (
    "I can't tell which of these stories is the biggest. \u201cWhat's the biggest story this "
    "week?\u201d is a question that the counts can answer."
)


def without_a_rank(sentence: str, sources: str) -> str:
    """What Claude says of a story, without calling it the biggest: it sees a few stories and no
    numbers, and named one of 10 articles "the most of any". Empty where nothing else is said. What
    a source says in the same words stays."""
    known = sources.lower()
    if any(m.group(0).lower() not in known for m in _THE_MOST.finditer(sentence)):
        return ""

    def modest(m: re.Match[str]) -> str:
        if m.group(0).lower() in known:
            return m.group(0)
        one = m.group(1).lower().endswith(("story", "headline", "event"))
        said = f"one {m.group(1)}" if one else f"some of the {m.group(1)}"
        return said[:1].upper() + said[1:] if m.group(0)[:1].isupper() else said

    return _A_RANK.sub(modest, sentence)


def said(
    counted: Sequence[dict[str, Any]], *, when: str, where: str, by_articles: bool
) -> list[tuple[str, dict[str, Any]]]:
    """The answer, a sentence for each story with the story itself. Nothing if there is none."""
    every = [e for c in counted for e in (c.get("most_reported") or c.get("events") or [])]
    most = [c["most_articles"] for c in counted if c.get("most_articles")]
    by_sites = sorted(every, key=lambda e: (-e["num_sources"], -e["num_articles"], e["event_date"]))
    if not by_sites:
        return []
    first = by_sites[0]
    # the story with the most articles may stand on a single site, and says something else
    loudest = max([*most, *every], key=lambda e: (e["num_articles"], e["num_sources"]))
    of_these = f"Of the news here {when}{where},"
    carried = f"{_headline(first)} was carried by the most news sites: {_numbers(first)}."
    if loudest["source_id"] == first["source_id"]:
        told = [(f"{of_these} {carried} It has the most articles as well.", first)]
    elif by_articles:
        most_of = f"{_headline(loudest)} has the most articles: {_numbers(loudest)}."
        told = [(f"{of_these} {most_of}", loudest), (carried, first)]
    else:
        alone = f"By articles alone it is {_headline(loudest)}: {_numbers(loudest)}."
        told = [(f"{of_these} {carried}", first), (alone, loudest)]
    named = [first, loudest]
    for story in by_sites:
        if len(named) == 5:
            break
        if not any(_same_story(story, known) or story is known for known in named):
            named.append(story)
            told.append((f"Then {_headline(story)}: {_numbers(story)}.", story))
    return told
