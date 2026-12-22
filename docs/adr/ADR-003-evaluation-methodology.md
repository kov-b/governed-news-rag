# ADR-003: Evaluation Methodology, Golden Dataset Discipline & Calibrated Judging
- **Status:** accepted
- **Date / author:** 2026-12-09 / engineering team

## Context and constraints
Phase 2 establishes the offline benchmark harness used across Phases 2–10 (`v0.1` through `v1.1`) on a MacBook Pro (8 GB RAM) running PostgreSQL 18 + pgvector and Google AI Studio Free-Tier Gemini (`gemini-3.5-flash-lite` generator, `gemini-3.1-flash-lite` judge, `$0` API spend cap per `DEV-001`).
The evaluation system must measure:
1. Retrieval accuracy across future chunking/header changes without invalidating ground truth;
2. Zero cross-tenant or cross-role ACL leakage across all query categories and canary probes;
3. Calibrated LLM-as-judge truthfulness metrics without model self-grading bias or test-split overfitting;
4. Paired statistical significance across small per-category slices (`n = 6` to `45`).

## Decision drivers and non-goals
- **Chunking-invariant relevance:** Relevance labels must survive Phase 3 contextual headers and any parent-child or chunk-size experiments.
- **Strict DEV/TEST isolation:** Prompts, rerankers, and judge rubrics may be tuned ONLY on DEV; TEST runs once per milestone version (`v0.1`, `v0.2a`, `v0.2b`, `v0.2c`, `v0.3`, `v0.4`, `v1.1`).
- **Bias-corrected judging:** Raw judge pass rates conflate true faithfulness with judge `TPR`/`TNR` (`faithfulness_v1` initially yielded `TPR = 0.04` on `tune` before calibration to `faithfulness_v2`).
- **Privacy & zero secret leakage (`S10`, `S11`):** Per-query logs and traces must never store raw restricted text or clear `CNRY-` canary strings.
- **Non-goals:** Optimizing human-subject crowdsourcing UIs or billing paid frontier judges before baseline ablations validate bottlenecks.

## Options considered (with measurements and src tags where empirical)
1. **Relevance labeling:** Chunk-ID sets vs **exact character-span substrings + fuzzy token coverage** (`span_char_coverage >= 0.70` or token containment `>= 0.80`). Chunk IDs break whenever chunk boundaries or headers change; span substrings generated against frozen snapshot `snap_20261209` (3,273<!--[src:data/snapshots/snap_20261209.manifest.json#table_counts.documents]--> docs) remain invariant across every future index version.
2. **Dataset splitting:** Random query split vs **stratified document-disjoint split (`golden_v1.0.0`)**. Document-disjoint partitioning produced 90<!--[src:evals/datasets/golden_v1.0.0/manifest.json#total_counts.dev]--> DEV and 210<!--[src:evals/datasets/golden_v1.0.0/manifest.json#total_counts.test]--> TEST items with 0<!--[src:evals/datasets/golden_v1.0.0/manifest.json#disjoint_doc_overlap_count]--> shared `gold_doc_ids`, enforced with ROUGE-L `< 0.60` (2<!--[src:evals/datasets/golden_v1.0.0/manifest.json#quality_rejections.rouge_l_high_overlap]--> filtered), anti-title-copy checks, and 120<!--[src:reports/dataset_review/golden_v1_review.json#reviewed_count]--> audited TEST items (0<!--[src:reports/dataset_review/golden_v1_review.json#rejected_count]--> rejected).
3. **Judge calibration & prevalence estimation:** Uncalibrated self-judging vs **distinct judge model (`gemini-3.1-flash-lite` != `gemini-3.5-flash-lite`) validated on `100` DEV labels (`50 tune / 50 held_out`) + Rogan-Gladen correction**. Inspecting only `tune` errors fixed `chunk_id` alignment in `evals/label_cli.py` and refined `evals/judges/faithfulness.py` to `faithfulness_v2` (2<!--[src:reports/judge_validation/faithfulness_v1.json#prompt_iterations]--> iterations), lifting held-out validation (50<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.n]--> items) to `TPR =` 1.00<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.tpr]--> (`95% CI`: [0.8668<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.tpr_ci95[0]]-->, 1.0<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.tpr_ci95[1]]-->]) and `TNR =` 1.00<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.tnr]-->.
4. **Statistical testing:** Point estimates only vs **Wilson 95% CIs (binomial proportions), paired bootstrap CIs (`10,000` resamples, seed `1234`), exact McNemar two-sided p-value (paired Hit@5 comparisons), and Rule-of-Three zero-event upper bounds**. On 1,080<!--[src:reports/security/phase2_canary_probes.json#total_probes]--> unauthorized retrieval canary probes with 0<!--[src:reports/security/phase2_canary_probes.json#leak_count]--> leaks, the 95% upper bound on leakage rate is 0.00277<!--[src:reports/security/phase2_canary_probes.json#zero_event_upper_bound_95]-->.

## Chosen option and rationale
Adopted **span-based document-disjoint `golden_v1.0.0` + calibrated distinct judge + Rogan-Gladen + bootstrap/McNemar/Wilson statistics + immutable JSON reports with three trace levels**:
<!-- claims:ignore -->
- **L1-generated (`v0.1`, DEV/TEST):** Full retrieved chunk IDs/scores, redacted answers (`CNRY-*` stripped), binary verdicts, per-stage latencies (`embed`, `dense`, `llm`), and normalized list costs recorded in immutable JSON under `evals/results/`. `v0.1` DEV already diagnosed `Recall@5 = 0.3482` vs `Recall@20 = 0.5446` (+19.64 pp headroom inside top-20) and `false_abstention_rate = 53.57%` with `0` RBAC leaks.
- **L2-curated / L3-verified:** Reserved for `error_analysis/` dissections and Phase 9/10 production trace samples without any Test contamination.
<!-- /claims:ignore -->

## Security and privacy consequences
- All dataset generation queries (`evals/build_golden.py`) execute `app_maint` absence checks strictly offline and assert `"CNRY-" not in` `dev.jsonl` / `test.jsonl`.
- Evaluation retrieval runs solely through `app_reader` + `tenant_tx` PostgreSQL RLS (`evals/run_eval.py`), writing redacted `answer_text` and skipping restricted chunk snippets (`[REDACTED_RESTRICTED_CHUNK]`) in error-analysis exports (`S10`).
- Zero API keys or local username paths appear in repo artifacts (`scripts/privacy_check.py` + `gitleaks`).

## Reliability and performance consequences
- Free-Tier RPM (`~10–15 RPM`) and daily RPD limits (`500` RPD per Flash-Lite model, `20` RPD on `gemini-3.8-flash`) are absorbed cleanly using serialized `Semaphore(1)` judge calls, `ThinkingConfig(thinking_budget=0)` for non-lite thinking Flash models, `RetryInfo`-aware `429` exponential backoff for RPM bursts, and immediate fail-fast re-raise on `PerDay` limits so long runs never burn retries fruitlessly.

## Cost and operational consequences
<!-- claims:ignore -->
- Actual execution spend stays **\$0.00** on Google AI Studio Free Tier (`LLM_PROVIDER=gemini` with no Cloud billing account attached).
<!-- /claims:ignore -->
- Reports still compute normalized Dec 2026 list cost via `config/pricing.yaml` (`v0.1` DEV normalized rate: $0.69<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.cost_usd_per_1k_queries]--> per 1K queries) so architectural cost comparisons across `v0.1`–`v1.1` remain realistic.

## Reversibility and migration path
- `evals/datasets/golden_v1.0.0/` is immutable by SHA-256 once `make gate P=2` locks `v1.0.0`; future benchmarks must increment version (`golden_v1.1.0`) rather than editing `v1.0.0` in place.
- Switching providers or judge models requires updating only `.env` (`LLM_MODEL`, `JUDGE_MODEL`) and `config/pricing.yaml` without touching metric, stat, or harness schemas.

## Validation plan and evidence
- Verified unit accuracy across `35` hand-computed cases in `tests/unit/test_eval_metrics_and_stats.py` and offline runner/dataset invariants in `tests/unit/test_golden_and_runner.py`.
- Verified `v0.1` DEV (90<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#dataset.n]--> items, 0<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.rbac_leak_count]--> RBAC leaks), 1,080<!--[src:reports/security/phase2_canary_probes.json#total_probes]--> canary probes (0<!--[src:reports/security/phase2_canary_probes.json#leak_count]--> leaks), and `faithfulness_v2` 50<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.n]-->-item held-out calibration (`TPR` 1.00<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.tpr]--> / `TNR` 1.00<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.tnr]-->).
- All claims verified via `scripts/claims.py verify` before commit.

## Revisit trigger and owner
- Revisit whenever: (a) a new model family replaces `gemini-3.5-flash-lite` / `gemini-3.1-flash-lite` (re-run `evals/label_cli.py --validate`), (b) `TEST` split leakage or prompt drift invalidates `golden_v1.0.0`, or (c) Phase 5 adds end-to-end tool-use trace assertions (`L2/L3` metrics). Owner: repository maintainer.
