# Evaluation Results Directory

This directory stores **immutable** timestamped evaluation and benchmark result JSON artifacts (`schema_version: "1.0"`).

## Immutability Rule
- Every evaluation run writes a new file named `<version>_<name>__<UTC timestamp>.json`.
- Never edit, overwrite, or delete committed result files.
- Superseded runs are recorded in `evals/results/index.json` without modifying the original JSON files.

## Results JSON Schema (`schema_version: "1.0"`)

```json
{
  "schema_version": "1.0",
  "kind": "eval_run",
  "run_id": "v0.2b_hybrid_rerank__2026-12-20T10-15-00Z",
  "version": "v0.2b",
  "git_sha": "abc1234",
  "created_at": "2026-12-20T10:15:00Z",
  "dataset": {"name": "golden", "version": "1.0.0", "split": "test", "n": 210, "sha256": "..."},
  "corpus": {"snapshot_id": "snap_20261212", "n_docs": 0, "n_chunks": 0},
  "trace_level": "L1-generated",
  "config": {"retrieval": {}, "models": {}, "thresholds": {}},
  "environment": {"python": "3.12.x", "cpu": "...", "ram_gb": 16, "llm_model": "...", "judge_model": "..."},
  "metrics": {},
  "by_category": {},
  "ci95": {},
  "paired_vs": {},
  "per_query_file": "evals/results/per_query/<run_id>.jsonl"
}
```

Valid `kind` values: `eval_run`, `ingest_run`, `explain_plan`, `ablation_arm`, `ann_sweep`, `security_suite`, `judge_validation`, `cache_eval`, `load_test`, `fault_test`, `governance_drill`, `deploy_check`, `timeline_eval`, `freshness`, `env_snapshot`, `dataset_review`.
