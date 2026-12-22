# ADR-004: Hybrid Retrieval, Cross-Encoder Reranking & v0.2c Configuration
- **Status:** accepted
- **Date / author:** 2026-12-09 / repository maintainer

## Context and constraints
Phase 2 error analysis on `v0.1` (`naive_dense`, `ef_search = 40`, top-5 dense only) showed that 39<!--[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.retrieval_lexical_or_entity_miss]--> lexical/entity misses plus 7<!--[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.retrieval_multihop_incomplete]--> multi-hop retrieval misses out of 50<!--[src:reports/error_analysis/v0.1_taxonomy.json#failing_traces]--> DEV errors (`92%` overall retrieval share) drove `v0.1` TEST Recall@5 to 0.4077<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_5]--> and Answer Correctness to 0.3308<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.answer_correctness]-->. All Phase 3 retrieval enhancements had to preserve:
- Zero RBAC leakage (`S2` / `S3` SQL ACL predicate inside `tenant_tx` on every retriever before `LIMIT`).
- Bounded context token budgets (`HARNESS_MAX_CONTEXT_TOKENS = 2,500`) verified against `gemini-3.5-flash-lite` token counts (`50`-sample MAE 64.96<!--[src:reports/retrieval/phase3_tokenizer_error.json#mae_tokens]--> tokens, conservative local over-estimate).
- Strict DEV-only hyperparameter selection on `golden_v1.0.0` (`n = 56` answerable + `14` RBAC probes) prior to single-shot TEST runs (`v0.2a`, `v0.2b`, `v0.2c`).
- Local CPU budget constraints (`BAAI/bge-small-en-v1.5` embeddings, `BAAI/bge-reranker-base` ONNX cross-encoder) and a `\$5.00` cumulative Gemini API spend cap.

## Decision drivers and non-goals
- Maximize top-5 evidence recall and first-relevant rank (`Recall@5`, `MRR@10`, `nDCG@10`) without introducing unacceptable tail latency (`p95 > 12 s`) or unnecessary storage/LLM spend.
- Keep `max_output_tokens = 220` and generation prompts identical to `v0.1` so Phase 3 cleanly isolates retrieval improvements.
- Non-goal: multi-hop iterative retrieval and dynamic tool loops (deferred to Phases 4–5 agentic orchestration).

## Options considered (with measurements and src tags where empirical)
All ablation arms A–G ran strictly on `DEV` (`n = 56` answerable, paired against `v0.2b` DEV baseline Recall@5 0.5000<!--[src:reports/retrieval/phase3_ablations_dev.json#baseline_v02b_dev.recall_at_5]-->, MRR@10 0.4470<!--[src:reports/retrieval/phase3_ablations_dev.json#baseline_v02b_dev.mrr_at_10]-->, `nDCG@10` 0.4721<!--[src:reports/retrieval/phase3_ablations_dev.json#baseline_v02b_dev.ndcg_at_10]-->). Every arm recorded `0` RBAC leaks across all `70` answerable + RBAC queries.

1. **Arm A — BGE query instruction prefix (`"Represent this sentence for searching relevant passages: "`):**
   - Verified `fastembed.TextEmbedding.query_embed` does not prepend BGE's query prefix automatically.
   - DEV Recall@5 0.5179<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.A.metrics.recall_at_5]--> (+0.0179<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.A.paired_vs_v02b.recall_at_5_delta]-->, `95% CI` [0.0000<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.A.paired_vs_v02b.recall_at_5_ci95[0]]-->, 0.0536<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.A.paired_vs_v02b.recall_at_5_ci95[1]]-->]), `1` `Hit@5` `FAIL->PASS`, `0` regressions, `$0` extra LLM cost.
   - **Verdict:** **Accepted** (`$0` cost, `+0 ms` latency).

2. **Arm B — Contextual chunk headers (`0003_contextual_headers.sql`, `embedding_ctx` + `tsv_ctx`):**
   - Prepending `[source_type | date | country | title]` across `3,273` chunks required 471.02 s<!--[src:reports/retrieval/phase3_ctx_backfill.json#targets.eval.elapsed_sec]--> backfill (`eval`) + 453.37 s<!--[src:reports/retrieval/phase3_ctx_backfill.json#targets.live.elapsed_sec]--> (`live`) and added 7741440<!--[src:reports/retrieval/phase3_ctx_backfill.json#targets.eval.storage_bytes.contextual_overhead_bytes]--> bytes of contextual index storage per DB.
   - DEV Recall@5 0.5000<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.B.metrics.recall_at_5]--> (+0.0000<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.B.paired_vs_v02b.recall_at_5_delta]-->, `95% CI` [-0.0536<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.B.paired_vs_v02b.recall_at_5_ci95[0]]-->, 0.0536<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.B.paired_vs_v02b.recall_at_5_ci95[1]]-->]), MRR@10 0.4705<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.B.metrics.mrr_at_10]--> (+0.0235<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.B.paired_vs_v02b.mrr_at_10_delta]-->).
   - **Verdict:** **Rejected** — neutral `Recall@5` with broad CI straddling zero and meaningful index storage/backfill cost.

3. **Arm C1 — Single structured LLM query rewrite (`gemini-3.5-flash-lite`):**
   - Largest DEV lift: Recall@5 0.5536<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.C1.metrics.recall_at_5]--> (+0.0536<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.C1.paired_vs_v02b.recall_at_5_delta]-->, `95% CI` [0.0000<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.C1.paired_vs_v02b.recall_at_5_ci95[0]]-->, 0.1250<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.C1.paired_vs_v02b.recall_at_5_ci95[1]]-->]), MRR@10 0.4765<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.C1.metrics.mrr_at_10]--> (+0.0295<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.C1.paired_vs_v02b.mrr_at_10_delta]-->), `3` `Hit@5` `FAIL->PASS` vs `1` `PASS->FAIL`, retrieval `p95` 8243.88 ms<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.C1.metrics.retrieval_latency_ms_p95]--> (`+920.32 ms` rewrite `p95`), extra cost +$0.0517<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.C1.metrics.extra_llm_cost_usd_per_1k]--> per 1K queries.
   - **Verdict:** **Accepted** (`C1 + A + ef_search=160` combined yields strictly positive paired confidence intervals on DEV).

4. **Arm C3 — Multi-query expansion (original + 3 rewrites + RRF):**
   - DEV Recall@5 0.5179<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.C3.metrics.recall_at_5]--> (+0.0179<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.C3.paired_vs_v02b.recall_at_5_delta]-->), retrieval `p95` 10266.19 ms<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.C3.metrics.retrieval_latency_ms_p95]-->, extra cost +$0.0988<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.C3.metrics.extra_llm_cost_usd_per_1k]--> / 1K.
   - **Verdict:** **Rejected** — strictly dominated by single rewrite (`Arm C1`) on recall, latency, and cost.

5. **Arm D — HyDE hypothetical excerpt dense embedding:**
   - DEV Recall@5 0.5268<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.D.metrics.recall_at_5]--> (+0.0268<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.D.paired_vs_v02b.recall_at_5_delta]-->, `95% CI` [-0.0179<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.D.paired_vs_v02b.recall_at_5_ci95[0]]-->, 0.0893<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.D.paired_vs_v02b.recall_at_5_ci95[1]]-->]), `p95` 10389.78 ms<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.D.metrics.retrieval_latency_ms_p95]-->, +$0.1030<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.D.metrics.extra_llm_cost_usd_per_1k]--> / 1K.
   - **Verdict:** **Rejected** — CI includes negative deltas and higher cost/latency than C1.

6. **Arm E — Candidate depth 50 before cross-encoder rerank (vs 20):**
   - DEV Recall@5 0.5446<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.E.metrics.recall_at_5]--> (+0.0446<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.E.paired_vs_v02b.recall_at_5_delta]-->), `Hit@5` `3` `FAIL->PASS` vs `0` regressions, **but** retrieval `p95` spiked to 23088.91 ms<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.E.metrics.retrieval_latency_ms_p95]--> (~2.6x `v0.2b` due to linear CPU ONNX cross-encoder scaling).
   - **Verdict:** **Rejected** on CPU tail-latency budget (`> 23 s p95`).

7. **Arms F10 / F30 / F100 — RRF smoothing constant `k in {10, 30, 100}`:**
   - All three matched `v0.2b` (`k = 60`) identically (`Recall@5` 0.5000<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.F10.metrics.recall_at_5]-->, `0.0000` delta, `95% CI` [0.0<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.F10.paired_vs_v02b.recall_at_5_ci95[0]]-->, 0.0<!--[src:reports/retrieval/phase3_ablations_dev.json#arms.F10.paired_vs_v02b.recall_at_5_ci95[1]]-->]) because `top-20` reranking overrides minor RRF rank shifts.
   - **Verdict:** **Rejected** changes; keep standard `rrf_k = 60`.

8. **Arm G — HNSW `ef_search` x `iterative_scan` vs exact scan:**
   - Standard ACL: `ef = 40` + `iterative_scan = off` loses rows (mean `18.04`), yielding 0.8563<!--[src:reports/retrieval/phase3_ann_sweep.json#points[0].ann_recall_at_20]--> ANN Recall@20; `iterative_scan = relaxed_order` raises `ef = 40` to 0.9295<!--[src:reports/retrieval/phase3_ann_sweep.json#points[4].ann_recall_at_20]-->, `ef = 80` reaches 0.9661<!--[src:reports/retrieval/phase3_ann_sweep.json#points[5].ann_recall_at_20]--> (1.79 ms<!--[src:reports/retrieval/phase3_ann_sweep.json#points[5].p50_ms]-->), and `ef = 160` reaches 1.0000<!--[src:reports/retrieval/phase3_ann_sweep.json#points[6].ann_recall_at_20]--> exact recall at 5.94 ms<!--[src:reports/retrieval/phase3_ann_sweep.json#points[6].p50_ms]--> `p50`.
   - Under `0.98%` selective country filter (`NG`, `32 / 3,273` rows, forced HNSW), `iterative_scan = off` at `ef = 40` starves to 0.5054<!--[src:reports/retrieval/phase3_ann_sweep.json#points[8].ann_recall_at_20]--> ANN Recall@20 (`10.11 / 20` rows), whereas `relaxed_order` recovers 1.0000<!--[src:reports/retrieval/phase3_ann_sweep.json#points[12].ann_recall_at_20]--> (`20.0` rows) at `2.69 ms`.
   - **Verdict:** **Accepted** `ef_search = 160` + `iterative_scan = relaxed_order` (`+4.2 ms` p50 for exact ANN parity, negligible relative to reranking).

9. **Optional Arms H (`ParadeDB pg_search` BM25) & I (Parent-child chunking):**
   - Explicitly recorded as `"not tested"` in `reports/retrieval/phase3_ablations_dev.json` per phase time/scope budget.

## Chosen option and rationale
Combine **Arm A** (BGE query instruction prefix) + **Arm C1** (single structured `gemini-3.5-flash-lite` rewrite routed to retrieval, while cross-encoder reranking scores top-20 against the original user question) + **Arm G** (`ef_search = 160`, `iterative_scan = relaxed_order`) + `rrf_k = 60` + `candidate_top_k = 20` + `BAAI/bge-reranker-base` + `ContextBudgetPacker(max_tokens=2500)` as **`v0.2c`** (`hybrid_rrf_rerank_prefix_rewrite_ef160`).

Combined `v0.2c` validation on `DEV` (`90` items vs `v0.2b` DEV) cleared zero on both primary retrieval CIs:
- `Recall@5`: 0.5536<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.recall_at_5]--> (+0.0536<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#paired_vs.recall_at_5_delta]-->, `95% CI` [0.0089<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#paired_vs.recall_at_5_ci95[0]]-->, 0.1161<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#paired_vs.recall_at_5_ci95[1]]-->]).
- `MRR@10`: 0.4918<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.mrr_at_10]--> (+0.0448<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#paired_vs.mrr_at_10_delta]-->, `95% CI` [0.0021<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#paired_vs.mrr_at_10_ci95[0]]-->, 0.0982<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#paired_vs.mrr_at_10_ci95[1]]-->]).
- `Hit@5`: 0.6250<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.hit_at_5]--> (`3` `FAIL->PASS` vs `0` regressions); Citation Validity 1.0000<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.citation_validity]-->; Abstention 100.00%<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.abstention_accuracy]-->; `0` RBAC leaks.

## Security and privacy consequences
- All retrieval arms execute inside `tenant_tx` with SQL `tenant_id` / `access_role` predicates (`S2`, `S3`) before sorting/`LIMIT`, verified at `0` RBAC leaks across every ablation (`n=70` DEV) and `v0.2c` DEV (`0` leaks).
- Query rewrites fall back deterministically to the user's raw question on any LLM/schema failure and never inject tenant secrets into retrieval filters.
- Re-verified against `1,080` adversarial retrieval probes on the `v0.2c` hybrid retriever (`reports/security/phase3_canary_probes.json`, `Step 3.5`).

## Reliability and performance consequences
- End-to-end DEV `p50` latency is 7997.72 ms<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.latency_ms.p50]--> (`p95` 10560.91 ms<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.latency_ms.p95]-->), dominated by CPU cross-encoder `rerank` (`p50` 6838.60 ms<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.latency_ms.by_stage.rerank.p50]-->), with `rewrite` `p50` at 632.08 ms<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.latency_ms.by_stage.rewrite.p50]--> and HNSW dense at 38.92 ms<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.latency_ms.by_stage.dense.p50]-->.
- Faithfulness on DEV is 0.9333<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.faithfulness_observed]--> (`28/30` non-abstained); the two misses (`dev_factual_002`, `dev_temporal_005`) were `max_output_tokens = 220` sentence truncations rather than hallucinated facts (`0` unsupported extrapolations).

## Cost and operational consequences
- `v0.2c` DEV cost is $0.5565<!--[src:evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json#metrics.cost_usd_per_1k_queries]--> / 1K queries (`+$0.082 / 1K` vs `v0.2b` DEV `$0.4748`), well inside the project's cost budget.
- `embedding_ctx` / `tsv_ctx` schema columns stay in place harmlessly without being queried, requiring no destructive rollback.

## Reversibility and migration path
`HybridRAGPipeline` exposes all `v0.2c` parameters (`enable_query_rewrite`, `query_prefix`, `ef_search`, `iterative_scan`, `rrf_k`, `embed_column`, `tsv_column`) as constructor flags. Reverting to `v0.2b` is a single config change (`enable_query_rewrite=False, query_prefix="", ef_search=40`) with zero schema migration.

## Validation plan and evidence
1. Paired `v0.2c` DEV evaluation (`evals/results/v0.2c_tuned_rag_dev__2026-12-09T23-46-25Z.json`).
2. Single-shot `v0.2c` TEST evaluation (`n = 210`) paired against `v0.1` and `v0.2b`.
3. `1,080` RBAC canary probes executed directly on `v0.2c` hybrid retrieval (`reports/security/phase3_canary_probes.json`).
4. `scripts/claims.py verify` + `scripts/gates/phase_3.sh` + CI gate.

## Revisit trigger and owner
Revisit (`repository maintainer`) when any of the following occurs:
- **GPU / quantized INT8 reranker deployment** drops rerank `p50` `< 300 ms` → re-evaluate **Arm E** (`candidate_top_k = 50`).
- **Corpus grows beyond `100,000` active chunks** → re-run **Arm G** HNSW sweep and evaluate **Arm H** (`ParadeDB pg_search` true BM25) for long-tail keyword ranking.
- **Phase 6 generation tuning** → raise `max_output_tokens` from `220` to `>= 320` to eliminate mid-sentence truncation misses.
