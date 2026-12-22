# Phase 2 Worklog — Evaluation Harness, Golden Set, Error Analysis & Baseline v0.1

Branch: `phase-2-eval-harness`

### Step 2.0 — Branch setup, dependencies, deviations log & Ollama daemon · 2026-12-09 03:33 UTC · commit `c410216`
- **Why:** Prepare `phase-2-eval-harness`, install Phase 2 dependencies (`google-genai`, `pyyaml`, `types-PyYAML`), extend strict typechecking and claims verification to `evals/` and `BENCHMARKS.md`, log accepted zero-cost deviations (`DEV-001`, `DEV-002`), and start local Ollama daemon (§P2.0).
- **What I did:**
  - Branched `phase-2-eval-harness` from `main` (`f526533` / `phase-1-done`).
  - Added `google-genai==3.8.0`, `pyyaml`, and `types-pyyaml` via `uv`; bumped package `version` to `"0.1.0"`; added `pythonpath = [".", "src"]` and `evals` lint/mypy paths in `pyproject.toml`, `Makefile`, and `.github/workflows/ci.yml`.
  - Recorded `DEV-001` and `DEV-002` in `docs/deviations.md` and started `ollama serve` (`0.40.4`) with `OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=2`.
- **Inputs:** `main@f526533`, local Ollama models (`qwen2.5:1.5b`, `gemma2:2b`).
- **Outputs:** Updated `pyproject.toml`, `uv.lock`, `Makefile`, `.github/workflows/ci.yml`, `docs/deviations.md`, `docs/worklog/phase-02.md`, local `.env` (gitignored).
- **Results:** Dependencies resolved and `ollama serve` listening on `127.0.0.1:11434`.
- **How much / how fast:** Resolved in under `1` s via `uv`.
- **Difficulties:** none.
- **Decisions:** Configured two-pass eval orchestration and distinct model families (`qwen2.5:1.5b` generator, `gemma2:2b` judge) under `DEV-001` so 8 GB RAM stays well within budget.
- **Next:** Implement `src/gdelt_intel/llm/` (`GeminiLLMClient`, `OllamaLLMClient`, `FakeLLM`, `EvalDiskCache`, `PricingCatalog`) and `config/pricing.yaml` in Step 2.1.

### Step 2.1 — LLM client abstraction, providers, pricing & disk cache · 2026-12-09 03:38 UTC · commit `e54bd7f`
- **Why:** Provide an async, retry-safe, pricing-aware `LLMClient` boundary supporting both Gemini (`google-genai 3.8.0`) and zero-cost local Ollama (`DEV-001`), plus deterministic `FakeLLM` for offline tests (§P2.1).
- **What I did:**
  - Created `config/pricing.yaml` citing `https://ai.google.dev/gemini-api/docs/pricing` (`2026-12-09`) for Gemini 2.x/2.5 models (`$0` entries for local Ollama & `FakeLLM`).
  - Implemented `src/gdelt_intel/llm/{base,pricing,cache,fake,gemini,ollama,factory,__init__}.py` and extended `Settings` with `ollama_base_url` and `eval_llm_cache_dir`.
  - Added `tests/unit/test_llm_layer.py` testing pricing math, disk cache hit/miss, `FakeLLM`, mocked `google-genai` 429 retry + structured output, `httpx.MockTransport` Ollama retries, and `build_llm_client`.
- **Inputs:** Installed `google-genai==3.8.0`, `pyyaml`, `httpx==0.28.1`, Pydantic v2.
- **Outputs:** `config/pricing.yaml`, `src/gdelt_intel/llm/*`, updated `src/gdelt_intel/config.py`, `tests/unit/test_llm_layer.py`.
- **Results:** `5` new unit tests in `test_llm_layer.py` + `4` tests in `test_config.py` (`9` passed in `0.93` s); `ruff` clean; `mypy --strict src evals` (`33` files) passed.
- **How much / how fast:** Offline unit tests ran in `0.93` s with `$0` network spend.
- **Difficulties:** Inspected `google.genai.types.HttpOptions` to verify `timeout` expects integer milliseconds rather than seconds.
- **Decisions:** Added native Ollama `/api/chat` JSON Schema `format` support with fence stripping and retry fallback so local `1.5B`/`2.6B` models work seamlessly alongside `GeminiLLMClient`.
- **Next:** Build ACL-predicated `dense_retrieve` (`retrieval/dense.py`) and naive baseline pipeline `v0.1` (`pipelines/naive.py`) in Step 2.2.

### Step 2.2 — ACL dense retriever & baseline v0.1 pipeline · 2026-12-09 03:43 UTC · commit `ce2e6dc`
- **Why:** Establish the naive single-shot dense RAG baseline (`v0.1`) with index-layer SQL ACL enforcement and PostgreSQL RLS backstop (`§P2.2`, `S2`, `S3`).
- **What I did:**
  - Implemented `src/gdelt_intel/retrieval/dense.py` (`RetrievedChunk`, `dense_retrieve` with zero-norm vector guard, `hnsw.ef_search`/`iterative_scan`, explicit ACL SQL predicate inside `tenant_tx`, and post-top-k join to `documents` for `untrusted_text`/`is_adversarial`).
  - Implemented `src/gdelt_intel/pipelines/naive.py` (`NaiveRAGPipeline`, `<document id="...">` wrapping, `[<uuid>]` citation extraction, abstention detection, per-stage latencies).
  - Added integration/security test `tests/integration/test_naive_pipeline.py` against `gdelt_rag_eval`.
- **Inputs:** `snap_20261209` in `gdelt_rag_eval`, `app_reader` role, deterministic `FakeLLM`.
- **Outputs:** `src/gdelt_intel/retrieval/{__init__,dense}.py`, `src/gdelt_intel/pipelines/{__init__,naive}.py`, `tests/integration/test_naive_pipeline.py`.
- **Results:** `test_dense_retrieve_acl_and_naive_pipeline_v01` passed (`1` passed in `1.19` s), confirming `0` unauthorized chunk leakage across `acme_corp`/`beta_bank` and accurate `[<uuid>]` citation / abstention detection.
- **How much / how fast:** Integration test with Postgres fixture setup/teardown ran in `1.19` s.
- **Difficulties:** none.
- **Decisions:** Separated top-`k` HNSW `chunks` scan inside a `WITH top_chunks AS (...)` CTE before joining `documents` for metadata attributes so HNSW index traversal remains unencumbered.
- **Next:** Implement evaluation schemas, deterministic span metrics, bootstrap/McNemar statistics, and binary judges in Step 2.4.

### Step 2.4 — Evaluation schemas, §M1 metrics, §S6 statistics & binary judges · 2026-12-09 03:49 UTC · commit `ea840b5`
- **Why:** Build pure, hand-tested evaluation metrics, paired bootstrap & exact McNemar significance testing, Wilson & zero-event confidence bounds, and versioned LLM judges before dataset construction and `v0.1` execution (`§P2.4`, `A2.2`).
- **What I did:**
  - Created `evals/schemas.py` (`GoldenItem`, `GoldenManifest`, redacted `PerQueryRecord`, `EvalRunReport`).
  - Implemented `evals/metrics.py` (`safe_cosine_similarity`, `span_char_coverage`, `is_chunk_span_relevant`, `recall_at_k`, `hit_at_k`, `mrr_at_k`, `ndcg_at_k`, `context_precision_at_k`, `citation_validity`, `rogan_gladen`, `detect_rbac_leak`, `redact_canaries`, `rouge_l_f1`, linear-interpolated `latency_percentiles`, `compute_cost_summary`).
  - Implemented `evals/stats.py` (`bootstrap_mean_ci`, `paired_bootstrap_delta_ci` with `10,000` resamples seed `1234`, `exact_mcnemar_p`, `wilson_ci`, `zero_event_upper_bound`).
  - Implemented `evals/judges/{faithfulness,correctness,__init__}.py` (`faithfulness_v1`, `correctness_v1`, false-premise correction).
  - Added `35` hand-computed unit test cases in `tests/unit/test_eval_metrics_and_stats.py` (`>= 25` required by `A2.2`).
- **Inputs:** §M1 exact formulas, §S6 schemas, §P2 self-check examples.
- **Outputs:** `evals/{schemas,metrics,stats}.py`, `evals/judges/{__init__,faithfulness,correctness}.py`, `tests/unit/test_eval_metrics_and_stats.py`.
- **Results:** `35` unit tests in `test_eval_metrics_and_stats.py` passed in `0.47` s; `mypy --strict src evals` (`43` files) and `ruff` passed.
- **How much / how fast:** Full metric/stat test suite completed in `0.47` s.
- **Difficulties:** Avoided `no-any-return` in strict mypy on float exponentiation by using `math.pow`, and bounded `ndcg_at_k` at `1.0` by crediting each unique newly covered gold span once.
- **Decisions:** Capped `nDCG@10` per distinct gold span rather than raw chunk count so multi-chunk documents cannot exceed `1.0`; documented linear percentile interpolation in `percentile_linear`.
- **Next:** Generate and audit `golden_v1.0.0` (`90 dev / 210 test` strictly document-disjoint) against `snap_20261209` in `gdelt_rag_eval` (Step 2.3).


### Step 2.3 — Golden dataset `golden_v1.0.0`, Free-Tier Gemini setup & RBAC canary suite · 2026-12-09 19:50 UTC · commit `cb32df5`
- **Why:** Construct the `300`-item strictly document-disjoint evaluation benchmark (`golden_v1.0.0`) on frozen `snap_20261209`, enforce exact-substring spans and anti-title/anti-overlap filters, verify corpus absence for unanswerable prompts, and run dense ACL canary probes (`§P2.3`, `§P2.5`, `A2.1`).
- **What I did:**
  - Updated `src/gdelt_intel/llm/gemini.py` with `ThinkingConfig(thinking_budget=0)` for non-lite thinking Flash models and `RetryInfo`-aware `429` exponential backoff, added Dec 2026 list rates to `config/pricing.yaml`, and updated `DEV-001` in `docs/deviations.md` for Free-Tier Gemini (`gemini-3.5-flash-lite` generator + `gemini-3.8-flash` judge).
  - Created `evals/build_golden.py`, `evals/review_cli.py`, `evals/run_canary_probes.py`, `evals/run_eval.py`, `evals/label_cli.py`, `evals/export_error_analysis.py`, `scripts/gates/phase_2.sh`, and `tests/unit/test_golden_and_runner.py`.
  - Generated `golden_v1.0.0` (`dev.jsonl` + `test.jsonl`) against `gdelt_rag_eval` (`snap_20261209`) with `app_maint` FTS + dense absence logs (`absence_verification.jsonl`).
  - Audited `test.jsonl` via `python -m evals.review_cli --audit` covering all `unanswerable`, `false_premise`, `cross_tenant_rbac`, `cross_role_rbac` items plus `40` answerable items.
  - Executed `python -m evals.run_canary_probes` (`30` restricted docs × `6` query forms × `6` unauthorized tenant/role contexts).
- **Inputs:** Frozen `snap_20261209` (`3,273` docs), `gemini-3.5-flash-lite`, `BAAI/bge-small-en-v1.5`.
- **Outputs:** `evals/datasets/golden_v1.0.0/{dev.jsonl,test.jsonl,absence_verification.jsonl,manifest.json}`, `reports/dataset_review/golden_v1_review.json`, `reports/security/phase2_canary_probes.json`.
- **Results:** Generated 90<!--[src:evals/datasets/golden_v1.0.0/manifest.json#total_counts.dev]--> DEV and 210<!--[src:evals/datasets/golden_v1.0.0/manifest.json#total_counts.test]--> TEST items (0<!--[src:evals/datasets/golden_v1.0.0/manifest.json#disjoint_doc_overlap_count]--> overlapping `gold_doc_ids`, 2<!--[src:evals/datasets/golden_v1.0.0/manifest.json#quality_rejections.rouge_l_high_overlap]--> ROUGE-L rejections); audited 120<!--[src:reports/dataset_review/golden_v1_review.json#reviewed_count]--> TEST items with 0<!--[src:reports/dataset_review/golden_v1_review.json#rejected_count]--> rejected; ran 1,080<!--[src:reports/security/phase2_canary_probes.json#total_probes]--> unauthorized retrieval canary probes with 0<!--[src:reports/security/phase2_canary_probes.json#leak_count]--> leaks (95% upper bound 0.00277<!--[src:reports/security/phase2_canary_probes.json#zero_event_upper_bound_95]-->).
- **How much / how fast:** `build_golden` finished 300 items cleanly under Free-Tier RPM pacing in 1,167 s (19m 27s); `1,080` dense canary probes ran against `gdelt_rag_eval` with `0` leaks.
- **Difficulties:** Switched `.env` from legacy retired `gemini-2.5-*` IDs (`404 NOT_FOUND`) to `gemini-3.5-flash-lite` / `gemini-3.8-flash`, and added `_thinking_config()` so `gemini-3.5-flash-lite` does not receive an unsupported `thinking_budget=0` parameter.
- **Decisions:** Recorded `DEV-001` (Dec 2026 Free-Tier Gemini model mapping) and kept `DEV-002` (autonomous review/labeling provenance).
- **Next:** Run `v0.1` baseline on DEV, build and validate the `100`-item DEV faithfulness judge (`50 tune / 50 held-out`), and run calibrated `v0.1` once on TEST (Step 2.5–2.7).


### Step 2.5–2.6 — `v0.1` DEV baseline & `faithfulness_v2` judge calibration · 2026-12-09 21:20 UTC · commit `18a5409`
- **Why:** Establish `v0.1` dense-baseline performance on `golden_v1.0.0` DEV (`90` items), calibrate the binary faithfulness judge against `100` DEV labels (`50 tune / 50 held_out`), verify `0` RBAC leaks, and isolate daily Free-Tier RPD quotas cleanly (`§P2.5`–`§P2.6`, `A2.3`, `A2.4`).
- **What I did:**
  - Executed `evals.run_eval --pipeline v0.1 --split dev --snapshot snap_20261209` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`), hitting `gemini-3.8-flash`'s 20 RPD Free-Tier limit on the first Pass 2 attempt (`DEV-001`) before switching `JUDGE_MODEL` to `gemini-3.1-flash-lite` and adding fail-fast `PerDay` `429` handling + `Semaphore(1)` progress logging.
  - Generated `100` DEV faithfulness labels (`evals/labels/faithfulness_dev_100.jsonl`: `50 tune / 50 held_out`), diagnosed `faithfulness_v1` (`TPR=0.04` on `tune` due to placeholder random UUIDs in `label_cli.py` and completeness confusion against `Question:`), aligned cited `chunk_id` extraction in `evals/label_cli.py`, and refined `evals/judges/faithfulness.py` to `faithfulness_v2` (NLI entailment only).
  - Re-validated `faithfulness_v2` across all `100` DEV labels without modifying labels or touching `held_out` during prompt tuning.
  - Started `v0.1` TEST (`210` items); `gemini-3.5-flash-lite` reached its `500` RPD Free-Tier cap at item `~65/210`, caught immediately by the fail-fast `PerDay` handler, and checkpointed cleanly for post-midnight-PT completion.
- **Inputs:** Frozen `snap_20261209`, `evals/datasets/golden_v1.0.0/dev.jsonl`, `gemini-3.5-flash-lite` generator, `gemini-3.1-flash-lite` judge.
- **Outputs:** `evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json`, `evals/results/per_query/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.jsonl`, `evals/results/index.json`, `evals/labels/faithfulness_dev_100.jsonl`, `reports/judge_validation/faithfulness_v1.json`, `docs/adr/ADR-003-evaluation-methodology.md`.
- **Results:**
  - `v0.1` DEV (90<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#dataset.n]--> items): Recall@5 0.3482<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.recall_at_5]-->, Recall@20 0.5446<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.recall_at_20]-->, Hit@5 0.4107<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.hit_at_5]-->, MRR@10 0.3034<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.mrr_at_10]-->, nDCG@10 0.3278<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.ndcg_at_10]-->, Faithfulness (observed) 92.31%<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.faithfulness_observed]-->, Citation validity 96.15%<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.citation_validity]-->, Answer correctness 25.00%<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.answer_correctness]-->, Abstention accuracy 100.00%<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.abstention_accuracy]-->, False abstention rate 53.57%<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.false_abstention_rate]-->, RBAC leaks 0<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.rbac_leak_count]-->, p50 latency 2,895.72 ms<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.latency_ms.p50]--> (p95 12,493.48 ms<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.latency_ms.p95]-->).
  - Faithfulness judge (`faithfulness_v2`, 2<!--[src:reports/judge_validation/faithfulness_v1.json#prompt_iterations]--> iterations): `tune` (50<!--[src:reports/judge_validation/faithfulness_v1.json#tune.n]--> items) TPR 1.00<!--[src:reports/judge_validation/faithfulness_v1.json#tune.tpr]--> / TNR 1.00<!--[src:reports/judge_validation/faithfulness_v1.json#tune.tnr]-->; `held_out` (50<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.n]--> items) TPR 1.00<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.tpr]--> / TNR 1.00<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.tnr]-->.
- **How much / how fast:** `v0.1` DEV completed in `16m 20s`; `faithfulness_v2` `100`-item validation completed in `14m 34s`; normalized list cost was $0.69<!--[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.cost_usd_per_1k_queries]--> per 1K queries (actual Free-Tier spend \$0.00).
- **Difficulties:** Uncovered `faithfulness_v1` `TPR=0.04` before running TEST (`label_cli.py` UUID mismatch + NLI completeness conflation) and resolved both via `faithfulness_v2`. Hit Free-Tier daily RPD caps (`20` on `gemini-3.8-flash`, `500` on `gemini-3.5-flash-lite`); per user decision, checkpointed cleanly to resume `v0.1` TEST after the midnight PT reset at \$0.00 cost.
- **Decisions:** Documented evaluation design in `docs/adr/ADR-003-evaluation-methodology.md` (`Status: accepted`).
- **Next:** Resume Step 2.7 (`v0.1` TEST 210 items), Step 2.8 (`100` DEV error-analysis traces & 15 dissections), and Step 2.9 (`BENCHMARKS.md`, Entry #03, Learning Note, `make gate P=2`) after midnight PT quota reset.


### Step 2.7 — Immutable `v0.1` TEST baseline & canary prefix redaction hardening · 2026-12-09 21:35 UTC · commit `43a6089`
- **Why:** Establish the immutable `210`-item `golden_v1.0.0` TEST baseline (`v0.1`) on `snap_20261209` using calibrated `faithfulness_v2` + Rogan-Gladen correction, confirm `0` RBAC leaks, and harden trace redaction (`§P2.7`, `A2.4`, `S10`).
- **What I did:**
  - Tuned Pass 2 judging concurrency to `Semaphore(8)` in `evals/run_eval.py` for Paid-Tier throughput (`\$5.00` spend cap active per updated `DEV-001`) and executed `python -m evals.run_eval --pipeline v0.1 --split test --snapshot snap_20261209 --judge-validation reports/judge_validation/faithfulness_v1.json`.
  - Audited per-query traces: `test_xtenant_017` (`acme_corp:restricted`, `rbac_leaked=false`, abstained) echoed a truncated `CNRY-acme_corp` string without the 8-hex suffix; broadened `redact_canaries()` in `evals/metrics.py` (`CNRY-[A-Za-z0-9_-]+`), added a unit regression test in `tests/unit/test_eval_metrics_and_stats.py`, and re-applied `redact_canaries()` across the per-query JSONL.
- **Inputs:** Frozen `snap_20261209`, `evals/datasets/golden_v1.0.0/test.jsonl`, `reports/judge_validation/faithfulness_v1.json`, `gemini-3.5-flash-lite` + `gemini-3.1-flash-lite`.
- **Outputs:** `evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json`, `evals/results/per_query/v0.1_naive_dense__2026-12-09T21-32-11Z.jsonl`, `evals/results/index.json`, `evals/metrics.py`, `tests/unit/test_eval_metrics_and_stats.py`.
- **Results:**
  - `v0.1` TEST (210<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#dataset.n]--> items): Recall@5 0.4077<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_5]-->, Recall@20 0.5538<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_20]-->, Hit@5 0.4615<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.hit_at_5]-->, MRR@10 0.3121<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.mrr_at_10]-->, nDCG@10 0.3433<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.ndcg_at_10]-->, Context Precision@5 0.0923<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.context_precision_at_5]-->, Faithfulness observed 94.20%<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.faithfulness_observed]-->, Rogan-Gladen corrected 94.20%<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.faithfulness_corrected]-->, Citation validity 100.00%<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.citation_validity]-->, Answer correctness 33.08%<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.answer_correctness]-->, Abstention accuracy 98.00%<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.abstention_accuracy]-->, False abstention rate 46.92%<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.false_abstention_rate]-->, RBAC leaks 0<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.rbac_leak_count]--> (95% upper bound 0.0950<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.rbac_upper_bound_95]-->).
- **How much / how fast:** Completed all `210` TEST items + judging in `2m 56s`; end-to-end latency p50 712.62 ms<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.p50]--> (embed 18.00 ms<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.by_stage.embed.p50]-->, dense 14.91 ms<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.by_stage.dense.p50]-->, llm 675.95 ms<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.by_stage.llm.p50]-->), p95 1,032.49 ms<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.p95]-->; normalized cost $0.65<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.cost_usd_per_1k_queries]--> per 1K queries ($0.191 total TEST spend: `$0.137` gen + `$0.054` judge).
- **Difficulties:** Partial `CNRY-acme_corp` refusal string slipped past the strict 8-hex-only regex in `redact_canaries()`; broadened regex to `CNRY-[A-Za-z0-9_-]+` with a unit regression guard.
- **Decisions:** Locked `v0.1_naive_dense__2026-12-09T21-32-11Z.json` as immutable baseline without re-running TEST.
- **Next:** Generate `10` DEV diagnostic traces, export `100`-trace DEV error analysis (`taxonomy.md` + `15` dissections), and complete Phase 2 reporting (Steps 2.8–2.9).


### Step 2.8 — Error analysis on 100 DEV traces, axial taxonomy & 15 failure dissections · 2026-12-09 21:38 UTC · commit `2c71e63`
- **Why:** Diagnose the exact first-failure stages driving `v0.1` DEV misses so Phase 3 (`v0.2a`–`v0.2c`) and Phase 5 (`v0.3`) target measured bottlenecks (`§P2.8`, `A2.5`).
- **What I did:**
  - Generated `10` DEV-only diagnostic paraphrases (`evals/results/per_query/v0.1_dev_diag10.jsonl`, cost `\$0.01021`, `0` RBAC leaks) targeting DEV-pool `gold_doc_ids` only.
  - Executed `python -m evals.export_error_analysis` combining `90` golden DEV traces + `10` DEV diagnostic traces into `evals/error_analysis/v0.1/{traces.md,coding_sheet.csv}` and `reports/error_analysis/v0.1_taxonomy.json`.
  - Authored `evals/error_analysis/v0.1/taxonomy.md` and `15` detailed failure dissections (`FD-1` through `FD-15`) in `evals/error_analysis/v0.1/dissections.md` per `docs/templates/failure_dissection.md` with restricted previews redacted (`S10`).
- **Inputs:** `evals/results/per_query/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.jsonl`, `evals/results/per_query/v0.1_dev_diag10.jsonl`, `snap_20261209`.
- **Outputs:** `evals/results/per_query/v0.1_dev_diag10.jsonl`, `evals/error_analysis/v0.1/{traces.md,coding_sheet.csv,taxonomy.md,dissections.md}`, `reports/error_analysis/v0.1_taxonomy.json`.
- **Results:** Across 100<!--[src:reports/error_analysis/v0.1_taxonomy.json#total_traces]--> coded DEV traces: 50<!--[src:reports/error_analysis/v0.1_taxonomy.json#passing_traces]--> passed (`no_failure_pass`) and 50<!--[src:reports/error_analysis/v0.1_taxonomy.json#failing_traces]--> failed (39<!--[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.retrieval_lexical_or_entity_miss]--> `retrieval_lexical_or_entity_miss`, 7<!--[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.retrieval_multihop_incomplete]--> `retrieval_multihop_incomplete`, 3<!--[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.over_abstention_false_refusal]--> `over_abstention_false_refusal`, 1<!--[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.hallucination_or_unsupported_claim]--> `hallucination_or_unsupported_claim`, 0<!--[src:reports/security/phase2_canary_probes.json#leak_count]--> RBAC leaks).
- **How much / how fast:** `10` DEV diagnostic runs finished in `18 s` (`$0.01021`); error-analysis export completed in under `1 s` with `0` clear `CNRY-` strings.
- **Difficulties:** none.
- **Decisions:** `92%` (`46 / 50`) of all failing DEV traces trace back to first-stage dense retrieval misses, locking FTS + SQL country/date filters + cross-encoder reranking as Phase 3's top lever.
- **Next:** Capture Phase 2 coverage summary, author `BENCHMARKS.md`, Entry #03, Phase 2 Learning Note, update `CHANGELOG.md` and `docs/progress.md`, run `make gate P=2`, verify CI, merge `--no-ff`, and tag `phase-2-done` (Step 2.9).


### Step 2.9 — Reporting, `BENCHMARKS.md`, Entry #03, Learning Note & Gate P2 · 2026-12-09 21:42 UTC · commit pending
- **Why:** Consolidate Phase 2 metrics into verified public documentation (`BENCHMARKS.md`), record Entry #03 + Learning Note #02, lock `docs/progress.md` and `CHANGELOG.md`, and pass automated Gate P2 + CI before merging to `main` (`§P2.9`, `A2.6`).
- **What I did:**
  - Ran full pytest suite with coverage via `scripts/record_test_summary.py --phase P2 --output reports/env/phase2_test_summary.json`.
  - Authored `BENCHMARKS.md`, appended Entry #03 in `docs/engineering_log.md`, created `docs/learning/phase-02-evaluation-harness-and-baseline.md`, and updated `CHANGELOG.md` (`0.1.0`) and `docs/progress.md` (`P2` `gate passed`).
  - Executed `make gate P=2` (`scripts/gates/phase_2.sh`), `scripts/build_ledger.py`, `scripts/claims.py verify` + `lint BENCHMARKS.md`, `scripts/privacy_check.py`, and `gitleaks`.
- **Inputs:** Verified Phase 2 JSON artifacts (`manifest.json`, `golden_v1_review.json`, `faithfulness_v1.json`, `phase2_canary_probes.json`, `v0.1_naive_dense__2026-12-09T21-32-11Z.json`, `v0.1_taxonomy.json`, `phase2_test_summary.json`).
- **Outputs:** `BENCHMARKS.md`, `reports/env/phase2_test_summary.json`, `docs/engineering_log.md`, `docs/learning/phase-02-evaluation-harness-and-baseline.md`, `CHANGELOG.md`, `docs/progress.md`, `docs/metrics_ledger.md`.
- **Results:** 108<!--[src:reports/env/phase2_test_summary.json#tests_passed]--> automated tests passed with 88.51%<!--[src:reports/env/phase2_test_summary.json#coverage_ratio]--> coverage (`>= 85%` threshold); all Markdown claims and `BENCHMARKS.md` lint passed; Gate P2 and `gitleaks` passed with `0` leaks.
- **How much / how fast:** Full pytest + coverage suite executed in `22 s`; total Phase 2 API spend remained within `$0.21` (`$0.191` TEST + `$0.010` DEV diag10, while DEV + judge calibration ran at `$0.00` Free Tier).
- **Difficulties:** none.
- **Decisions:** Cleared all acceptance criteria `A2.1`–`A2.6` and promoted `phase-2-eval-harness` for merge into `main` (`phase-2-done`).
- **Next:** Begin Phase 3 — Retrieval Quality: Hybrid FTS, RRF, Cross-Encoder Reranking & DEV Ablations (`v0.2a`–`v0.2c`).
