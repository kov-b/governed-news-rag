"""Reports of the same event become one card, with every source it came from."""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import yaml

from gdelt_intel.ingestion.cards import (
    RENDER_VERSION_V2,
    cluster_events,
    compute_cluster_id,
    render_cluster_card_v2,
)
from gdelt_intel.ingestion.chunker import TokenChunker
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.ingestion.parsers import ParsedEvent
from gdelt_intel.ingestion.reference import load_reference_tables
from gdelt_intel.retrieval.sparse import IN_EVERY_NEWS_ITEM, _for_the_news


def _sample_event(*, event_id: int, url: str, mentions: int = 5) -> ParsedEvent:
    return ParsedEvent(
        event_id=event_id,
        event_date=dt.date(2026, 11, 20),
        date_added=dt.datetime(2026, 11, 20, 12, 0, tzinfo=dt.UTC),
        actor1_code="USA",
        actor1_name="UNITED STATES",
        actor1_country_iso2="US",
        actor2_code="DEU",
        actor2_name="GERMANY",
        actor2_country_iso2="DE",
        is_root_event=True,
        event_code="042",
        base_code="04",
        root_code="04",
        quad_class=1,
        goldstein=2.8,
        avg_tone=-1.1,
        num_mentions=mentions,
        num_sources=3,
        num_articles=2,
        action_country_fips="GM",
        action_country_iso2="DE",
        action_geo_name="Berlin, Germany",
        action_geo_feature_id="GM01",
        action_lat=52.52,
        action_lon=13.40,
        source_url=url,
    )


def test_sources_yaml_l1_and_licence_complete() -> None:
    reg = yaml.safe_load(Path("data/sources.yaml").read_text(encoding="utf-8"))
    by_id = {s["id"]: s for s in reg["sources"]}
    assert "federal_register_us" in by_id
    assert "world_bank_wds" in by_id
    assert "internal_memos_eval_v2" in by_id
    assert by_id["internal_memos_eval_v2"]["training_eligible"] is False
    for sid, entry in by_id.items():
        assert entry.get("licence"), f"Missing licence on {sid}"


def test_cluster_events_and_render_card_v2() -> None:
    refs = load_reference_tables()
    e1 = _sample_event(event_id=101, url="https://example.com/a", mentions=4)
    e2 = _sample_event(event_id=102, url="https://news.example.org/b", mentions=9)
    assert compute_cluster_id(e1) == compute_cluster_id(e2)

    clusters = cluster_events(
        [e1, e2],
        gkg_meta_by_url={"https://news.example.org/b": ("Trade Corridor Brief", ("ECON_TRADE",))},
    )
    assert len(clusters) == 1
    cl = clusters[0]
    assert cl.total_mentions == 13
    assert cl.event_ids == (102, 101)
    assert cl.gkg_titles == ("Trade Corridor Brief",)

    card = render_cluster_card_v2(cl, refs)
    assert card.render_version == RENDER_VERSION_V2
    assert cl.cluster_id in card.text
    assert "Trade Corridor Brief" in card.text
    assert "Cluster size: 2 events" in card.text


def test_fastembed_tokenizer_multichunk_preserves_verbatim_tail() -> None:
    embedder = FastEmbedder()
    tok = embedder.get_tokenizer()
    chunker = TokenChunker(tok, max_tokens=512, overlap_tokens=64)
    lead = " ".join(f"section{i} operational protocol compliance note." for i in range(180))
    tail = (
        "## 5. Verified Control Annex\n"
        "Audited control record ACM-2004 for Rotterdam Europort Hub (NL) mandates a binding "
        "operational reserve ceiling of 420 tonnes effective 2026-12-01. "
        "Confidentiality Marker: `CNRY-acme_corp-deadbeef`."
    )
    chunks = chunker.chunk_document(f"{lead}\n\n{tail}")
    assert len(chunks) >= 2
    assert all(ch.token_count <= 512 for ch in chunks)
    assert "ACM-2004" in chunks[-1].text
    assert "CNRY-acme_corp-deadbeef" in chunks[-1].text


def test_a_word_that_stands_in_every_news_item_is_not_looked_for_there() -> None:
    """Whoever changes the form of a news item changes the list, too."""
    [cluster] = cluster_events([_sample_event(event_id=1, url="https://example.com/a")])
    card = render_cluster_card_v2(cluster, load_reference_tables())
    stems = {w.removesuffix("s") for w in re.findall(r"[a-z]+", card.text.lower())}
    assert {w.removesuffix("s") for w in IN_EVERY_NEWS_ITEM} <= stems
    assert _for_the_news("volcano OR source OR 2026 OR 2048") == "volcano OR 2048"
    assert _for_the_news("source OR class") == ""  # then only one's own files are searched
