"""Unit tests for FastEmbedder, tenant markdown loader, report builder, and migration errors."""

from __future__ import annotations

import datetime as dt
import hashlib
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gdelt_intel.config import Settings
from gdelt_intel.db.migrate import _derive_eval_owner_url, apply_migrations
from gdelt_intel.ingestion import embedder as embedder_mod
from gdelt_intel.ingestion.chunker import TokenChunker, WhitespaceFallbackTokenizer
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.ingestion.loaders import build_ingest_report
from gdelt_intel.ingestion.tenant_docs import load_tenant_document_records, parse_tenant_markdown


@pytest.mark.unit
async def test_fastembedder_normalization_tokenizer_and_timing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_tok = WhitespaceFallbackTokenizer()

    class _InnerModel:
        tokenizer = fake_tok

    class _FakeTextEmbedding:
        def __init__(self, *, model_name: str, cache_dir: str) -> None:
            self.model_name = model_name
            self.cache_dir = cache_dir
            self.model = _InnerModel()

        def embed(self, texts: list[str], batch_size: int = 64) -> list[np.ndarray]:
            assert batch_size == 16
            out: list[np.ndarray] = []
            for idx, _ in enumerate(texts):
                if idx == 0:
                    vec = np.zeros(4, dtype=np.float32)
                    vec[0] = 3.0
                    vec[1] = 4.0
                    out.append(vec)
                else:
                    out.append(np.zeros(4, dtype=np.float32))
            return out

    monkeypatch.setattr(embedder_mod, "TextEmbedding", _FakeTextEmbedding)
    emb = FastEmbedder(model_name="fake/model", cache_dir=tmp_path / "cache", batch_size=16, dim=4)
    assert emb.model_name == "fake/model"
    assert emb.dim == 4
    assert emb.get_tokenizer() is fake_tok
    assert await emb.embed_texts([]) == []

    vecs, elapsed = await emb.embed_with_timing(["a b", "zero"])
    assert elapsed >= 0.0
    assert len(vecs) == 2
    assert math.isclose(vecs[0][0], 0.6, rel_tol=1e-5)
    assert math.isclose(vecs[0][1], 0.8, rel_tol=1e-5)
    assert vecs[1] == [0.0, 0.0, 0.0, 0.0]


@pytest.mark.unit
def test_tenant_docs_loader_and_front_matter_validation(tmp_path: Path) -> None:
    chunker = TokenChunker(WhitespaceFallbackTokenizer(), max_tokens=512, overlap_tokens=64)
    records = load_tenant_document_records(Path("data/tenant_docs_v2"), chunker)
    assert len(records) == 860
    restricted = [r for r in records if r.access_role == "restricted"]
    assert len(restricted) == 60

    bad_start = tmp_path / "bad_start.md"
    bad_start.write_text("no front matter\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Missing front-matter start"):
        parse_tenant_markdown(bad_start)

    bad_end = tmp_path / "bad_end.md"
    bad_end.write_text('---\ntitle: "Unclosed"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="Missing front-matter end"):
        parse_tenant_markdown(bad_end)


@pytest.mark.unit
def test_build_ingest_report_and_migrate_helpers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    started = dt.datetime(2026, 12, 9, 1, 0, tzinfo=dt.UTC)
    finished = dt.datetime(2026, 12, 9, 1, 1, tzinfo=dt.UTC)
    report = build_ingest_report(
        run_id="r1",
        mode="backfill",
        started_at=started,
        finished_at=finished,
        funnel_counts={"inserted": 2},
        token_counts=[10, 20],
        durations_sec={"embed": 1.25},
        docs_per_sec=1.6,
        freshness_lag_minutes=0.5,
    )
    assert report["schema_version"] == "1.0"
    assert report["embed_throughput_docs_per_sec"] == 1.6
    assert report["token_stats"]["max"] == 20

    settings = Settings(_env_file=None)
    derived = _derive_eval_owner_url(settings)
    assert derived.endswith("/gdelt_rag_eval")
    assert "app_owner" in derived

    sql_dir = tmp_path / "mig"
    sql_dir.mkdir()
    sql_file = sql_dir / "0001_test.sql"
    sql_file.write_text("SELECT 1;", encoding="utf-8")
    wrong_sha = hashlib.sha256(b"OTHER").hexdigest()

    class _FakeCur:
        def __init__(self) -> None:
            self.rows: list[tuple[str, str]] = []

        def __enter__(self) -> _FakeCur:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def execute(self, query: str, params: Any = None) -> None:
            del params
            if "SELECT version, sha256" in query:
                self.rows = [("0001_test.sql", wrong_sha)]

        def fetchall(self) -> list[tuple[str, str]]:
            return self.rows

    class _FakeConn:
        def __enter__(self) -> _FakeConn:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def cursor(self) -> _FakeCur:
            return _FakeCur()

        def commit(self) -> None:
            return None

    from gdelt_intel.db import migrate as migrate_mod

    monkeypatch.setattr(migrate_mod.psycopg, "connect", lambda *a, **kw: _FakeConn())
    with pytest.raises(RuntimeError, match="Migration checksum mismatch"):
        apply_migrations("postgresql://unused", sql_dir)
