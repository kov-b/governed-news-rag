"""Build deterministic SQL-derived timeline benchmark (`evals/datasets/timeline_v1.0.0/`)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any

import psycopg
from pydantic import BaseModel, Field

from gdelt_intel.config import Settings
from gdelt_intel.ingestion.reference import load_reference_tables


class TimelineGoldItem(BaseModel):
    """Deterministic SQL-backed timeline benchmark item."""

    qid: str
    split: str
    query_type: str
    question: str
    date_from: str
    date_to: str
    countries: list[str]
    root_code: str
    expected_behavior: str
    gold_event_ids: list[int] = Field(default_factory=list)
    gold_doc_ids: list[str] = Field(default_factory=list)
    gold_dates: list[str] = Field(default_factory=list)
    gold_event_dates: dict[str, str] = Field(default_factory=dict)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _clean_root_label(raw: str | None, code: str) -> str:
    if not raw:
        return f"CAMEO {code}"
    low = raw.strip().lower()
    mapping = {
        "make public statement": "public statement",
        "appeal": "diplomatic appeal",
        "express intent to cooperate": "cooperation",
        "consult": "diplomatic consultation",
        "engage in diplomatic cooperation": "diplomatic cooperation",
        "engage in material cooperation": "material cooperation",
        "provide aid": "aid and assistance",
        "yield": "conciliation",
        "investigate": "investigation",
        "demand": "official demand",
        "disapprove": "disapproval and criticism",
        "reject": "rejection and refusal",
        "threaten": "threat and warning",
        "protest": "protest and demonstration",
        "exhibit force posture": "military posture",
        "reduce relations": "diplomatic reduction",
        "coerce": "coercion and sanctions",
        "assault": "armed assault",
        "fight": "armed clash",
        "use unconventional mass violence": "mass violence",
    }
    return mapping.get(low, low)


def build_dataset(out_dir: Path | None = None) -> dict[str, Any]:
    """Query `gdelt_rag_eval` deterministically (zero LLM calls) and write 40 timeline items."""
    settings = Settings()
    ref = load_reference_tables()
    target_dir = out_dir or Path("evals/datasets/timeline_v1.0.0")
    target_dir.mkdir(parents=True, exist_ok=True)

    answerable_candidates: list[dict[str, Any]] = []
    empty_windows = [
        ("US", "04", "2025-01-05", "2025-01-10"),
        ("GB", "14", "2025-02-02", "2025-02-07"),
        ("FR", "05", "2025-03-01", "2025-03-06"),
        ("DE", "03", "2025-04-04", "2025-04-09"),
        ("JP", "04", "2025-05-01", "2025-05-06"),
        ("IN", "13", "2025-06-02", "2025-06-07"),
        ("AU", "06", "2025-07-03", "2025-07-08"),
        ("CA", "02", "2025-08-01", "2025-08-06"),
    ]

    with psycopg.connect(settings.eval_database_url.get_secret_value()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    e.action_country_iso2,
                    e.root_code,
                    COUNT(DISTINCT d.doc_id) AS n_docs,
                    COUNT(DISTINCT e.event_date) AS n_days,
                    MIN(e.event_date) AS min_d,
                    MAX(e.event_date) AS max_d
                FROM events e
                JOIN documents d
                  ON d.source_uri = e.source_url
                 AND d.event_date = e.event_date
                 AND d.source_type = 'gdelt_event'
                 AND d.deleted_at IS NULL
                WHERE e.action_country_iso2 IS NOT NULL
                  AND e.event_date BETWEEN '2026-12-01' AND '2026-12-09'
                GROUP BY e.action_country_iso2, e.root_code
                HAVING COUNT(DISTINCT e.event_date) >= 2
                   AND COUNT(DISTINCT d.doc_id) BETWEEN 3 AND 18
                ORDER BY n_days DESC, n_docs DESC, e.action_country_iso2, e.root_code
                LIMIT 40
                """
            )
            pairs = cur.fetchall()

            for country, root_code, _n_docs, _n_days, min_d, max_d in pairs:
                cc = str(country).strip().upper()
                rc = str(root_code).strip()
                c_name = ref.country_name(cc)
                if not c_name:
                    continue
                cur.execute(
                    """
                    SELECT DISTINCT
                        e.event_id,
                        d.doc_id::text,
                        e.event_date
                    FROM events e
                    JOIN documents d
                      ON d.source_uri = e.source_url
                     AND d.event_date = e.event_date
                     AND d.source_type = 'gdelt_event'
                     AND d.deleted_at IS NULL
                    WHERE e.action_country_iso2 = %s
                      AND e.root_code = %s
                      AND e.event_date BETWEEN %s AND %s
                    ORDER BY e.event_date ASC, e.event_id ASC
                    """,
                    (cc, rc, min_d, max_d),
                )
                ev_rows = cur.fetchall()
                doc_date_map: dict[str, str] = {}
                event_ids: list[int] = []
                dates_set: set[str] = set()
                for eid, did, edate in ev_rows:
                    event_ids.append(int(eid))
                    iso_d = edate.isoformat()
                    doc_date_map[str(did)] = iso_d
                    dates_set.add(iso_d)
                if len(dates_set) < 2 or len(doc_date_map) < 2:
                    continue
                answerable_candidates.append(
                    {
                        "country": cc,
                        "country_name": c_name,
                        "root_code": rc,
                        "topic": _clean_root_label(ref.root_description(rc), rc),
                        "date_from": min_d.isoformat(),
                        "date_to": max_d.isoformat(),
                        "event_ids": event_ids,
                        "doc_ids": list(doc_date_map.keys()),
                        "dates": sorted(dates_set),
                        "doc_date_map": doc_date_map,
                    }
                )
                if len(answerable_candidates) >= 32:
                    break

            verified_empty: list[tuple[str, str, str, str]] = []
            for cc, rc, df, dt_end in empty_windows:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM events e
                    WHERE e.action_country_iso2 = %s
                      AND e.event_date BETWEEN %s AND %s
                    """,
                    (cc, df, dt_end),
                )
                cnt = int((cur.fetchone() or (0,))[0])
                if cnt == 0:
                    verified_empty.append((cc, rc, df, dt_end))

    if len(answerable_candidates) < 32:
        raise RuntimeError(
            f"Expected at least 32 SQL timeline candidates, got {len(answerable_candidates)}"
        )
    if len(verified_empty) < 8:
        raise RuntimeError(f"Expected 8 verified empty windows, got {len(verified_empty)}")

    dev_items: list[TimelineGoldItem] = []
    test_items: list[TimelineGoldItem] = []

    # Stratified split: 8 answerable in dev (every 4th), 24 answerable in test;
    # 2 empty_window in dev, 6 empty_window in test.
    ans_dev_idx = set(range(0, 32, 4))
    dev_counter = 1
    test_counter = 1

    for idx, cand in enumerate(answerable_candidates[:32]):
        is_dev = idx in ans_dev_idx
        split = "dev" if is_dev else "test"
        qid = f"tl_{split}_{dev_counter if is_dev else test_counter:03d}"
        if is_dev:
            dev_counter += 1
        else:
            test_counter += 1
        question = (
            f"Provide a chronological timeline of {cand['topic']} events in "
            f"{cand['country_name']} between {cand['date_from']} and {cand['date_to']}."
        )
        item = TimelineGoldItem(
            qid=qid,
            split=split,
            query_type="answerable",
            question=question,
            date_from=cand["date_from"],
            date_to=cand["date_to"],
            countries=[cand["country"]],
            root_code=cand["root_code"],
            expected_behavior="answer",
            gold_event_ids=cand["event_ids"],
            gold_doc_ids=cand["doc_ids"],
            gold_dates=cand["dates"],
            gold_event_dates=cand["doc_date_map"],
        )
        (dev_items if is_dev else test_items).append(item)

    for idx, (cc, rc, df, dt_end) in enumerate(verified_empty[:8]):
        is_dev = idx < 2
        split = "dev" if is_dev else "test"
        qid = f"tl_{split}_{dev_counter if is_dev else test_counter:03d}"
        if is_dev:
            dev_counter += 1
        else:
            test_counter += 1
        c_name = ref.country_name(cc) or cc
        topic = _clean_root_label(ref.root_description(rc), rc)
        question = (
            f"Provide a chronological timeline of {topic} events in "
            f"{c_name} between {df} and {dt_end}."
        )
        item = TimelineGoldItem(
            qid=qid,
            split=split,
            query_type="empty_window",
            question=question,
            date_from=df,
            date_to=dt_end,
            countries=[cc],
            root_code=rc,
            expected_behavior="abstain",
        )
        (dev_items if is_dev else test_items).append(item)

    dev_path = target_dir / "dev.jsonl"
    test_path = target_dir / "test.jsonl"
    dev_path.write_text(
        "\n".join(it.model_dump_json() for it in dev_items) + "\n", encoding="utf-8"
    )
    test_path.write_text(
        "\n".join(it.model_dump_json() for it in test_items) + "\n", encoding="utf-8"
    )

    manifest = {
        "schema_version": "1.0",
        "dataset_name": "timeline",
        "dataset_version": "1.0.0",
        "gold_source": "deterministic_sql",
        "source_database": "gdelt_rag_eval",
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "counts": {
            "total": len(dev_items) + len(test_items),
            "dev": len(dev_items),
            "test": len(test_items),
            "dev_answerable": sum(1 for x in dev_items if x.query_type == "answerable"),
            "dev_empty_window": sum(1 for x in dev_items if x.query_type == "empty_window"),
            "test_answerable": sum(1 for x in test_items if x.query_type == "answerable"),
            "test_empty_window": sum(1 for x in test_items if x.query_type == "empty_window"),
        },
        "sha256": {
            "dev.jsonl": _sha256_file(dev_path),
            "test.jsonl": _sha256_file(test_path),
        },
    }
    (target_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


if __name__ == "__main__":
    print(json.dumps(build_dataset(), indent=2))
