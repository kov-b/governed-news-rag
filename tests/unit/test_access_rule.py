"""Who may read what is written down once, and every search uses it word for word."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.mcp_server import tools
from gdelt_intel.retrieval import dense, exact, sparse
from gdelt_intel.retrieval.access import MAY_READ, OWN, PUBLIC, may_read

pytestmark = pytest.mark.unit

#: Each search as it is sent to the database.
NOW = {
    **{f"dense {column}": sql for column, sql in dense._DENSE_SQL_MAP.items()},
    **{f"exact {column}": sql for column, sql in exact._EXACT_SQL.items()},
    **{f"words {column}": sql for column, sql in sparse._FTS_SQL_MAP.items()},
    "most reported": tools._MOST_REPORTED_SQL,
    "most articles": tools._MOST_ARTICLES_SQL,
    "listed events": tools._LISTED_EVENTS_SQL,
}


def test_with_the_rule_in_one_place_every_statement_is_what_it_was() -> None:
    """The file holds the statements from the time when each had the rule written out in it.

    Whoever changes a search on purpose changes the file too, and then sees in the difference
    whether the rule about access is still what it was.
    """
    before = Path("tests/fixtures/search_statements.sql").read_text(encoding="utf-8")
    then = dict(re.findall(r"^-- ([^\n]+)\n(.*?)\n(?=-- |\Z)", before, re.M | re.S))
    assert then.keys() == NOW.keys()
    for name, sql in NOW.items():
        assert sql == then[name], name


def test_the_rule_comes_before_anything_is_ordered_or_cut_off() -> None:
    for name, sql in NOW.items():
        assert "__" not in sql, name
        in_two = name.startswith(("dense", "words"))
        if in_two:  # two searches in one statement, and each has its half of the rule
            own, news = sql.split("news AS (")
            halves = [(OWN, own), (PUBLIC, news)]
        else:
            halves = [
                (
                    PUBLIC
                    if name in {"most reported", "most articles", "listed events"}
                    else MAY_READ,
                    sql,
                )
            ]
        for rule, part in halves:
            assert part.count(rule) == 1, name
            assert part.index(rule) < part.index("ORDER BY ") < part.index("LIMIT %s"), name
        assert sql.count("FROM chunks c") == len(halves) or not in_two, name


def test_the_two_halves_are_the_whole_rule() -> None:
    assert " ".join(MAY_READ.split()) == f"( ({PUBLIC}) OR ({OWN}) )"


def test_nobody_writes_the_rule_out_a_second_time() -> None:
    for path in Path("src").rglob("*.py"):
        if path.name != "access.py":
            assert "tenant_id = 'global_public'" not in path.read_text(encoding="utf-8"), path


def test_what_the_rule_compares_with_comes_from_the_person_who_signed_in() -> None:
    analyst = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u")
    assert may_read(analyst) == ("acme_corp", ["public", "analyst"])
