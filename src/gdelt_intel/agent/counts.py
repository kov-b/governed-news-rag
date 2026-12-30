"""Which figures of a sentence follow from what the count tool returned?

The tool gives a table: so many events for each country, day or kind of event. A sentence that names
one row has to give the figure of that row. Before, any sum or difference of two counts would do. In
a table of 50 countries that let through most wrong figures, and a right total of three countries
was taken out, because it added up more than two.

So a sentence is read for what it names. From there only this follows: the row's own figure, the sum
of the rows it names or of the days it spans, and a total, share, average or comparison where its
words say so. A figure that is the sum of two rows nobody mentioned is nobody's figure.
"""

from __future__ import annotations

import datetime as dt
import itertools
import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from gdelt_intel.ingestion.reference import load_reference_tables
from gdelt_intel.retrieval.query_parser import _COUNTRY_ALIASES, _MONTHS

#: What Claude calls each kind of event (CAMEO root codes), besides its number.
_KINDS = {
    "01": r"public statement|statements?\b",
    "02": r"appeal",
    "03": r"intent to cooperat|express intent",
    "04": r"consult",
    "05": r"diplomatic(?:ally)? cooperat",
    "06": r"material(?:ly)? cooperat",
    "07": r"\baid\b",
    "08": r"yield",
    "09": r"investigat",
    "10": r"demand",
    "11": r"disapprov",
    "12": r"reject",
    "13": r"threat",
    "14": r"protest|demonstrat",
    "15": r"(?:force|military|police) posture",
    "16": r"reduc\w+ relations",
    "17": r"coer[cs]",
    "18": r"assault",
    "19": r"\bfight",
    "20": r"mass violence",
}
_FIGURE = re.compile(
    r"(?<![\w.,-])(\d[\d,]*(?:\.\d+)?)(?![\w-]|[.,]\d)(\s*(?:%|per ?cent\b|prozent\b))?", re.I
)
_ISO = re.compile(r"\b20\d\d-\d\d-\d\d\b")
_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
_LINK = r"(?:,\s*(?:and\s+)?|\s+and\s+|\s*(?:to|until|till|through|[-\u2013])\s*)"
_DAYS_FIRST = re.compile(
    rf"\b((?:\d{{1,2}}{_LINK}){{0,8}}\d{{1,2}})\s+({_MONTH})\b(?:,?\s+(20\d\d))?", re.I
)
_MONTH_FIRST = re.compile(
    rf"\b({_MONTH})\s+((?:\d{{1,2}}{_LINK}){{0,8}}\d{{1,2}})\b(?!\s*(?:events?|mentions?|%))(?:,?\s+(20\d\d))?",
    re.I,
)
_SPAN = re.compile(
    r"(20\d\d-\d\d-\d\d)\s*(?:to|until|till|through|up to|[-\u2013/])\s*(20\d\d-\d\d-\d\d)"
    r"|\bbetween\s+(20\d\d-\d\d-\d\d)\s+and\s+(20\d\d-\d\d-\d\d)",
    re.I,
)

_TOTAL = re.compile(
    r"\b(?:total|totals|overall|altogether|in all|worldwide|all (?:countries|events|kinds|types)"
    r"|sum(?:s|med)?)\b",
    re.I,
)
_COMPARED = re.compile(
    r"\b(?:more|fewer|less|than|differ\w*|ahead|behind|gap|rise|rises|rose|risen|fell|fall\w*|drop\w*"
    r"|increas\w*|decreas\w*|higher|lower|up|down|compared|apart|margin|grew|times)\b",
    re.I,
)
_REST = re.compile(r"\b(?:others?|rest|remaining|everywhere else|elsewhere)\b", re.I)
_AVERAGE = re.compile(r"\b(?:average\w*|mean|per day|a day|per country|daily|each day)\b", re.I)
_ONE_OF_THEM = re.compile(
    r"\b(?:highest|lowest|most|fewest|least|peak\w*|busiest|quietest|largest|smallest|maximum|minimum"
    r"|max|min|single|daily|each|every|another|other|next|second|third|followed|leading|top|one)\b",
    re.I,
)
_NUMBERS = {w: n for n, w in enumerate("two three four five six seven eight nine ten".split(), 2)}
_TOP = re.compile(
    rf"\b(?:top|first|largest|biggest|busiest|leading|highest)\s+(\d{{1,2}}|{'|'.join(_NUMBERS)})\b"
    rf"|\b(\d{{1,2}}|{'|'.join(_NUMBERS)})\s+(?:\w+\s+){{0,2}}with the most\b"
    rf"|\b(\d{{1,2}}|{'|'.join(_NUMBERS)})\s+(?:busiest|largest|biggest|leading|highest)\b",
    re.I,
)
_ABOUT = re.compile(
    r"\b(?:about|around|roughly|nearly|almost|some|over|under|approximately"
    r"|(?:more|less|fewer) than)"
    r"\s+(?:a total of\s+)?$",
    re.I,
)
_NEXT_DAY = re.compile(r"\b(?:the )?(?:next day|day after|following day)\b", re.I)
_DAY_BEFORE = re.compile(r"\b(?:the )?(?:day before|previous day)\b", re.I)
_ENGLISH = re.compile(
    r"\b(?:the|of|events?|and|were|had|found|it|from|by|there|with|on|is|are|this|that|i)\b", re.I
)
_CLAUSE = re.compile(r",(?!\d)|[;:]|\s(?:and|while|but|whereas|compared)\s", re.I)


#: "774 of the 2,000", and not "a peak of 260"
_OF_ALL = re.compile(
    r"(?<!peak )(?<!high )(?<!low )(?<!maximum )(?<!minimum )(?<!count )(?<!number )(?<!total )"
    r"(?<!sum )\b(?:of|among)\s+(?:(?:the|all|a total of)\s+)?$",
    re.I,
)


#: "774 disapproval events", and not "a sum of 5,033 across 484 events"
_WHAT = re.compile(
    r"\s*(?:(?!across|in|for|with|from|and|of|to|over)[a-z-]+\s+){0,3}?"
    r"(events?|mentions?|articles?|times|stor(?:y|ies)|news items?)\b",
    re.I,
)
#: "the most stories were the United States with 2,261": the noun stands before the figure
_WHAT_BEFORE = re.compile(
    r"\b(?:most|fewest|more|fewer|number of|many|by)\s+(?:\w+\s+){0,2}?"
    r"(events?|mentions?|articles?|stor(?:y|ies)|news items?)\b",
    re.I,
)


def _measure_of(noun: str) -> str:
    """A story here is one event of the count tool. Its articles are the reports about it."""
    word = noun.lower().rstrip("s")
    return f"{word}s" if word in {"event", "mention", "article", "time"} else "events"


@dataclass(frozen=True)
class Table:
    """One answer of the count tool. Rows and filters are named the same way: "IN", "14", a day."""

    group_by: str
    rows: dict[str, dict[str, float]]
    total: dict[str, float]
    country: str
    kind: str
    first: str
    last: str
    of_an_actor: bool

    @property
    def days(self) -> int:
        try:
            return (dt.date.fromisoformat(self.last) - dt.date.fromisoformat(self.first)).days + 1
        except ValueError:
            return 0


def _code(label: str) -> str:
    """ "India (IN)" and "IN" are IN. "all countries" is nothing."""
    found = re.search(r"\(([A-Z]{2})\)$", label) or re.fullmatch(r"([A-Z]{2}|\d{2})\b.*", label)
    return found[1] if found else ""


@lru_cache(maxsize=64)
def read(text: str) -> Table | None:
    """The table in the words of a passage, or nothing if it is none."""
    try:
        said: dict[str, Any] = json.loads(text)
        counted = said.get("counted") or {}
        group = str(said.get("group_by") or "")
        rows = {
            (_code(str(b["bucket"])) or str(b["bucket"]))
            if group == "country"
            else str(b["bucket"]): {
                "events": b.get("event_count"),
                "mentions": b.get("total_mentions"),
                "articles": b.get("total_articles"),
                "tone": b.get("mean_tone"),
                "goldstein": b.get("mean_goldstein"),
            }
            for b in said.get("buckets") or []
            if "bucket" in b
        }
    except (ValueError, AttributeError, TypeError):
        return None
    if "total_events" not in said:
        return None
    total = {"events": said.get("total_events"), "mentions": said.get("total_mentions")}
    if not said.get("more_buckets") and rows:
        total["articles"] = sum(r["articles"] or 0 for r in rows.values())
    days = (sorted(rows) if group == "day" else []) or [""]
    return Table(
        group_by=group,
        rows={k: {m: float(v) for m, v in r.items() if v is not None} for k, r in rows.items()},
        total={m: float(v) for m, v in total.items() if v is not None},
        country=_code(str(counted.get("country") or "")),
        kind=_code(str(counted.get("event_type") or "")),
        first=str(counted.get("date_from") or days[0]),
        last=str(counted.get("date_to") or days[-1]),
        of_an_actor=str(counted.get("actor") or "").startswith("only"),
    )


@lru_cache(maxsize=1)
def _countries() -> tuple[dict[str, str], re.Pattern[str]]:
    """Every country's name, "Georgia" and "Chad" too: here a figure stands beside it."""
    names = {
        n.strip().lower(): c for c, n in load_reference_tables().iso2_to_name.items() if n.strip()
    }
    names |= _COUNTRY_ALIASES
    longest_first = sorted(names, key=len, reverse=True)
    return names, re.compile(
        r"(?<!\w)(" + "|".join(re.escape(n) for n in longest_first) + r")(?!\w)", re.I
    )


def _iso_days(sentence: str, year: str) -> str:
    """ "14, 15 and 16 November" and "November 14 to 16" with each day written as 2026-11-14."""

    def each(days: str, month: str, y: str | None) -> str:
        number = _MONTHS[month.lower()]
        return re.sub(r"\d{1,2}", lambda d: f"{y or year}-{number:02d}-{int(d[0]):02d}", days)

    sentence = re.sub(r"\b(\d{1,2})(?:st|nd|rd|th)\b", r"\1", sentence)
    sentence = _DAYS_FIRST.sub(lambda m: each(m[1], m[2], m[3]), sentence)
    return _MONTH_FIRST.sub(lambda m: each(m[2], m[1], m[3]), sentence)


def _named(sentence: str, tables: Sequence[Table]) -> list[tuple[int, str]]:
    """The countries, kinds of event and days of a sentence, with their places in it."""
    names, pattern = _countries()
    found = [(m.start(), names[m[1].lower()]) for m in pattern.finditer(sentence)]
    codes = {k for t in tables if t.group_by == "country" for k in t.rows}
    codes |= {t.country for t in tables} - {""}
    found += [(m.start(), m[0]) for m in re.finditer(r"\b[A-Z]{2}\b", sentence) if m[0] in codes]
    found += [(m.start(), m[0]) for m in _ISO.finditer(sentence)]
    if any(t.group_by == "root_code" for t in tables):
        for code, words in _KINDS.items():
            found += [(m.start(), code) for m in re.finditer(words, sentence, re.I)]
        coded = r"\b(?:code|type|cameo|root)\s+(\d\d)\b"
        found += [(m.start(), m[1]) for m in re.finditer(coded, sentence, re.I)]
    for t in tables:
        if t.group_by == "month":
            for month in t.rows:
                word = [w for w, n in _MONTHS.items() if n == int(month[5:7])]
                either = "|".join([re.escape(month), *word])
                found += [
                    (m.start(), month) for m in re.finditer(rf"\b(?:{either})\b", sentence, re.I)
                ]
    once: dict[str, int] = {}
    for at, name in sorted(found):
        once.setdefault(name, at)
    return [(at, name) for name, at in once.items()]


@dataclass
class _Allowed:
    """What a sentence may say, for each measure ("events", "mentions")."""

    figures: list[tuple[str, float]]
    shares: list[float]

    def take(self, values: Iterable[tuple[str, float]]) -> None:
        self.figures.extend(values)


def _sum(rows: Iterable[dict[str, float]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for row in rows:
        for m in ("events", "mentions", "articles"):
            if m in row:
                out[m] = out.get(m, 0.0) + row[m]
    return out


def _compare(
    a: dict[str, float], b: dict[str, float]
) -> tuple[list[tuple[str, float]], list[float]]:
    """How far apart two rows are, and by how much in percent."""
    both = [(m, a[m], b[m]) for m in ("events", "mentions", "articles") if m in a and m in b]
    times = [("times", x / y) for _, p, q in both for x, y in ((p, q), (q, p)) if y]
    percent = [
        100 * f
        for _, p, q in both
        for x, y in ((p, q), (q, p))
        if y
        for f in (x / y, abs(x - y) / y)
    ]
    return [(m, abs(x - y)) for m, x, y in both] + times, percent


def _shares(part: dict[str, float], whole: dict[str, float]) -> list[float]:
    return [100 * part[m] / whole[m] for m in ("events", "mentions") if m in part and whole.get(m)]


def _things(sentence: str, tables: Sequence[Table]) -> tuple[list[dict[str, float]], bool]:
    """The rows a sentence speaks of, and whether it names something that was never counted."""
    named = _named(sentence, tables)
    words = {name for _, name in named}
    mine = [t for t in tables if t.country and t.country in words] or list(tables)
    spans = [(m[1] or m[3], m[2] or m[4]) for m in _SPAN.finditer(sentence)]
    ends = {day for span in spans for day in span}
    things: list[dict[str, float]] = []
    known: set[str] = set()
    for t in mine:
        if t.country in words:
            known.add(t.country)
        rows = []
        for _, name in named:
            if name in t.rows and name not in ends:
                rows.append(t.rows[name])
                known.add(name)
        order = sorted(t.rows) if t.group_by == "day" else []
        for first, last in spans if order else []:
            inside = [d for d in order if first <= d <= last]
            known |= {first, last}
            if (first > t.first or last < t.last) and inside:
                rows.append(_sum(t.rows[d] for d in inside))
                if _COMPARED.search(sentence):
                    rows += [t.rows[d] for d in (first, last) if d in t.rows]
        for step, asked in ((1, _NEXT_DAY), (-1, _DAY_BEFORE)):
            for day in [n for _, n in named if n in order] if asked.search(sentence) else []:
                beside = str(dt.date.fromisoformat(day) + dt.timedelta(days=step))
                rows += [t.rows[beside]] if beside in t.rows else []
        # "Ukraine had 510 events": the country is the filter of a whole table
        if not rows and len(tables) > 1 and t.country in words:
            rows.append(t.total)
        things += rows
    counted = {n for n in words if not _ISO.fullmatch(n) or any(t.group_by == "day" for t in mine)}
    inside_range = {n for n in counted if any(t.first <= n <= t.last for t in mine) and n in ends}
    stranger = bool(counted - known - inside_range) and not any(t.of_an_actor for t in tables)
    return things, stranger


def _follows(sentence: str, tables: Sequence[Table]) -> _Allowed:
    """Everything that a sentence may say, by what it names and how it words it."""
    allowed = _Allowed([], [])
    things, stranger = _things(sentence, tables)
    words = {name for _, name in _named(sentence, tables)}
    mine = [t for t in tables if t.country and t.country in words] or list(tables)
    whole = _sum(t.total for t in mine)
    together = _sum(things)
    for thing in things:
        allowed.take(thing.items())
        allowed.shares += _shares(thing, whole)
    if len(things) > 1:
        allowed.take(together.items())
        allowed.shares += _shares(together, whole)
        # two that are listed together, beside a third: "the US and India had 1,554, Kenya 203"
        for clause in re.split(
            r"[,;](?!\d)(?!\s*(?:and\b|[A-Z]))|,\s+(?=[A-Z][a-z]+ \d)", sentence
        ):
            part, _ = _things(clause, tables)
            if 1 < len(part) < len(things):
                allowed.take(_sum(part).items())
        for a, b in itertools.combinations(things, 2):
            apart, percent = _compare(a, b)
            if _COMPARED.search(sentence):
                allowed.take(apart)
                allowed.shares += percent
    if things and _REST.search(sentence):
        rest = {m: whole[m] - n for m, n in together.items() if m in whole}
        allowed.take(rest.items())
        allowed.shares += _shares(rest, whole)
    days = max((t.days for t in mine), default=0)
    if _AVERAGE.search(sentence):
        for per in {days, *(len(t.rows) for t in mine)} - {0}:
            allowed.take((m, n / per) for m, n in whole.items())
    for t in mine:
        ranked = sorted(t.rows.values(), key=lambda r: -r.get("events", 0))
        for m in _TOP.finditer(sentence):
            n = m[1] or m[2] or m[3]
            top = _sum(ranked[: _NUMBERS.get(n.lower()) or int(n)])
            allowed.take(top.items())
            allowed.shares += _shares(top, whole)
        if not things and not stranger and _ONE_OF_THEM.search(sentence):
            for each in t.rows.values():
                allowed.take(each.items())
                allowed.shares += _shares(each, whole)
    if not things and not stranger:
        for t in mine:
            allowed.take(t.total.items())
        allowed.take(whole.items())
        for one, other in itertools.combinations(mine, 2) if _COMPARED.search(sentence) else []:
            allowed.take(_compare(one.total, other.total)[0])
    return allowed


def _fits(figure: str, percent: bool, before: str, after: str, allowed: _Allowed) -> bool:
    value = float(figure.replace(",", ""))
    digits = len(figure.split(".")[1]) if "." in figure else 0
    half = 0.5 * 10**-digits + 1e-9
    if percent:
        return any(abs(share - value) <= half for share in allowed.shares)
    noun = _WHAT.match(after)
    if noun is None and (earlier := list(_WHAT_BEFORE.finditer(before))):
        noun = earlier[-1]
    unit = _measure_of(noun[1]) if noun else ""
    round_number = len(figure) - len(figure.rstrip("0")) if not digits else 0
    for measure, n in allowed.figures:
        if unit and measure != unit and measure in ("events", "mentions", "articles", "times"):
            continue
        if measure == "times" and unit != "times":
            continue
        if abs(abs(n) - value) <= half:
            return True
        if (
            round_number
            and _ABOUT.search(before)
            and abs(n - value) < min(10**round_number, 0.1 * n)
        ):
            return True
    return False


def _one_each(sentence: str, tables: Sequence[Table]) -> bool | None:
    """ "India had 774 events and Israel 780": where each part names one row and gives one figure,
    the figure belongs to that row. None where a sentence isn't built like that."""
    by_day = any(t.group_by == "day" for t in tables)
    for m in _SPAN.finditer(sentence):
        first, last = m[1] or m[3], m[2] or m[4]
        if by_day and any(first > t.first or last < t.last for t in tables):
            return None
    named = 0
    # "between 14 November and 3 December" is one time, and its "and" joins no two parts
    for clause in _CLAUSE.split(_SPAN.sub(" ", sentence)):
        things, _ = _things(clause, tables)
        figures = [m for m in _FIGURE.finditer(_ISO.sub(" ", clause)) if not m[2]]
        if not things:
            continue
        if len(things) != 1 or len(figures) != 1 or _COMPARED.search(clause):
            return None
        named += 1
        f, bare = figures[0], _ISO.sub(" ", clause)
        own = _Allowed(list(things[0].items()), [])
        whole = _Allowed([(m, n) for t in tables for m, n in t.total.items()], [])
        around = bare[: f.start()], bare[f.end() :]
        right = _fits(f[1], False, *around, own)
        if not right and not (_OF_ALL.search(around[0]) and _fits(f[1], False, *around, whole)):
            return False
    return True if named > 1 else None


_NUMBER_WORDS = {
    w: n for n, w in enumerate("two three four five six seven eight nine ten".split(), 2)
}
_HOW_MANY_PLACES = re.compile(
    rf"\b(?:top\s+)?({'|'.join(_NUMBER_WORDS)}|\d{{1,2}})\s+(?:countries|places|nations|states)\b",
    re.I,
)
#: Another measure than the number of stories, or the other end of the list
_OTHERWISE = re.compile(
    r"\b(?:fewest|least|articles?|mentions?|reports?|coverage|tone|goldstein|share|percent)\b|%",
    re.I,
)


def in_words(text: str, question: str) -> str | None:
    """What a table says, in a sentence of our own. For when Claude's had figures of something else.

    Only the two simplest: how many stories about a country, and which countries had the most.
    """
    table = read(text)
    if table is None or _OTHERWISE.search(question):
        return None
    counted = json.loads(text)["counted"]
    if (counted.get("event_type"), counted.get("actor")) != ("all types", "all actors"):
        return None  # "only protests": they would be told as all stories
    try:
        first, last = dt.date.fromisoformat(table.first), dt.date.fromisoformat(table.last)
    except ValueError:
        return None
    said = json.loads(text)

    def name(label: str) -> str:
        plain = re.sub(r"\s*\([A-Z]{2}\)$", "", label)
        return f"the {plain}" if plain.startswith("United ") else plain

    start = f"{first.day} {first:%B}" + (f" {first.year}" if first.year != last.year else "")
    when = f"between {start} and {last.day} {last:%B %Y}"
    if table.country:
        n = int(table.total.get("events", 0))
        about = name(str(said["counted"]["country"]))
        return f"Counted by code: {n:,} {'story' if n == 1 else 'stories'} about {about} {when}."
    if table.group_by != "country":
        return None
    known = [b for b in said["buckets"] if _code(str(b["bucket"]))]
    asked = _HOW_MANY_PLACES.search(question)
    number = (_NUMBER_WORDS.get(asked[1].lower()) or int(asked[1])) if asked else 5
    top = [
        f"{name(str(b['bucket']))} ({int(b['event_count']):,})" for b in known[: min(number, 10)]
    ]
    if len(top) < 2:
        return None
    return (
        f"Counted by code: {when}, the countries with the most stories were "
        f"{', '.join(top[:-1])} and {top[-1]}."
    )


def as_in_english(sentence: str) -> str:
    """ "2.000 eventos" and "4,5 %" the way the rest of the check writes them. An English sentence
    stays as it is."""
    if _ENGLISH.search(sentence):
        return sentence
    sentence = re.sub(r"(?<=\d)[\u00a0\u202f ](?=\d{3}(?!\d))", "", sentence)
    sentence = re.sub(
        r"(?<![\d.])\d{1,3}(?:\.\d{3})+(?![\d.])", lambda m: m[0].replace(".", ""), sentence
    )
    return re.sub(r"(\d),(\d{1,2})(?!\d)", r"\1.\2", sentence)


def backed(sentence: str, tables: Sequence[Table]) -> set[str]:
    """The figures of a sentence that follow from the tables, written without commas."""
    if not tables:
        return set()
    year = next((t.last[:4] for t in tables if t.last), "")
    said = _iso_days(sentence, year)
    out = {n.replace(",", "") for n in _spans_of_time(tables)}
    if not _ENGLISH.search(sentence):
        # names of countries aren't known in other languages: any figure of one row, and a total
        rows = [r for t in tables for r in (*t.rows.values(), t.total)]
        whole = _sum(t.total for t in tables)
        allowed = _Allowed(
            [i for r in (*rows, whole) for i in r.items()],
            [s for r in rows for s in _shares(r, whole)],
        )
    else:
        allowed = _follows(said, tables)
        if _one_each(said, tables) is False:
            allowed = _Allowed([], [])
    bare = _ISO.sub(lambda m: "\u2022" * len(m[0]), said)
    for m in _FIGURE.finditer(bare):
        before, after = bare[: m.start()], bare[m.end() :]
        if _fits(m[1], bool(m[2]), before, after, allowed) or _is_the_whole(
            m, before, after, tables, said
        ):
            out.add(m[1].replace(",", ""))
    return out


def _is_the_whole(
    m: re.Match[str], before: str, after: str, tables: Sequence[Table], said: str
) -> bool:
    """ "Of the 2,000 events, 774 were in India", and "2,000 in total, and India had 774"."""
    whole = _Allowed(
        [i for t in tables for i in t.total.items()] + list(_sum(t.total for t in tables).items()),
        [],
    )
    if m[2] or not _fits(m[1], False, before, after, whole):
        return False
    if _OF_ALL.search(before):
        return True
    start = max((c.end() for c in _CLAUSE.finditer(before)), default=0)
    end = next((c.start() for c in _CLAUSE.finditer(after)), len(after))
    clause = said[start : m.end() + end]
    things, stranger = _things(clause, tables)
    return bool(_TOTAL.search(clause)) and not things and not stranger


def _spans_of_time(tables: Sequence[Table]) -> set[str]:
    """ "Over 20 days", "in 50 countries": how much was looked at."""
    return {str(n) for t in tables for n in (t.days, len(t.rows)) if n < 100}
