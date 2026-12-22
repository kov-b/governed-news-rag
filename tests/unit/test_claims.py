"""Unit tests for scripts/claims.py and scripts/build_ledger.py."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import build_ledger  # noqa: E402
import claims  # noqa: E402

SAMPLE_FIXTURE = REPO_ROOT / "tests" / "fixtures" / "sample_results.json"


def _setup_workspace(tmp_path: Path) -> Path:
    fixture_dest = tmp_path / "evals" / "results" / "sample.json"
    fixture_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(SAMPLE_FIXTURE, fixture_dest)

    second_dest = tmp_path / "evals" / "results" / "improved.json"
    data = json.loads(SAMPLE_FIXTURE.read_text(encoding="utf-8"))
    data["metrics"]["recall_at_5"] = 0.8123
    data["metrics"]["latency_ms"]["p50"] = 1.8
    second_dest.write_text(json.dumps(data), encoding="utf-8")
    return tmp_path


@pytest.mark.unit
@pytest.mark.parametrize(
    "snippet",
    [
        "Recall is 0.724[src:evals/results/sample.json#metrics.recall_at_5].",
        "Recall is 72.4%[src:evals/results/sample.json#metrics.recall_at_5].",
        "Recall is 81.2% [src:evals/results/improved.json#metrics.recall_at_5].",
        "p50 latency is 142 ms[src:evals/results/sample.json#metrics.latency_ms.p50].",
        "p50 latency is 1.8 s[src:evals/results/improved.json#metrics.latency_ms.p50].",
        "Cost is $0.42[src:evals/results/sample.json#metrics.cost_usd_per_1k_queries].",
        "Docs selected: 3,214[src:evals/results/sample.json#metrics.selected_docs].",
        "First item score: 0.812[src:evals/results/sample.json#items[0].score].",
        (
            "Delta is +8.8 pp"
            "[src:evals/results/improved.json#metrics.recall_at_5"
            " - evals/results/sample.json#metrics.recall_at_5]."
        ),
        "Drop is \u221218.0%[src:evals/results/sample.json#metrics.delta_drop].",
        (
            "Ratio is 1.1\u00d7"
            "[src:evals/results/improved.json#metrics.recall_at_5"
            " / evals/results/sample.json#metrics.recall_at_5]."
        ),
        (
            "Relative change is +12.1%"
            "[src:rel(evals/results/improved.json#metrics.recall_at_5,"
            " evals/results/sample.json#metrics.recall_at_5)]."
        ),
        (
            "Latency drop is -98.7%"
            "[src:rel(evals/results/improved.json#metrics.latency_ms.p50,"
            " evals/results/sample.json#metrics.latency_ms.p50)]."
        ),
    ],
)
def test_claims_verify_valid_forms(tmp_path: Path, snippet: str) -> None:
    root = _setup_workspace(tmp_path)
    md = root / "doc.md"
    md.write_text(snippet + "\n", encoding="utf-8")
    assert claims.verify_file(root, md) == []


@pytest.mark.unit
def test_claims_verify_rounding_half_up_and_mismatch(tmp_path: Path) -> None:
    root = _setup_workspace(tmp_path)
    md = root / "bad.md"
    md.write_text(
        "Wrong 0.725[src:evals/results/sample.json#metrics.recall_at_5].\n", encoding="utf-8"
    )
    errs = claims.verify_file(root, md)
    assert len(errs) == 1
    assert "mismatch" in errs[0]


@pytest.mark.unit
def test_claims_verify_missing_file_and_key(tmp_path: Path) -> None:
    root = _setup_workspace(tmp_path)
    md = root / "missing.md"
    md.write_text(
        "A 1.0[src:evals/results/missing.json#metrics.x]\n"
        "B 1.0[src:evals/results/sample.json#metrics.nonexistent]\n"
        "C 1.0[src:evals/results/sample.json#items[9].score]\n",
        encoding="utf-8",
    )
    errs = claims.verify_file(root, md)
    assert len(errs) == 3


@pytest.mark.unit
def test_claims_verify_sign_mismatch_and_malformed_tag(tmp_path: Path) -> None:
    root = _setup_workspace(tmp_path)
    md = root / "sign.md"
    md.write_text(
        "Bad sign +18.0%[src:evals/results/sample.json#metrics.delta_drop]\n"
        "Orphan text [src:evals/results/sample.json#metrics.recall_at_5]\n",
        encoding="utf-8",
    )
    errs = claims.verify_file(root, md)
    assert len(errs) == 2


@pytest.mark.unit
def test_claims_ignores_code_blocks_inline_code_and_ignore_regions(tmp_path: Path) -> None:
    root = _setup_workspace(tmp_path)
    md = root / "ignored.md"
    md.write_text(
        "Inline `99.9%` and `0.999[src:missing.json#x]`.\n\n"
        "```markdown\n"
        "Example 0.812[src:missing.json#x] and 50%\n"
        "```\n\n"
        "    indented 99.9%\n\n"
        "<!-- claims:ignore -->\n"
        "Target >= 95% and < 350 ms\n"
        "<!-- /claims:ignore -->\n",
        encoding="utf-8",
    )
    assert claims.verify_file(root, md) == []
    assert claims.lint_file(md) == []


@pytest.mark.unit
def test_claims_lint_flags_untagged_units_and_exempts_confidence(tmp_path: Path) -> None:
    md = tmp_path / "lint.md"
    md.write_text(
        "Valid 95% CI, 95% upper bound, 95% confidence.\n"
        "Tagged 72.4%[src:evals/results/sample.json#metrics.recall_at_5].\n"
        "Untagged 85.0% and 120 ms and $1.50 and 2.5 s.\n",
        encoding="utf-8",
    )
    errs = claims.lint_file(md)
    assert len(errs) == 4


@pytest.mark.unit
def test_claims_strip_outputs_clean_text_and_fails_on_bad_claim(tmp_path: Path) -> None:
    root = _setup_workspace(tmp_path)
    good = root / "good.md"
    good.write_text(
        "Recall 72.4%[src:evals/results/sample.json#metrics.recall_at_5]!\n", encoding="utf-8"
    )
    assert claims.strip_file(root, good) == "Recall 72.4%!\n"

    bad = root / "bad.md"
    bad.write_text(
        "Recall 99.9%[src:evals/results/sample.json#metrics.recall_at_5]!\n", encoding="utf-8"
    )
    with pytest.raises(ValueError):
        claims.strip_file(root, bad)


@pytest.mark.unit
def test_claims_cli_exit_codes(tmp_path: Path) -> None:
    root = _setup_workspace(tmp_path)
    good = root / "good.md"
    good.write_text(
        "Recall 72.4%[src:evals/results/sample.json#metrics.recall_at_5].\n", encoding="utf-8"
    )
    assert claims.main(["verify", str(good), "--root", str(root)]) == 0
    assert claims.main(["lint", str(good), "--root", str(root)]) == 0
    assert claims.main(["strip", str(good), "--root", str(root)]) == 0


@pytest.mark.unit
def test_build_ledger_generates_verifiable_markdown(tmp_path: Path) -> None:
    root = _setup_workspace(tmp_path)
    (root / "docs").mkdir(exist_ok=True)
    ledger_md = build_ledger.build_ledger(root)
    ledger_path = root / "docs" / "metrics_ledger.md"
    ledger_path.write_text(ledger_md, encoding="utf-8")
    assert "## Kind: `eval_run`" in ledger_md
    assert claims.verify_file(root, ledger_path) == []


@pytest.mark.unit
def test_a_tag_in_a_comment_is_checked_like_any_other(tmp_path: Path) -> None:
    (tmp_path / "r.json").write_text('{"m": {"recall": 0.504}}', encoding="utf-8")
    page = tmp_path / "page.md"
    page.write_text("Recall 0.504<!--[src:r.json#m.recall]--> at 5.\n", encoding="utf-8")
    assert claims.verify_file(tmp_path, page) == []
    assert claims.strip_file(tmp_path, page) == "Recall 0.504 at 5.\n"
    page.write_text("Recall 0.604<!--[src:r.json#m.recall]--> at 5.\n", encoding="utf-8")
    assert len(claims.verify_file(tmp_path, page)) == 1
