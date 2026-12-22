# v0.2c DEV Error Taxonomy & Delta vs v0.1

Compared `v0.1` (`n=100`) vs `v0.2c` (`n=90`, full DEV split).

| Axial category | v0.1 DEV (`n=100`) | v0.2c DEV (`n=90`) | Observation |
|---|---:|---:|---|
| `no_failure_pass` | 50[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.no_failure_pass] | 56[src:reports/error_analysis/v0.2c_taxonomy.json#taxonomy_counts.no_failure_pass] | Clean passes including RBAC & unanswerable abstentions |
| `retrieval_lexical_or_entity_miss` | 39[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.retrieval_lexical_or_entity_miss] | 19[src:reports/error_analysis/v0.2c_taxonomy.json#taxonomy_counts.retrieval_lexical_or_entity_miss] | Lexical FTS + rewrite + cross-encoder shrank entity misses substantially |
| `retrieval_multihop_incomplete` | 7[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.retrieval_multihop_incomplete] | 8[src:reports/error_analysis/v0.2c_taxonomy.json#taxonomy_counts.retrieval_multihop_incomplete] | Single-shot top-5 covers one hop; full multi-hop belongs to Phases 4-5 |
| `over_abstention_false_refusal` | 3[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.over_abstention_false_refusal] | 5[src:reports/error_analysis/v0.2c_taxonomy.json#taxonomy_counts.over_abstention_false_refusal] | Gold chunk present yet generator abstained on competing sibling docs |
| `generation_truncation_or_faithfulness` | 1[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.hallucination_or_unsupported_claim] | 2[src:reports/error_analysis/v0.2c_taxonomy.json#taxonomy_counts.generation_truncation_or_faithfulness] | `max_output_tokens=220` sentence cutoffs, zero fabricated facts |
| `generation_incorrect_answer` | 0 | 0[src:reports/error_analysis/v0.2c_taxonomy.json#taxonomy_counts.generation_incorrect_answer] | Reasoning mismatch despite retrieved gold chunk |
