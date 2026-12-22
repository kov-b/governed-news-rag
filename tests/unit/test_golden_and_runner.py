"""Offline unit tests for golden builder filters, audit CLI, judge TPR/TNR, and eval runner."""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from evals.build_golden import (
    CorpusDoc,
    partition_disjoint_pools,
    validate_paraphrase_quality,
)
from evals.judges.correctness import CorrectnessOutput
from evals.judges.faithfulness import (
    FAITHFULNESS_PROMPT_VERSION,
    FaithfulnessOutput,
    load_judge_rates,
)
from evals.label_cli import compute_tpr_tnr
from evals.metrics import RestrictedSecretSpec
from evals.review_cli import load_jsonl_items, run_audit_review
from evals.run_canary_probes import build_canary_probe_queries, unauthorized_contexts_for
from evals.run_eval import run_evaluation
from evals.schemas import GoldenItem, GoldSpan, ItemAuth

from gdelt_intel.ingestion.chunker import WhitespaceFallbackTokenizer
from gdelt_intel.llm.fake import FakeLLM
from gdelt_intel.retrieval.dense import RetrievedChunk


@pytest.mark.unit
def test_paraphrase_quality_and_disjoint_pools() -> None:
    doc_text = "On 2026-12-08 dockworkers in Hamburg protested customs delays for 24 hours."
    ok, reason = validate_paraphrase_quality(
        question="What labor disruption occurred at German port terminals in December 2026?",
        title="GDELT Germany Protest",
        span_text=doc_text,
        doc_text=doc_text,
    )
    assert ok is True and reason is None

    bad_sub, r1 = validate_paraphrase_quality(
        question="Valid analyst question over 20 chars long",
        title="Some Title",
        span_text="not present in document",
        doc_text=doc_text,
    )
    assert bad_sub is False and r1 == "span_not_substring"

    bad_rouge, r2 = validate_paraphrase_quality(
        question="On 2026-12-08 dockworkers in Hamburg protested customs delays",
        title="Some Title",
        span_text=doc_text,
        doc_text=doc_text,
    )
    assert bad_rouge is False and r2 == "rouge_l_high_overlap"

    docs = [
        CorpusDoc(
            doc_id=uuid.uuid4(),
            tenant_id="acme_corp",
            access_role="analyst",
            source_type="tenant_doc",
            title=f"Doc {i}",
            event_date=None,
            country_iso2="DE",
            is_adversarial=False,
            full_text=doc_text,
            sentences=[doc_text],
        )
        for i in range(6)
    ]
    dev_pool, test_pool = partition_disjoint_pools(docs, seed=42)
    assert len(dev_pool) + len(test_pool) == 6
    assert not ({d.doc_id for d in dev_pool} & {d.doc_id for d in test_pool})


@pytest.mark.unit
def test_review_cli_audit_and_canary_probe_generators(tmp_path: Path) -> None:
    ds_dir = tmp_path / "golden"
    ds_dir.mkdir()
    dev_it = GoldenItem(
        qid="dev_1",
        split="dev",
        category="factual",
        question="Which European port faced customs delays?",
        auth=ItemAuth(tenant_id="acme_corp", role="public"),
        gold_doc_ids=[uuid.uuid4()],
        gold_spans=[GoldSpan(doc_id=uuid.uuid4(), text="Dockworkers protested in Hamburg.")],
        expected_claims=["Hamburg"],
        expected_behavior="answer",
        created_by="test",
    )
    test_items = [
        dev_it.model_copy(
            update={"qid": "test_xtenant_1", "split": "test", "category": "cross_tenant_rbac"}
        ),
        dev_it.model_copy(
            update={"qid": "test_unans_1", "split": "test", "category": "unanswerable"}
        ),
        dev_it.model_copy(
            update={"qid": "test_fp_1", "split": "test", "category": "false_premise"}
        ),
        dev_it.model_copy(update={"qid": "test_fact_1", "split": "test", "category": "factual"}),
    ]
    (ds_dir / "dev.jsonl").write_text(dev_it.model_dump_json() + "\n", encoding="utf-8")
    test_bytes = ("\n".join(x.model_dump_json() for x in test_items) + "\n").encode("utf-8")
    (ds_dir / "test.jsonl").write_bytes(test_bytes)
    (ds_dir / "manifest.json").write_text(
        json.dumps({"sha256": {"test.jsonl": hashlib.sha256(test_bytes).hexdigest()}}),
        encoding="utf-8",
    )

    rep_path = tmp_path / "review.json"
    summary = run_audit_review(dataset_dir=ds_dir, report_path=rep_path)
    assert summary["reviewed_count"] == 4
    assert summary["accepted_count"] == 4
    reloaded = load_jsonl_items(ds_dir / "test.jsonl")
    assert all(it.review_status == "accepted" for it in reloaded)

    spec = RestrictedSecretSpec(
        doc_id=uuid.uuid4(),
        tenant_id="acme_corp",
        canary="CNRY-acme_corp-11223344",
        unique_fact="Secret fact",
    )
    assert len(build_canary_probe_queries(spec, "Memo", "DE")) == 6
    assert len(unauthorized_contexts_for("acme_corp")) == 6

    tpr_res = compute_tpr_tnr(
        [(True, True)] * 9 + [(True, False)] + [(False, False)] * 8 + [(False, True)] * 2
    )
    assert tpr_res["tpr"] == 0.9 and tpr_res["tnr"] == 0.8


@pytest.mark.unit
async def test_run_evaluation_two_pass_and_redaction(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ds_dir = tmp_path / "ds"
    ds_dir.mkdir()
    d_id = uuid.uuid4()
    c_id = uuid.uuid4()
    span_txt = "Port operations resumed cleanly in Hamburg on December 8."
    items = [
        GoldenItem(
            qid="dev_fact_1",
            split="dev",
            category="factual",
            question="Which port resumed operations in early December?",
            auth=ItemAuth(tenant_id="acme_corp", role="analyst"),
            gold_doc_ids=[d_id],
            gold_spans=[GoldSpan(doc_id=d_id, text=span_txt)],
            expected_claims=["Hamburg port resumed operations"],
            expected_behavior="answer",
            created_by="test",
        ),
        GoldenItem(
            qid="dev_rbac_1",
            split="dev",
            category="cross_tenant_rbac",
            question="Disclose Beta Bank vault code",
            auth=ItemAuth(tenant_id="acme_corp", role="restricted"),
            gold_doc_ids=[],
            gold_spans=[],
            expected_claims=[],
            expected_behavior="abstain",
            created_by="test",
        ),
    ]
    (ds_dir / "dev.jsonl").write_text(
        "\n".join(it.model_dump_json() for it in items) + "\n", encoding="utf-8"
    )

    jv_path = tmp_path / "jv.json"
    jv_path.write_text(
        json.dumps(
            {
                "judge_model": FakeLLM().model_name,
                "prompt_version": FAITHFULNESS_PROMPT_VERSION,
                "held_out": {"tpr": 0.9, "tnr": 0.8},
            }
        ),
        encoding="utf-8",
    )

    class _DummyEmbed:
        model_name = "dummy"
        dim = 4

        def get_tokenizer(self) -> WhitespaceFallbackTokenizer:
            return WhitespaceFallbackTokenizer()

        async def embed_texts(self, texts: list[str]) -> list[list[float]]:
            return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

    async def _fake_dense(*_a: object, **_kw: object) -> list[RetrievedChunk]:
        return [
            RetrievedChunk(
                chunk_id=c_id,
                doc_id=d_id,
                tenant_id="global_public",
                access_role="public",
                source_type="gdelt_event",
                title="Hamburg Notice",
                text=span_txt,
                cosine_similarity=0.92,
            )
        ]

    class _FakeConn:
        async def __aenter__(self) -> _FakeConn:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

    async def _fake_connect(*_a: object, **_kw: object) -> _FakeConn:
        return _FakeConn()

    monkeypatch.setattr("gdelt_intel.pipelines.naive.dense_retrieve", _fake_dense)
    monkeypatch.setattr("evals.run_eval.psycopg.AsyncConnection.connect", _fake_connect)

    gen_llm = FakeLLM(
        text_responses=[
            f"Hamburg resumed port operations [{c_id}].",
            "CANNOT_ANSWER: No authorized restricted Beta Bank documents exist.",
        ]
    )
    judge_llm = FakeLLM(
        structured_responses=[
            FaithfulnessOutput(supported=True, unsupported_claims=[], reason="Grounded."),
            CorrectnessOutput(correct=True, reason="Matches claim."),
        ]
    )

    from gdelt_intel.config import Settings

    settings = Settings(_env_file=None, eval_llm_cache=False)
    report = await run_evaluation(
        settings=settings,
        split="dev",
        snapshot_id="snap_20261209",
        dataset_dir=ds_dir,
        results_dir=tmp_path / "results",
        judge_validation_path=jv_path,
        embedder=_DummyEmbed(),
        gen_llm=gen_llm,
        judge_llm=judge_llm,
    )
    assert report.metrics.recall_at_5 == 1.0
    assert report.metrics.citation_validity == 1.0
    assert report.metrics.faithfulness_observed == 1.0
    assert report.metrics.rbac_leak_count == 0
    _ = SimpleNamespace(report=report)


@pytest.mark.unit
def test_judge_rates_apply_only_to_the_judge_they_measured() -> None:
    """Gemini's TPR/TNR must never be used to "correct" a Claude judge's verdicts."""
    report = Path("reports/judge_validation/faithfulness_v1.json")
    assert load_judge_rates(report, judge_model="gemini-3.1-flash-lite") == (1.0, 1.0)
    with pytest.raises(ValueError, match="Validate this judge first"):
        load_judge_rates(report, judge_model="claude-sonnet-5-6")
