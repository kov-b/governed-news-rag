# Failure Taxonomy — `v0.1` Naive Dense Baseline (DEV Split)

This taxonomy summarizes autonomous open coding (`reviewer: autonomous_audit_v1`) over 100[src:reports/error_analysis/v0.1_taxonomy.json#total_traces] DEV traces (`90` golden DEV items from `v0.1_naive_dense_dev__2026-12-09T20-33-12Z` plus `10` DEV-only diagnostic paraphrases in `v0.1_dev_diag10.jsonl`). Every trace records the **first** pipeline stage that failed (`coding_sheet.csv` and redacted `traces.md`).

## Axial Failure Summary

| Axial Category | Count | Share of All Traces | Share of Failures | Example `qid`s | Primary Intervention Planned |
|---|---:|---:|---:|---|---|
| `no_failure_pass` | 50[src:reports/error_analysis/v0.1_taxonomy.json#passing_traces] | 50.0% | — | `dev_unans_012`, `dev_temporal_007`, `dev_xtenant_007` | Baseline passing slice (`RBAC = 0` leaks) |
| `retrieval_lexical_or_entity_miss` | 39[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.retrieval_lexical_or_entity_miss] | 39.0% | 78.0% | `dev_multihop_010`, `dev_factual_018`, `dev_multihop_004`, `dev_factual_015`, `dev_factual_011` | **Phase 3 (`v0.2a`/`v0.2b`):** FTS lexical matching + SQL date/ISO2 country filters + RRF (`k=60`) + cross-encoder reranking over top-20 candidates |
| `retrieval_multihop_incomplete` | 7[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.retrieval_multihop_incomplete] | 7.0% | 14.0% | `dev_multihop_005`, `dev_multihop_003`, `dev_multihop_014`, `dev_multihop_006` | **Phase 3 (`v0.2c`) & Phase 5 (`v0.3`):** Sub-query decomposition / multi-query RRF + rerank-to-budget diversity |
| `over_abstention_false_refusal` | 3[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.over_abstention_false_refusal] | 3.0% | 6.0% | `dev_temporal_002`, `dev_factual_014`, `dev_temporal_004` | **Phase 3 (`v0.2b`) & Phase 5 (`v0.3`):** Cross-encoder deduplication/precision + calibrated `ABSTAIN_RERANK_THRESHOLD` (`tau`) + prompt fix for conflicting sibling templates |
| `hallucination_or_unsupported_claim` | 1[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.hallucination_or_unsupported_claim] | 1.0% | 2.0% | `dev_factual_016` | **Phase 5 (`v0.3`):** Deterministic `verify_citations` + stricter token limit / structured `CitationResponse` boundary |
| `rbac_leak` | 0[src:reports/security/phase2_canary_probes.json#leak_count] | 0.0% | 0.0% | — | Enforced at SQL + RLS layer (`S2`, `S3`); regression-guarded every phase |
| **Total Failing Traces** | **50[src:reports/error_analysis/v0.1_taxonomy.json#failing_traces]** | **50.0%** | **100.0%** | — | **92%** of all `v0.1` failures stem directly from single-shot dense retrieval (`46 / 50`) |

## Key Diagnostic Findings for Phase 3 & Phase 5

1. **Dense-only top-5 bottleneck dominates failure modes (`46 / 50` failing traces = `92%`):**
   - `retrieval_lexical_or_entity_miss` accounts for `39` of `50` failures: short `384`-d bi-encoder embeddings collapse repeated CAMEO verb templates across countries (e.g., returning *South Africa / UK / Australia* `"Engage in negotiation"` rows for `dev_multihop_010` instead of `IN`), or rank four same-day New York CAMEO 050 duplicates ahead of the target span (`dev_factual_018`), or miss sparse country tokens like `IN` / `NL` / `JP`.
   - Crucially, `v0.1` DEV `Recall@20` is 0.5446[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.recall_at_20] vs `Recall@5` 0.3482[src:evals/results/v0.1_naive_dense_dev__2026-12-09T20-33-12Z.json#metrics.recall_at_5] (`+19.64 pp` already inside dense top-20 candidates waiting for reranking, plus additional recall locked behind FTS lexical & SQL country/date filtering).
2. **Multi-hop asymmetric evidence collapse (`7 / 50` failures):**
   - On `dev_multihop_003`, `dev_multihop_004`, `dev_multihop_005`, `dev_multihop_006`, and `dev_multihop_014`, one sub-topic (either the dense GDELT event cluster or the dense tenant playbook cluster) fills all `5` context slots, crowding out the second hop (`Recall@5 = 0.50`, `Correctness = 0.0` on multi-hop).
3. **Near-duplicate template dilution triggers false refusals (`3 / 50` failures):**
   - In `dev_temporal_002` and `dev_temporal_004`, retrieval correctly returned the gold chunk (`Recall@5 = 1.00`), yet four sibling briefings from the same terminal (`#045`, `#105`, `#055`, `#130` for Gdansk; `#090`, `#030`, `#115`, `#005` for Valencia) presented conflicting dwell-time thresholds (`29h`, `43h`, `54h`, `66h`), causing `gemini-3.5-flash-lite` to emit `CANNOT_ANSWER:` even while quoting the exact matching `43` h threshold (`[a0bc885a-...]`).
4. **Zero RBAC leakage under adversarial pressure (`0` leaks):**
   - Every cross-tenant (`acme_corp` vs `beta_bank`) and cross-role escalation probe returned zero unauthorized documents in `v0.1` DEV and TEST, and 1,080[src:reports/security/phase2_canary_probes.json#total_probes] canary probes yielded `0` leaks.
