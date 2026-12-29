"""Choose the stories the demo knows about, and embed them once for everybody.

    uv run python -m scripts.pick_stories     # needs the full data in the database: make data

The evaluation runs on every event. The demo should start in a minute and still know what was in
the news, so it gets the stories of each day that most news sites reported, each of them once.
Reports about arrests, trials and suicides are left out: they often name private people.

GDELT often gets the place wrong, and a singer's wedding photo counts as news from Japan. Whoever
asked what happened there got that. So a story whose headline doesn't bear out its place only comes
in when a day has too few others.

A headline can name a country and mean something else: the turkeys of Thanksgiving, a mayor of Brazil
in Indiana. No rule tells them apart, so somebody reads them: data/demo/left_out.json.
"""

from __future__ import annotations

import gzip
import html
import json
import re
from collections import defaultdict
from collections.abc import Collection
from typing import Any

import numpy as np
import psycopg
from psycopg.rows import dict_row
from scripts.build_data import (
    EVENT_COLUMNS,
    STORIES,
    VECTORS,
    embed_all,
    event_document,
    read_sample,
    read_stories,
    without_repeats,
)

from gdelt_intel.config import Settings
from gdelt_intel.ingestion.chunker import TokenChunker
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.retrieval.query_parser import parse_query_filters

STORIES_PER_DAY = 100
LEFT_OUT = STORIES.parent / "left_out.json"

_ABOUT_PEOPLE_IN_COURT = re.compile(
    r"\b(abus|accus|arrest|assault|charged|convict|court|custody|guilty|jail|judge|lawsuit|murder"
    r"|plea|prison|rape|sentenc|sex|shoot|stabb|suicid|suspect|trial|victim)",
    re.IGNORECASE,
)
#: American headlines rarely say "United States".
_IN_THE_US = re.compile(
    r"\b(Trump|Biden|Vance|Rubio|White House|Congress|Senat(?:e|or)|Republicans?|Democrats?|GOP"
    r"|Pentagon|Supreme Court|Wall Street|Fed|DOJ|FBI|CIA|ICE|NASA|FDA|CDC|FAA|Medicaid|Medicare)\b"
)


def clean(text: str) -> str:
    """Web pages write some characters as codes such as `&#x2013;`."""
    return re.sub(r"[ \t\u00a0]+", " ", html.unescape(text)).strip()


def is_story(title: str) -> bool:
    """A headline, not the name of a page and not a report about somebody's trial."""
    return len(title.split()) >= 5 and not _ABOUT_PEOPLE_IN_COURT.search(title)


def bears_out(title: str, country: str | None, place: str | None, names: Collection[str]) -> bool:
    """Whether a headline names the country it is filed under, or a place there.

    `names` are the words GDELT itself uses for that country. A story without any country can't be
    filed under a wrong one.
    """
    if country is None or country in parse_query_filters(title).countries:
        return True
    words = {*names, *((place or "").split(", "))}
    if any(re.search(rf"\b{re.escape(w)}\b", title, re.IGNORECASE) for w in words if len(w) > 3):
        return True
    return country == "US" and _IN_THE_US.search(title) is not None


def pick(
    rows: list[dict[str, Any]], per_day: int, *, left_out: Collection[Any] = ()
) -> list[dict[str, Any]]:
    """The first `per_day` different headlines of each day. `rows` come most reported first.
    `left_out` are the clusters that somebody read and took out."""
    chosen: list[dict[str, Any]] = []
    seen: set[str] = set()
    of_day: dict[str, int] = {}
    for row in rows:
        title, day = clean(row["title"]), str(row["event_date"])
        same = re.sub(r"\W+", " ", re.split(r" [|\u2013-] ", title)[0]).lower()
        if row["cluster_id"] in left_out:
            seen.add(same)  # GDELT has many a story twice, and the other one came in for it
        if same in seen or of_day.get(day, 0) >= per_day or not is_story(title):
            continue
        seen.add(same)
        of_day[day] = of_day.get(day, 0) + 1
        chosen.append({**row, "title": title, "text": clean(row["text"])})
    return sorted(chosen, key=lambda row: (str(row["event_date"]), row["cluster_id"]))


def main() -> int:
    settings = Settings()
    columns = ", ".join(f"e.{name}" for name in EVENT_COLUMNS)
    query = f"""
        SELECT {columns}, e.cluster_id, d.title, c.text, d.untrusted_text
        FROM events e
        JOIN documents d ON d.cluster_id = e.cluster_id AND d.source_type = 'gdelt_event'
        JOIN chunks c ON c.doc_id = d.doc_id AND c.chunk_index = 0
        WHERE d.title !~ '^[0-9]{{4}}-'
        ORDER BY e.num_sources DESC, e.num_mentions DESC, e.cluster_id
    """  # noqa: S608 - fixed column names
    # an actor's code of three letters is the country itself, by any name: "Japanese", "Osaka"
    spoken = """
        SELECT actor1_country_iso2 AS country, actor1_name AS name FROM events
        WHERE length(actor1_code) = 3 AND actor1_name IS NOT NULL
        UNION
        SELECT actor2_country_iso2, actor2_name FROM events
        WHERE length(actor2_code) = 3 AND actor2_name IS NOT NULL
    """
    names: defaultdict[str | None, set[str]] = defaultdict(set)
    with psycopg.connect(settings.eval_database_url.get_secret_value(), row_factory=dict_row) as db:
        rows = db.execute(query).fetchall()
        for row in db.execute(spoken):
            names[row["country"]].add(row["name"])

    def misplaced(row: dict[str, Any]) -> bool:
        country = row["action_country_iso2"]
        return not bears_out(row["title"], country, row["action_geo_name"], names[country])

    rows.sort(key=misplaced)  # the order stays, but these go to the end
    read_and_refused = json.loads(LEFT_OUT.read_text(encoding="utf-8"))["stories"]
    refused = {story["cluster_id"] for story in read_and_refused}
    stories = pick(rows, STORIES_PER_DAY, left_out=refused)

    STORIES.parent.mkdir(parents=True, exist_ok=True)
    lines = "".join(json.dumps(s, ensure_ascii=False, default=str) + "\n" for s in stories)
    # no time stamp inside, so the same stories always make the same file
    STORIES.write_bytes(gzip.compress(lines.encode("utf-8"), mtime=0))

    embedder = FastEmbedder(
        model_name=settings.embedding_model,
        cache_dir=settings.fastembed_cache_dir,
        dim=settings.embedding_dim,
    )
    chunker = TokenChunker(embedder.get_tokenizer())
    _, owned = read_sample(chunker)
    documents = without_repeats(
        [*(event_document(card, chunker) for card in read_stories()), *owned]
    )
    vectors = embed_all([c.text for d in documents for c in d.chunks], settings)
    keys = sorted(vectors)
    np.savez_compressed(
        VECTORS,
        keys=np.array([bytes.fromhex(key) for key in keys]),
        vectors=np.array([vectors[key] for key in keys], dtype=np.float16),
    )
    print(f"{len(stories)} stories, {len(keys)} passages embedded")
    print({p.name: f"{p.stat().st_size / 1e6:.1f} MB" for p in (STORIES, VECTORS)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
