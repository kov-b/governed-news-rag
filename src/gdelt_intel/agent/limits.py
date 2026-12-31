"""Questions about all limits at once: the highest, any above 900, the average, how many.

A search brings the few files that fit best. So "What is the highest ceiling at Antwerp?" got one of
ten, and "Is any Busan limit above 900 tonnes?" a "No" that was wrong. Here the database gives every
limit that this person may read, by the same access rule as any search, and code compares them.
Claude has read the question by then, and writes nothing. What isn't surely a question about these
limits goes on to the search.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import groupby
from typing import Any, Literal

import psycopg

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.retrieval.access import MAY_READ, may_read
from gdelt_intel.retrieval.exact import all_identifiers

#: As the last page of each memo has it.
_SENTENCE = re.compile(
    r"control record ([A-Z]{3}-\d{4}) for (.{3,80}?) \([A-Z]{2}\)[^.]*? ceiling of "
    r"(\d[\d,]*(?:\.\d+)?) ([^\s.]+) effective"
)
_SQL = f"""
    SELECT c.chunk_id, c.doc_id, c.chunk_index, c.title, c.text, c.event_date, c.country_iso2,
           c.access_role, c.tenant_id, d.source_uri
    FROM chunks c JOIN documents d ON d.doc_id = c.doc_id AND d.deleted_at IS NULL
    WHERE c.deleted_at IS NULL AND c.source_type = 'tenant_doc'
      AND c.text ~ '(control record|ceiling of)'
      AND {MAY_READ}
    ORDER BY c.doc_id, c.chunk_index
"""  # noqa: S608 - fixed text, the values are parameters

What = Literal[
    "highest", "lowest", "above", "below", "average", "how many", "all", "in order", "can't compare"
]
_A_LIMIT = frozenset("limit limits ceiling ceilings reserve reserves".split())
_A_FILE = frozenset("memo memos file files record records document documents".split())
_LOW = frozenset("lowest smallest strictest tightest shortest least minimum min fewest".split())
_HIGH = frozenset("highest largest biggest greatest loosest longest maximum max most top".split())
_AVERAGE = frozenset("average mean".split())
#: A question may have these besides. Any other word can change what is asked: "second", "November",
#: "except", "not", "safe". Then the search answers, as it did before.
_GLUE = frozenset(
    "a an the our we us me i you your all any every each of for at in on to with is are has have "
    "do does which what whats there it that true ever go goes stay stays set sets apply applies "
    "tell give show list please pls hi hello hey site sites about name names mention mentions "
    "everywhere "
    "anywhere always across overall operational binding storage stock period periods how many "
    "terminal terminals port ports control desk desks branch branches office offices book "
    "books".split()
)
#: Words of a comparison that code doesn't work out: the second highest, between 300 and 600. A
#: search would name a winner among the few files it brings. So every limit is told, in order.
_IN_ORDER = frozenset("rank ranked sort sorted order ordered".split())
_COMPARES = _IN_ORDER | frozenset(
    "second third fourth fifth 2nd 3rd 4th 5th next higher lower than between difference range "
    "median compare compared above over below under after before".split()
)
_BESIDES = frozenset("and or not but from by".split())
#: "in 2025" is a time, and the list is what holds today
_A_YEAR = re.compile(r"\b(?:in|since|before|after|until|for|of) (?:19|20)\d\d\b")
_NUMBER = r"(\d[\d,]*(?:\.\d+)?)"
_OVER = re.compile(
    rf"\b(?:above|over|beyond|exceeds?|(?:more|higher|greater|larger) than) {_NUMBER}"
)
_UNDER = re.compile(rf"\b(?:below|under|beneath|(?:less|lower|fewer|smaller) than) {_NUMBER}")
#: How people say a unit, and how it stands in the files.
_UNIT_WORDS = {
    "tonnes": "tonnes tonne tons ton",
    "hours": "hours hour",
    "days": "days day",
    "percent": "percent",
    "containers": "containers container",
    "USD": "usd dollars dollar",
    "USD_million": "usd dollars dollar million millions",
    "EUR_million": "eur euros euro million millions",
    "GBP_million": "gbp pounds pound million millions",
    "CHF_million": "chf francs franc million millions",
    "JPY_billion": "jpy yen billion billions",
}
_ALL_UNIT_WORDS = frozenset(" ".join(_UNIT_WORDS.values()).split())
_UNITS = {
    "USD": "US dollars",
    "USD_million": "million US dollars",
    "EUR_million": "million euros",
    "GBP_million": "million pounds",
    "CHF_million": "million francs",
    "JPY_billion": "billion yen",
}
#: At most so many in one answer, and so many sources under a number that rests on more.
_LISTED, _SHOWN = 12, 4
_HALF_A_NAME = frozenset("new sao san santa los las el port cape saint st".split())


@dataclass(frozen=True)
class Limit:
    record: str
    site: str
    value: float
    unit: str
    row: dict[str, Any]


@dataclass(frozen=True)
class Asked:
    what: What
    sites: tuple[str, ...] = ()
    records: tuple[str, ...] = ()
    number: float | None = None
    everywhere: bool = False
    yes_or_no: bool = False
    units: frozenset[str] = frozenset()


_IS_IT = re.compile(
    rf"^(?:is|are|would|can we|may we)\b.*?{_NUMBER} ((?:million |billion )?[a-z]+)"
)
_FINE = frozenset("ok okay fine allowed permitted possible within".split())
_TOO = frozenset("too much many long".split())
_KEEP = frozenset("store hold keep have".split())
_SCALE = frozenset("million millions billion billions".split())


def _one_figure(question: str) -> tuple[str, float, frozenset[str], bool] | None:
    """ "Is 500 hours ok under ACM-2088?": the record, the figure, its unit, and whether they ask
    if it is too much. None where one word more is said, such as "for frozen goods"."""
    low, records = _plain(question), all_identifiers(question)
    if len(records) != 1 or not (found := _IS_IT.search(low)):
        return None
    number, unit = found.groups()
    rest = low.replace(f"{number} {unit}", " ", 1).replace(records[0].lower(), " ")
    words = set(rest.split())
    too, fine = "too" in words, bool(words & (_FINE | _KEEP))
    known = _GLUE | _A_LIMIT | _A_FILE | _FINE | _TOO | _KEEP
    if too == fine or words - known - {"would", "be", "can", "may", "still", "under", "by"}:
        return None
    return records[0], float(number.replace(",", "")), frozenset(unit.split()), too


def is_it_within(question: str, limits: Sequence[Limit]) -> tuple[str, list[Limit]] | None:
    """A yes or a no to one figure under one record. It got the limit, and neither."""
    asked = _one_figure(question)
    mine = [x for x in limits if asked and x.record == asked[0]]
    if asked is None or len(mine) != 1:
        return None
    limit, (_, number, unit, too) = mine[0], asked
    same = set(_UNIT_WORDS.get(limit.unit, "").split())
    if not unit <= same or bool(unit & _SCALE) != bool(same & _SCALE):
        return None  # "5,000 dollars" isn't 5,000 million
    within = number <= limit.value
    said = f"{number:,.10g} {_unit(limit.unit)} is {'within' if within else 'above'}"
    return f"{'No' if within == too else 'Yes'}, {said} the limit of {_each(mine)}.", mine


async def limits_open_to(
    conn: psycopg.AsyncConnection[Any], auth_ctx: RequestAuthContext
) -> list[Limit]:
    """Every limit that this person may read. The rule is in the SQL and in the row security."""
    async with tenant_tx(conn, auth_ctx), conn.cursor() as cur:
        await cur.execute("SET LOCAL statement_timeout = 2000")
        await cur.execute(_SQL, may_read(auth_ctx))
        names = [str(c.name) for c in cur.description or []]
        rows = [dict(zip(names, r, strict=True)) for r in await cur.fetchall()]
    found: dict[str, Limit] = {}
    for _, pages in groupby(rows, key=lambda row: row["doc_id"]):
        text, last = "", {}
        for row in pages:
            text, last = _joined(text, " ".join(str(row["text"]).split())), row
            # a file sets the limit of its own record, and of no other
            if (m := _SENTENCE.search(text)) and m.group(1) in str(row["title"]):
                value = float(m.group(3).replace(",", ""))
                found.setdefault(m.group(1), Limit(m.group(1), m.group(2), value, m.group(4), last))
    return sorted(found.values(), key=lambda x: (x.value, x.record))


def _joined(one: str, other: str) -> str:
    """Pages overlap by a line or so, and the sentence with the limit may stand across two."""
    for n in range(min(len(one), len(other), 400), 11, -1):
        if one.endswith(other[:n]):
            return one + other[n:]
    return f"{one} | {other}"


def _town(site: str) -> str:
    """How people name it: "Busan" for the Busan Transshipment Pier. "New" alone says nothing."""
    words = _folded(site).split()
    return " ".join(words[: 2 if words[0] in _HALF_A_NAME else 1])


def _folded(text: str) -> str:
    """São Paulo is Sao Paulo."""
    plain = unicodedata.normalize("NFKD", text.lower())
    return " ".join("".join(c for c in plain if not unicodedata.combining(c)).split())


def _plain(question: str) -> str:
    """The words of a question, without marks and without the "and" that it may begin with."""
    low = _folded(question).replace("\u2019", "'").replace("%", " percent")
    low = re.sub(r"'s\b|[?!;:'\"()]|[.,](?=\s|$)", " ", low)
    return _GOES_ON.sub("", " ".join(low.split()))


#: "And the lowest limit at Busan?" asks for the same as without the "and"
_GOES_ON = re.compile(r"^(?:(?:and|so|ok|okay|then|also|now)\s+)+")
#: "What does the Busan limit apply to?" "Do we have to set a limit?" Known words, another question
_SOMETHING_ELSE = re.compile(r"\b(?:have|has) to\b|\b(?:to|for|with|on|at|of|about|in|apply)$")
_ASKS_FOR_THEM = re.compile(
    r"^(?:(?:please|pls|hi|hello|hey) )*(?:what|whats|which|list|show|give|tell)\b"
    r"|\bis there\b|\bare there\b|\b(?:do we|does .+) have\b"
)
#: "list all Jurong limits", and not "Does the Busan limit apply to all sites?"
_ALL_OF_THEM = re.compile(
    r"\ball (?:of )?(?:the |our |my )?(?:[a-z]+ ){0,4}(?:limits?|ceilings?)\b"
)


#: "and the lowest?", "what about the average one?"
_ONLY_THE_END = re.compile(
    r"(?:(?:and|so|ok|okay|then|also|now|what about|how about|whats|what is) )*(?:the )?([a-z]+)"
    r"(?: (?:one|limit|ceiling))?"
)


def with_the_other_end(question: str, earlier: Sequence[str]) -> str | None:
    """ "Highest limit in Rotterdam?" and then "and the lowest?": the first one with the other word.

    Claude wrote "the lowest speed limit in Rotterdam". Here nothing has to be guessed.
    """
    ends = _LOW | _HIGH | _AVERAGE

    def the_end(q: str) -> str | None:
        plain = " ".join(re.findall(r"[a-z]+", _folded(q).replace("'", "")))
        found = _ONLY_THE_END.fullmatch(plain)
        return found.group(1) if found and found.group(1) in ends else None

    wanted = the_end(question)
    if wanted is None:
        return None
    before = next((q for q in reversed(earlier) if the_end(q) is None), "")
    words = re.findall(r"[a-z]+", _folded(before))
    said = [w for w in words if w in ends]
    if len(said) != 1 or not set(words) & _A_LIMIT:
        return None
    return re.sub(rf"\b{said[0]}\b", wanted, before, count=1, flags=re.IGNORECASE)


def might_be(question: str) -> bool:
    """Whether it is worth reading them. Most questions have none of these words."""
    low = _folded(question)
    words = set(re.findall(r"[a-z]+", low))
    return (
        bool(words & _A_LIMIT or (words & _A_FILE and "how many" in low))
        or bool(words & _ALL_UNIT_WORDS and (_OVER.search(low) or _UNDER.search(low)))
        or _one_figure(question) is not None
    )


def read(question: str, limits: Sequence[Limit]) -> Asked | None:
    """What is asked of the limits, or None where one word of it isn't understood."""
    low = _plain(question)
    line, up = _OVER.search(low) or _UNDER.search(low), bool(_OVER.search(low))
    rest = low.replace(line.group(0), " ", 1) if line else low
    records = tuple(all_identifiers(question))
    rest = re.sub(r"\b[a-z]{3}-\d{4}\b", " ", rest)
    town = {x.site: _town(x.site) for x in limits}
    here = tuple(s for s, name in town.items() if re.search(rf"\b{re.escape(name)}\b", low))
    of_sites = {word for site in here for word in _folded(site).split()}

    words = set(rest.split())
    units = frozenset(words & _ALL_UNIT_WORDS)
    lowest, highest, average = (bool(words & kind) for kind in (_LOW, _HIGH, _AVERAGE))
    known = _GLUE | _A_LIMIT | _A_FILE | _LOW | _HIGH | _AVERAGE | _ALL_UNIT_WORDS | of_sites
    known |= {"and"} if len(here) > 1 or len(records) > 1 else set()
    if (more := words - known) or lowest + highest + average > 1:
        more = {w for w in more if not w.replace(",", "").replace(".", "").isdigit()}
        compares = bool(more & _COMPARES or (line and "not" in more) or lowest + highest > 1)
        if not compares or more - _COMPARES - _BESIDES or _A_YEAR.search(low):
            return None
        if records or not here or not words & _A_LIMIT or _SOMETHING_ELSE.search(low):
            return None
        only_order = more <= _IN_ORDER | _BESIDES and not (line or lowest or highest or average)
        return Asked("in order" if only_order else "can't compare", here, units=units)
    if records:
        ask_mean = average and len(records) > 1 and not (line or here or units)
        return Asked("average", records=records) if ask_mean else None
    if not (words & _A_LIMIT or line or "how many" in low):
        return None
    if not here and not words & {"our", "we", "all", "any", "every", "everywhere", "anywhere"}:
        return None
    if _SOMETHING_ELSE.search(low):
        return None
    if lowest or highest:  # "Is the lowest below 100?" The lowest itself says it
        return Asked("lowest" if lowest else "highest", here, units=units)
    if average:
        return None if line else Asked("average", here, units=units)
    if line:
        number = float(line.group(1).replace(",", ""))
        plain = bool(re.match(r"(?:is|are|do|does|has|have)\b", low))
        of_all = plain and bool(words & {"every", "everywhere", "all", "always", "stay", "stays"})
        return Asked("above" if up else "below", here, (), number, of_all, plain, units)
    if "how many" in low:
        return Asked("how many", here, units=units) if not units else None
    # "Does the Busan limit apply to all sites?" has no word that isn't known, and asks for more
    simply = _ASKS_FOR_THEM.search(low) and not words & {"any", "every"}
    simply = simply and ("all" not in words or bool(_ALL_OF_THEM.search(low)))
    return Asked("all", here, units=units) if here and simply else None


def _unit(unit: str) -> str:
    return _UNITS.get(unit, unit.replace("_", " "))


def _figure(limit: Limit) -> str:
    return f"{limit.value:,.10g} {_unit(limit.unit)}"


def _each(limits: Sequence[Limit]) -> str:
    return ", ".join(f"{_figure(x)} in {x.record}" for x in limits)


def answer(asked: Asked, limits: Sequence[Limit]) -> tuple[str, list[Limit]] | None:
    """The answer and the limits that it rests on. None: leave it to the search."""
    if asked.records:
        mine = [x for x in limits if x.record in asked.records]
        if len(mine) != len(asked.records) or len({x.unit for x in mine}) != 1:
            return None
        return f"The average is {_mean(mine)}, from {_each(mine)}.", mine
    mine = [x for x in limits if not asked.sites or x.site in asked.sites]
    # "above 900 hours", where the limits are in tonnes, is no question about these
    mine = [x for x in mine if asked.units <= set(_UNIT_WORDS.get(x.unit, "").split())]
    if not mine:
        return None
    n, where = len(mine), " and ".join(asked.sites) or "your sites"
    if asked.units and not asked.sites:
        where += f" in {_unit(mine[0].unit)}"
    if asked.what == "how many":
        sets = "sets" if n == 1 else "set"
        return f"{n} of the records that you may read {sets} a limit for {where}.", mine[:_SHOWN]
    if n == 1:
        return f"One record that you may read sets a limit for {where}: {_each(mine)}.", mine
    if len({x.unit for x in mine}) > 1:
        return _across_units(asked, mine)
    of_them = f"of the {n} limits for {where} that you may read"
    if asked.what in {"highest", "lowest"}:
        end = mine[-1 if asked.what == "highest" else 0]
        same = [x for x in mine if x.value == end.value]
        said = f"The {asked.what} {of_them} is {_figure(end)}, "
        if len(asked.sites) == 1:
            return f"{said}in {' and '.join(x.record for x in same)}.", same
        return f"{said}at {' and '.join(f'{x.site} ({x.record})' for x in same)}.", same
    if asked.what == "average":
        return f"The average {of_them} is {_mean(mine)}.", mine[:_SHOWN]
    if asked.number is not None:
        return _beside_a_line(asked, asked.number, mine, of_them)
    if n > _LISTED:
        return None
    if asked.what in {"in order", "can't compare"}:
        each = ", ".join(f"{_figure(x)} at {x.site} ({x.record})" for x in mine)
        told = _each(mine) if len(asked.sites) == 1 else each
        here_is = "Here is" if asked.what == "in order" else "I can't work that out, so here is"
        return f"{here_is} each {of_them}, lowest first: {told}.", mine
    return f"{n} records that you may read set a limit for {where}: {_each(mine)}.", mine


def _mean(limits: Sequence[Limit]) -> str:
    mean = sum(x.value for x in limits) / len(limits)
    return f"{round(mean, 2):,.10g} {_unit(limits[0].unit)}"


def _across_units(asked: Asked, mine: list[Limit]) -> tuple[str, list[Limit]] | None:
    """Hours and tonnes can't be compared, so each unit has its own highest."""
    if asked.what not in {"highest", "lowest"}:
        return None
    by_unit: dict[str, list[Limit]] = {}
    for x in mine:
        by_unit.setdefault(x.unit, []).append(x)
    ends = [those[-1 if asked.what == "highest" else 0] for those in by_unit.values()]
    each = "; ".join(f"{_figure(x)} at {x.site} ({x.record})" for x in ends)
    return (
        f"Your limits stand in {len(by_unit)} different units, so none is the {asked.what} of all. "
        f"The {asked.what} in each unit: {each}.",
        ends,
    )


def _beside_a_line(
    asked: Asked, number: float, mine: list[Limit], of_them: str
) -> tuple[str, list[Limit]]:
    """ "Is any above 900?" and "Do they all stay under 500?" """
    up, line = asked.what == "above", f"{asked.what} {number:,.10g} {_unit(mine[0].unit)}"
    fit = [x for x in mine if (x.value > number if up else x.value < number)]
    if asked.everywhere:
        others = [x for x in mine if x not in fit]
        if not others:
            return f"Yes, each {of_them} is {line}.", mine[:_SHOWN]
        verb = "isn't" if len(others) == 1 else "aren't"
        return f"No, {len(others)} {of_them} {verb} {line}: {_each(others)}.", others
    if not fit:
        no = "No, none" if asked.yes_or_no else "None"
        return f"{no} {of_them} is {line}.", [mine[-1 if up else 0]]
    yes, verb = "Yes, " if asked.yes_or_no else "", "is" if len(fit) == 1 else "are"
    return f"{yes}{len(fit)} {of_them} {verb} {line}: {_each(fit)}.", fit
