"""Deterministic date-window and ISO2 country filter parser for retrieval queries."""

from __future__ import annotations

import calendar
import datetime as dt
import math
import re
from functools import lru_cache

from pydantic import BaseModel, Field

from gdelt_intel.clock import Clock, SystemClock
from gdelt_intel.ingestion.reference import load_reference_tables

_SYSTEM_CLOCK = SystemClock()

_MONTHS: dict[str, int] = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

# Explicit aliases, demonyms, and unambiguous multi-word names -> ISO2
_COUNTRY_ALIASES: dict[str, str] = {
    "united states": "US",
    "u.s.": "US",
    "u.s.a.": "US",
    "usa": "US",
    "american": "US",
    "americans": "US",
    "united kingdom": "GB",
    "u.k.": "GB",
    "britain": "GB",
    "great britain": "GB",
    "british": "GB",
    "uk": "GB",
    "south korea": "KR",
    "republic of korea": "KR",
    "south korean": "KR",
    "north korea": "KP",
    "dprk": "KP",
    "north korean": "KP",
    "democratic republic of the congo": "CD",
    "dr congo": "CD",
    "drc": "CD",
    "kinshasa": "CD",
    "republic of the congo": "CG",
    "congo-brazzaville": "CG",
    "brazzaville": "CG",
    "republic of georgia": "GE",
    "tbilisi": "GE",
    "russia": "RU",
    "russian": "RU",
    "russia's": "RU",
    "china": "CN",
    "chinese": "CN",
    "india": "IN",
    "indian": "IN",
    "turkey": "TR",
    "turkiye": "TR",
    "türkiye": "TR",
    "turkish": "TR",
    "poland": "PL",
    "polish": "PL",
    "spain": "ES",
    "spanish": "ES",
    "mexico": "MX",
    "mexican": "MX",
    "kenya": "KE",
    "kenyan": "KE",
    "thailand": "TH",
    "thai": "TH",
    "netherlands": "NL",
    "the netherlands": "NL",
    "dutch": "NL",
    "japan": "JP",
    "japanese": "JP",
    "germany": "DE",
    "german": "DE",
    "france": "FR",
    "french": "FR",
    "pakistan": "PK",
    "pakistani": "PK",
    "israel": "IL",
    "israeli": "IL",
    "ukraine": "UA",
    "ukrainian": "UA",
    "brazil": "BR",
    "brazilian": "BR",
    "canada": "CA",
    "canadian": "CA",
    "australia": "AU",
    "australian": "AU",
    "singapore": "SG",
    "singaporean": "SG",
    "south africa": "ZA",
    "south african": "ZA",
    "taiwan": "TW",
    "taiwanese": "TW",
    "iran": "IR",
    "iranian": "IR",
    "iraq": "IQ",
    "iraqi": "IQ",
    "egypt": "EG",
    "egyptian": "EG",
    "saudi arabia": "SA",
    "saudi": "SA",
    "vietnam": "VN",
    "vietnamese": "VN",
    "philippines": "PH",
    "philippine": "PH",
    "indonesia": "ID",
    "indonesian": "ID",
    "argentina": "AR",
    "colombia": "CO",
    "chile": "CL",
    "nigeria": "NG",
    "nigerian": "NG",
    "ethiopia": "ET",
    "ethiopian": "ET",
    "greece": "GR",
    "greek": "GR",
    "italy": "IT",
    "italian": "IT",
    "sweden": "SE",
    "swedish": "SE",
    "norway": "NO",
    "norwegian": "NO",
    "finland": "FI",
    "finnish": "FI",
    "switzerland": "CH",
    "swiss": "CH",
    "belgium": "BE",
    "belgian": "BE",
    "austria": "AT",
    "austrian": "AT",
    "portugal": "PT",
    "portuguese": "PT",
    "myanmar": "MM",
    "burma": "MM",
    "uae": "AE",
    "united arab emirates": "AE",
    "south sudan": "SS",
    "syria": "SY",
    "syrian": "SY",
    "lebanon": "LB",
    "lebanese": "LB",
    "malta": "MT",
    "maltese": "MT",
    "iceland": "IS",
    "icelandic": "IS",
    "uruguay": "UY",
    "uruguayan": "UY",
    "bhutan": "BT",
    "luxembourg": "LU",
    "paraguay": "PY",
    "oman": "OM",
}

# Names skipped from automatic ISO2 table lookup because of geographic/US-state ambiguity
_AMBIGUOUS_SKIP = frozenset({"georgia", "congo", "jersey", "chad", "jordan"})
#: Names with a country in them that isn't meant. New Mexico got the news of Mexico, because what
#: the words say goes before what Claude reads. With the country they lie in, or none.
#: What counts is where GDELT files the news, not the map: 4 of the 7 stories about Northern Ireland
#: in the demo are under GB, and the bomb alerts under Donegal, in Ireland.
_NOT_THAT_COUNTRY: dict[str, str | None] = {
    "new mexico": None,
    "gulf of mexico": None,
    "indian ocean": None,
    "south china sea": None,
    "east china sea": None,
    "sea of japan": None,
    "northern ireland": "GB IE",
    "inner mongolia": "CN",
}

# Uppercase non-country abbreviations never to coerce from standalone context phrases
_ISO2_STOPWORDS = frozenset(
    {
        "AI",
        "AM",
        "DC",
        "EU",
        "FY",
        "GQ",
        "HQ",
        "ID",
        "IO",
        "IT",
        "ML",
        "NO",
        "NY",
        "OK",
        "OR",
        "PM",
        "PR",
        "QA",
        "RL",
        "SLA",
        "TX",
        "UN",
    }
)


class QueryFilters(BaseModel):
    """Structured temporal and ISO2 geographic filters parsed deterministically from query."""

    date_from: dt.date | None = None
    date_to: dt.date | None = None
    countries: list[str] = Field(default_factory=list)
    root_code: str | None = None
    notes: list[str] = Field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return self.date_from is None and self.date_to is None and not self.countries


@lru_cache(maxsize=1)
def _country_name_lookup() -> tuple[dict[str, str], frozenset[str], re.Pattern[str]]:
    refs = load_reference_tables()
    mapping: dict[str, str] = {}
    for iso2, name in refs.iso2_to_name.items():
        clean = name.strip().lower()
        if not clean or clean in _AMBIGUOUS_SKIP:
            continue
        mapping[clean] = iso2.upper()
    mapping.update(_COUNTRY_ALIASES)
    # The longest name wins, so these are found before the country inside them.
    mapping.update({name: inside or "" for name, inside in _NOT_THAT_COUNTRY.items()})

    keys = sorted(mapping.keys(), key=len, reverse=True)
    pattern = re.compile(
        r"(?<!\w)(" + "|".join(re.escape(k) for k in keys) + r")(?!\w)",
        re.IGNORECASE,
    )
    valid_iso2 = frozenset(k.upper() for k in refs.iso2_to_name)
    return mapping, valid_iso2, pattern


def country_names() -> re.Pattern[str]:
    """Finds the names of countries and peoples in a text."""
    return _country_name_lookup()[2]


def _safe_date(year: int, month: int, day: int) -> dt.date | None:
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


_A_DAY = re.compile(
    rf"(?<![\w-])(?P<y>20\d\d)-(?P<m>\d\d)-(?P<d>\d\d)(?![\w-])"
    rf"|\b(?P<d1>3[01]|29) (?P<m1>{'|'.join(_MONTHS)})(?:,? (?P<y1>20\d\d))?\b"
    rf"|\b(?P<m2>{'|'.join(_MONTHS)}) (?P<d2>3[01]|29)(?:,? (?P<y2>20\d\d))?\b"
)


def no_such_day(question: str, *, reference_date: dt.date) -> str:
    """The first day in a question that no calendar has, as it was written, or nothing.

    "Between 2026-11-31 and" another day ended in an error page, and "on 31 November" was quietly
    taken for the whole month. Somebody who mistypes a date wants to hear that.
    """
    for m in _A_DAY.finditer(_plain_dates(question)):
        g = m.groupdict()
        year = int(g["y"] or g["y1"] or g["y2"] or reference_date.year)
        name = g["m1"] or g["m2"]
        month = int(g["m"]) if g["m"] else _MONTHS[name]
        day = int(g["d"] or g["d1"] or g["d2"])
        if _safe_date(year, month, day) is None:
            return m[0] if g["m"] else f"{day} {calendar.month_name[month]} {year}"
    return ""


_ONE_DAY = (
    rf"20\d{{2}}-\d{{2}}-\d{{2}}|\d{{1,2}} (?:{'|'.join(_MONTHS)})(?: 20\d{{2}})?"
    rf"|(?:{'|'.join(_MONTHS)}) \d{{1,2}}(?:,? 20\d{{2}})?"
)


#: "In November 31 people were arrested": all of November, and how many. On a day it is "on", and
#: what follows a day is no noun: "in November 5 and 6", "in november 5 in Kenya".
_A_MONTH_AND_A_NUMBER = re.compile(
    rf"\b((?:in|during|since) (?:{'|'.join(_MONTHS)})) (\d{{1,2}}"
    r"(?= (?:of (?:them|those|these|us|the)\b"
    r"|(?!(?:and|or|to|until|till|through|in|at|on|for|by|from|of|with|the|was|were|is|are|did|do"
    r"|does|what|why|who|when|where|how|about|there|a|an|any|this|that|please)\b)[a-z]{3,})))"
)


def _plain_dates(query: str) -> str:
    """ "The 5th of December" and "December 5th" become "5 december" and "december 5".

    "As of 13 December" is when somebody asks, not what they ask about, so it goes.
    """
    low = re.sub(rf"\bas of (?:today|now|{_ONE_DAY})", " ", query.lower())
    low = _A_MONTH_AND_A_NUMBER.sub(r"\1, \2", low)
    low = re.sub(r"\b(?:the )?(\d{1,2})(?:st|nd|rd|th)\b", r"\1", low)
    return re.sub(rf"\b(\d{{1,2}}) of ({'|'.join(_MONTHS)})\b", r"\1 \2", low)


def _named_range(low: str, today: dt.date) -> tuple[dt.date, dt.date] | None:
    """ "Between 20 and 26 November" and "November 28 to December 3".

    It used to find only the last date, and counted one day where a week was asked for.
    """
    month = f"(?:{'|'.join(_MONTHS)})"
    link = r"\s*(?:to|until|till|through|-|\u2013)\s*"
    day_first = (
        rf"(\d{{1,2}})(?:\s+({month}))?(?:,?\s+(20\d{{2}}))?",
        rf"(\d{{1,2}})\s+({month})(?:,?\s+(20\d{{2}}))?\b",
    )
    month_first = (
        rf"({month})\s+(\d{{1,2}})(?:,?\s+(20\d{{2}}))?",
        rf"(?:({month})\s+)?(\d{{1,2}})\b(?:,?\s+(20\d{{2}})\b)?",
    )
    for order, (first, second) in (("day", day_first), ("month", month_first)):
        found = re.search(rf"\bbetween\s+{first}\s+and\s+{second}", low) or re.search(
            rf"\b{first}{link}{second}", low
        )
        if not found:
            continue
        a, b, year_1, c, d, year_2 = found.groups()
        (day_1, month_1), (day_2, month_2) = (
            ((a, b), (c, d)) if order == "day" else ((b, a), (d, c))
        )
        end_month = _MONTHS[month_2 or month_1]
        start_month = _MONTHS[month_1 or month_2]
        end_year = int(year_2 or year_1 or today.year)
        start_year = int(year_1 or end_year - (start_month > end_month))
        start = _safe_date(start_year, start_month, int(day_1))
        end = _safe_date(end_year, end_month, int(day_2))
        if start is not None and end is not None:
            return min(start, end), max(start, end)
    return None


#: "A couple of" and "a few" have no exact number. These are what people mostly mean.
_HOW_MANY = {
    "couple": 2,
    "two": 2,
    "three": 3,
    "few": 3,
    "four": 4,
    "several": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "ten": 10,
}
_WINDOW = re.compile(
    rf"\b(?:last|past)\s+(\d{{1,3}}|(?:a\s+)?(?:{'|'.join(_HOW_MANY)}))(?:\s+of)?"
    r"\s+(hour|day|week|month)s?\b"
)


#: "Before 18 November" has no start. News here goes back a month, and a plan takes 31 days.
_BEFORE = 30
_MANY = (
    rf"\d{{1,2}}|a|one|{'|'.join(k for k in _HOW_MANY if k not in {'couple', 'few', 'several'})}"
)
#: "Three days ago", "since a week ago". Not "a few days ago": nobody can say which day that is.
_AGO = re.compile(rf"\b(since )?({_MANY}) (day|week)s? ago\b")
#: "Before 18 November", "before December", "the day before 18 November", "in the week before"
_BEFORE_A_DATE = re.compile(
    rf"\b(?:(?:({_MANY}|the) )?(day|week)s? )?(?:before|prior to|earlier than) (?:the )?"
    rf"(?:({_ONE_DAY})|"
    rf"({'|'.join(_MONTHS)})(?: (20\d{{2}}))?)\b"
)


def _number(word: str) -> int:
    return int(word) if word.isdigit() else _HOW_MANY.get(word, 1)


def _ago(low: str, today: dt.date) -> tuple[dt.date, dt.date] | None:
    if "day before yesterday" in low:
        day = today - dt.timedelta(days=2)
        return day, today if re.search(r"\bsince (?:the )?day before yesterday\b", low) else day
    if not (m := _AGO.search(low)):
        return None
    day = today - dt.timedelta(days=_number(m[2]) * (7 if m[3] == "week" else 1))
    return day, today if m[1] else day


def _before(low: str, today: dt.date) -> tuple[dt.date, dt.date] | None:
    """Everything up to the day before, or as many days as are named. A start may stand beside it:
    "after 20 November and before 1 December"."""
    if not (m := _BEFORE_A_DATE.search(low)):
        return None
    many, unit, date, month, year = m.groups()
    if date:
        that_day, _ = _parse_dates(date, reference_date=today)
    else:
        that_day = dt.date(int(year or today.year), _MONTHS[month], 1)
    if that_day is None:
        return None
    last = that_day - dt.timedelta(days=1)
    if many:
        n = _number(many) * (7 if unit == "week" else 1)
        return that_day - dt.timedelta(days=n), last
    start = re.search(rf"\b(?:since|after|from) ({_ONE_DAY})\b", low[: m.start()])
    first = _parse_dates(start[1], reference_date=today)[0] if start else None
    return first if first and first <= last else that_day - dt.timedelta(days=_BEFORE), last


def _parse_dates(query: str, *, reference_date: dt.date) -> tuple[dt.date | None, dt.date | None]:
    low = _plain_dates(query)

    # 1. Explicit ISO date range: YYYY-MM-DD to YYYY-MM-DD
    m_range = re.search(
        r"\b(20\d{2}-\d{2}-\d{2})\s+(?:to|through|until|and|-|\u2013)\s+(20\d{2}-\d{2}-\d{2})\b",
        low,
    )
    if m_range:
        d1, d2 = (_safe_date(*map(int, day.split("-"))) for day in m_range.groups())
        if d1 is not None and d2 is not None:
            return (min(d1, d2), max(d1, d2))

    # 2. Relative windows ("last 48 hours", "past 7 days", "the last couple of weeks")
    window = _WINDOW.search(low)
    if window:
        many, unit = window.groups()
        n = int(many) if many.isdigit() else _HOW_MANY[many.split()[-1]]
        days = math.ceil(n * {"hour": 1 / 24, "day": 1, "week": 7, "month": 30}[unit])
        return reference_date - dt.timedelta(days=max(1, days)), reference_date

    if ago := _ago(low, reference_date):
        return ago
    if re.search(r"\byesterday\b", low):
        y = reference_date - dt.timedelta(days=1)
        return y, y
    if re.search(r"\btoday\b", low):
        return reference_date, reference_date

    if before := _before(low, reference_date):
        return before

    # 3. "since <date>" / "after <date>" (ISO or month-day)
    month_pat = "|".join(_MONTHS)
    m_since_iso = re.search(r"\b(?:since|after)\s+(20\d{2}-\d{2}-\d{2})\b", low)
    if m_since_iso:
        d = _safe_date(*map(int, m_since_iso.group(1).split("-")))
        if d is not None:
            return d, reference_date

    m_since_dmy = re.search(
        rf"\b(?:since|after)\s+(\d{{1,2}})\s+({month_pat})(?:,?\s+(20\d{{2}}))?\b",
        low,
    )
    if m_since_dmy:
        day = int(m_since_dmy.group(1))
        mon = _MONTHS[m_since_dmy.group(2)]
        yr = int(m_since_dmy.group(3)) if m_since_dmy.group(3) else reference_date.year
        d = _safe_date(yr, mon, day)
        if d is not None:
            if not m_since_dmy.group(3) and d > reference_date:
                d = _safe_date(yr - 1, mon, day) or d
            return d, reference_date

    m_since_mdy = re.search(
        rf"\b(?:since|after)\s+({month_pat})\s+(\d{{1,2}})(?:,?\s+(20\d{{2}}))?\b",
        low,
    )
    if m_since_mdy:
        mon = _MONTHS[m_since_mdy.group(1)]
        day = int(m_since_mdy.group(2))
        yr = int(m_since_mdy.group(3)) if m_since_mdy.group(3) else reference_date.year
        d = _safe_date(yr, mon, day)
        if d is not None:
            if not m_since_mdy.group(3) and d > reference_date:
                d = _safe_date(yr - 1, mon, day) or d
            return d, reference_date

    # 4. A range of named dates ("between 20 and 26 November"), before the single ones below
    named_range = _named_range(low, reference_date)
    if named_range is not None:
        return named_range

    # 5. Single explicit ISO date (YYYY-MM-DD or YYYY-MM-DD in query)
    m_iso = re.search(r"\b(20\d{2})-(\d{2})-(\d{2})\b", low)
    if m_iso:
        d = _safe_date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        if d is not None:
            return d, d

    # 6. Single named date ("December 7, 2026" or "7 December 2026")
    m_mdy = re.search(rf"\b({month_pat})\s+(\d{{1,2}})(?:,?\s+(20\d{{2}}))?\b", low)
    if m_mdy and not _is_a_verb(m_mdy, low):
        mon = _MONTHS[m_mdy.group(1)]
        day = int(m_mdy.group(2))
        yr = int(m_mdy.group(3)) if m_mdy.group(3) else reference_date.year
        d = _safe_date(yr, mon, day)
        if d is not None:
            return d, d

    m_dmy = re.search(rf"\b(\d{{1,2}})\s+({month_pat})(?:,?\s+(20\d{{2}}))?\b", low)
    if m_dmy and not _is_a_verb(m_dmy, low, day_first=True):
        day = int(m_dmy.group(1))
        mon = _MONTHS[m_dmy.group(2)]
        yr = int(m_dmy.group(3)) if m_dmy.group(3) else reference_date.year
        d = _safe_date(yr, mon, day)
        if d is not None:
            return d, d

    # (beside "this year" the wider one counts: a question can be about both)
    part = _part_of_a_month(low, reference_date)
    if part is not None and not re.search(r"\bthis year\b", low):
        return part

    # 7. Two months and a year ("January and February 2026"), then one month ("December 2026")
    m_two = re.search(
        rf"\b({month_pat})(?:\s+(20\d{{2}}))?\s*(?:and|or|to|through|until|till|versus|vs\.?|-|\u2013)"
        rf"\s*({month_pat})\s+(20\d{{2}})\b",
        low,
    )
    if m_two:
        one, other = _MONTHS[m_two.group(1)], _MONTHS[m_two.group(3)]
        last_year = int(m_two.group(4))
        first_year = int(m_two.group(2) or last_year - (one > other))
        first, last = sorted([(first_year, one), (last_year, other)])
        return dt.date(*first, 1), dt.date(*last, calendar.monthrange(*last)[1])
    m_my = re.search(rf"\b({month_pat})\s+(20\d{{2}})\b", low)
    if m_my:
        mon = _MONTHS[m_my.group(1)]
        yr = int(m_my.group(2))
        last_day = calendar.monthrange(yr, mon)[1]
        return dt.date(yr, mon, 1), dt.date(yr, mon, last_day)

    # 8. The way people talk: "last week", "this month", "in December", "on Monday"
    return _spoken_dates(low, reference_date)


_ASKS_WHO = re.compile(r"\b(?:how many|how much|which|what|who)\b(?:\s+[a-z]+){0,3}\s*$")
_LED_IN = re.compile(
    r"\b(?:on|since|until|till|by|from|after|before|to|between|in|of|and|through)\s*$"
)
_A_VERB_NEXT = re.compile(
    r"\s+(?:not|also|still|be|have|become|change|affect|cause|lead|need|go|get|take|include|come)\b"
)
_NOT_A_NOUN = re.compile(r"\s+(?:in|at|on|to|and|or|near|with|about|for|by|was|were|is|did|do)\b")


def _is_a_verb(found: re.Match[str], low: str, *, day_first: bool = False) -> bool:
    """ "How many people may 20 protests affect" isn't about the 20th of May.

    Neither is "which of the 20 may change". With a year, or with "on" before it, it is a date.
    """
    month, year = found.group(2 if day_first else 1), found.group(3)
    before, after = low[: found.start()], low[found.end() :]
    if month not in {"may", "march"} or year or _LED_IN.search(before):
        return False
    if day_first:
        return bool(_A_VERB_NEXT.match(after))
    goes_on = re.match(r"\s+[a-z]", after) and not _NOT_A_NOUN.match(after)
    return bool(goes_on and _ASKS_WHO.search(before))


#: Not "may" and "march", which are ordinary words as well.
_PLAIN_MONTHS = "|".join(m for m in _MONTHS if m not in {"may", "mar", "march"})
_TWO_MONTHS = re.compile(
    rf"\b({_PLAIN_MONTHS})\b(?!\s+\d)[^.?!]{{0,30}}?\b(?:and|or|versus|vs|to|than|with)\b\.?"
    rf"(?:\s+(?:in|for))?\s+({_PLAIN_MONTHS})\b(?!\s+\d)"
)
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _part_of_a_month(low: str, today: dt.date) -> tuple[dt.date, dt.date] | None:
    """ "Early December", "the first week of December 2026", "since the end of November".

    Read before "last week" and before "December 2026", which are both inside such words.
    """
    parts = []
    for part in re.finditer(
        rf"\b(since (?:the )?)?"
        rf"(early|mid|late|(?:first|last) (?:days|week) of|(?:beginning|start|end) of)"
        rf"[ -]({'|'.join(_MONTHS)})\b(?:,? (20\d{{2}})\b)?(?!\s+\d)",
        low,
    ):
        since, which, name, said = part.groups()
        month = _MONTHS[name]
        year = int(said) if said else today.year if month <= today.month else today.year - 1
        length = calendar.monthrange(year, month)[1]
        first, last = {
            "early": (1, 10),
            "beginning of": (1, 10),
            "start of": (1, 10),
            "mid": (11, 20),
            "late": (21, length),
            "end of": (21, length),
            "first days of": (1, 7),
            "first week of": (1, 7),
            "last days of": (length - 6, length),
            "last week of": (length - 6, length),
        }[which]
        start = dt.date(year, month, first)
        end = max(start, today) if since else dt.date(year, month, last)
        parts.append((start, end))
    if not parts:
        return None
    # "late November and early December" is one stretch
    return min(start for start, _ in parts), max(end for _, end in parts)


def _spoken_dates(low: str, today: dt.date) -> tuple[dt.date | None, dt.date | None]:
    """Dates that only make sense when you know what day it is.

    "Last week" is taken as the seven days up to today, so that a question asked on a Sunday isn't
    answered with news that is up to two weeks old. "Last month" is the calendar month before.
    """
    first_of_month = today.replace(day=1)
    if re.search(r"\b(?:last|past|this) week\b", low):
        return today - dt.timedelta(days=7), today
    if re.search(r"\bpast month\b", low):
        return today - dt.timedelta(days=30), today
    if re.search(r"\bthis month\b", low):
        return first_of_month, today
    if re.search(r"\blast month\b", low):
        end = first_of_month - dt.timedelta(days=1)
        return end.replace(day=1), end
    if re.search(r"\bthis year\b", low):
        return today.replace(month=1, day=1), today
    if re.search(r"\blast year\b", low):
        return dt.date(today.year - 1, 1, 1), dt.date(today.year - 1, 12, 31)

    weekend = re.search(r"\b(last|past|this|the) weekend\b", low)
    if weekend:
        saturday = today - dt.timedelta(days=(today.weekday() - 5) % 7)
        if weekend.group(1) == "last" and today.weekday() >= 5:
            saturday -= dt.timedelta(days=7)
        return saturday, min(saturday + dt.timedelta(days=1), today)
    ago = re.search(r"\b(\d{1,2}|two|three|four|five) days ago\b", low)
    if ago:
        words = {"two": 2, "three": 3, "four": 4, "five": 5}
        day = today - dt.timedelta(days=words.get(ago.group(1)) or int(ago.group(1)))
        return day, day

    both = _TWO_MONTHS.search(low)  # "in November versus December" is a question about both
    if both:
        one, other = (_MONTHS[name] for name in both.groups())
        year = today.year if other <= today.month else today.year - 1
        start = dt.date(year - (one > other), one, 1)
        return start, dt.date(year, other, calendar.monthrange(year, other)[1])

    named = re.search(rf"\b(in|during|since|throughout)\s+({'|'.join(_MONTHS)})\b(?!\s+\d)", low)
    if named:
        month = _MONTHS[named.group(2)]
        year = today.year if month <= today.month else today.year - 1
        start = dt.date(year, month, 1)
        end = start.replace(day=calendar.monthrange(year, month)[1])
        return start, today if named.group(1) == "since" else end

    weekday = re.search(rf"\b(?:on|last|this)\s+({'|'.join(_WEEKDAYS)})\b", low)
    if weekday:
        back = (today.weekday() - _WEEKDAYS.index(weekday.group(1))) % 7
        day = today - dt.timedelta(days=back)
        return day, day
    return None, None


_NEEDS_A_CALENDAR = re.compile(rf"\b(?:yesterday|today)\b|{_WINDOW.pattern}")


def calendar_note(
    question: str,
    *,
    reference_date: dt.date,
    searched: tuple[dt.date, dt.date] | None = None,
) -> str:
    """Tell Claude which days a question like "last week" means, because it has no calendar.

    `searched` are the days that were searched, when the question's own words didn't say it exactly.
    Empty for every other question, so that their prompts stay exactly as they were tested.
    """
    low = _plain_dates(question)
    start, end = _parse_dates(question, reference_date=reference_date)
    by_ear = (_part_of_a_month(low, reference_date), _spoken_dates(low, reference_date))
    spoken = (start, end) in by_ear or _NEEDS_A_CALENDAR.search(low)
    if start is None and searched is not None:
        (start, end), spoken = searched, True
    if start is None or end is None or not spoken:
        return ""
    days = f"{start}" if start == end else f"{start} to {end}"
    return f"\n(Today is {reference_date}. The question is about {days}.)"


def _parse_countries(query: str) -> tuple[list[str], list[str]]:
    mapping, valid_iso2, name_pat = _country_name_lookup()
    found: set[str] = set()
    notes: list[str] = []

    # 1. Explicit full country names, aliases, and demonyms
    for m in name_pat.finditer(query):
        key = m.group(1).lower()
        iso2 = mapping.get(key)
        if iso2:
            found.update(iso2.split())

    # 2. Uppercase contextual ISO2 codes ("in IN", "within MX", "Thailand (TH)", "from JP")
    for m in re.finditer(r"\(([A-Z]{2})\)", query):
        code = m.group(1)
        if code in valid_iso2 and code not in _ISO2_STOPWORDS:
            found.add("GB" if code == "UK" else code)

    for m in re.finditer(
        r"\b(?:in|from|for|within|across|between|targeting|near)\s+([A-Z]{2})\b(?![a-z])",
        query,
    ):
        code = m.group(1)
        if code == "UK":
            found.add("GB")
        elif code in valid_iso2 and code not in _ISO2_STOPWORDS:
            found.add(code)

    # 3. Names that could mean two places
    low = query.lower()
    if re.search(r"\bgeorgia\b", low) and not re.search(
        r"\b(?:republic of georgia|tbilisi|caucasus)\b", low
    ):
        if "(GE)" not in query:
            notes.append("ambiguous: Georgia (country GE vs US state); omitted country filter")

    if re.search(r"\bcongo\b", low) and not re.search(
        r"\b(?:democratic republic|republic of the congo|dr congo|drc|brazzaville|kinshasa)\b",
        low,
    ):
        if "(CD)" not in query and "(CG)" not in query:
            notes.append("ambiguous: Congo (CD vs CG); omitted country filter")

    if re.search(r"\bkorea\b", low) and not re.search(
        r"\b(?:south korea|north korea|republic of korea|dprk)\b", low
    ):
        if "(KR)" not in query and "(KP)" not in query:
            notes.append("ambiguous: Korea (KR vs KP); omitted country filter")

    return sorted(found), notes


#: Plain words whose meaning is exactly one CAMEO root event type (13, 14, 18, 19).
_ROOT_CODE_WORDS = {
    "threat": "13",
    "threats": "13",
    "protest": "14",
    "protests": "14",
    "demonstrations": "14",
    "assaults": "18",
    "fights": "19",
    "clashes": "19",
}
_ROOT_CODE_RE = re.compile(r"\broot[ -]code\s+(\d{2})\b", re.IGNORECASE)


def _parse_root_code(query: str) -> str | None:
    """Return the CAMEO root event type a question names, as a code or in plain words."""
    explicit = _ROOT_CODE_RE.search(query)
    if explicit:
        return explicit.group(1)
    named = {
        _ROOT_CODE_WORDS[w] for w in re.findall(r"[a-z]+", query.lower()) if w in _ROOT_CODE_WORDS
    }
    return named.pop() if len(named) == 1 else None


#: "Around the 19th of November": whoever says so isn't sure of the day.
_ROUGHLY = re.compile(
    rf"\b(?:around|roughly|approximately|circa|near|on or about)\s+(?:the\s+)?"
    rf"(?:\d{{1,2}}\s+(?:{'|'.join(_MONTHS)})|(?:{'|'.join(_MONTHS)})\s+\d{{1,2}}|20\d{{2}}-\d{{2}}-\d{{2}})\b"
)
_GIVE_OR_TAKE = dt.timedelta(days=4)


def isnt_sure_of_the_day(query: str) -> bool:
    return bool(_ROUGHLY.search(_plain_dates(query)))


def parse_query_filters(
    query: str,
    *,
    reference_date: dt.date | None = None,
    clock: Clock | None = None,
) -> QueryFilters:
    """Read dates, countries and the event type out of a question, without a model."""
    resolved_ref = (
        reference_date
        if reference_date is not None
        else (clock.today() if clock is not None else _SYSTEM_CLOCK.today())
    )
    date_from, date_to = _parse_dates(query, reference_date=resolved_ref)
    if date_from and date_to and date_from == date_to and isnt_sure_of_the_day(query):
        date_from, date_to = date_from - _GIVE_OR_TAKE, date_to + _GIVE_OR_TAKE
    countries, notes = _parse_countries(query)
    return QueryFilters(
        date_from=date_from,
        date_to=date_to,
        countries=countries,
        root_code=_parse_root_code(query),
        notes=notes,
    )
