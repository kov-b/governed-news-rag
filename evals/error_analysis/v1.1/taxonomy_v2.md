# Failure Taxonomy v2 — Round-2 Real-Use Error Analysis (`v1.1`, 105 L3 Traces)

- **Corpus & Runtime:** `gdelt_rag_live` (`2,958` GDELT events across `288` 15-minute slots + tenant policies), `gemini-3.5-flash-lite` (`temperature=0.0`)
- **Coder Provenance:** `autonomous_audit_v2` (see `DEV-002` / `DEV-005` in `docs/deviations.md`)
- **Dataset:** `105` L3 multi-session queries across 7 session tags (`daily-timeline`: 25, `daily-lookup`: 25, `daily-compare`: 15, `daily-metrics`: 15, `daily-multiturn`: 10, `daily-abstain`: 10, `daily-security`: 5)

---

## 1. Round-2 Error Distribution (`N = 105` Traces)

| Failure Category | Severity | Count | Share (%) | Primary Affected Sessions | Root Cause Summary |
|---|---|---:|---:|---|---|
| `unexpected_timeline_mode_on_lookup` | warn | 30 | 28.6 | `daily-lookup`, `daily-compare`, `daily-multiturn`, `daily-abstain`, `daily-security` | Adding `timeline_entries` to shared `CitationResponse` without mutually exclusive task prompting caused Gemini to populate **both** `sentences` and `timeline_entries` on non-timeline runs; `verify_citations` previously routed any non-empty `timeline_entries` into timeline formatting. |
| `llm_json_truncation` | fail | 23 | 21.9 | `daily-timeline` (11), `daily-lookup` (4), `daily-compare` (4), `daily-multiturn` (3), `daily-security` (1) | Duplicated `sentences` + `timeline_entries` payload overflowed `max_output_tokens` (`600` standard / `900` timeline), producing `Invalid JSON: EOF while parsing` and forcing safe fail-closed `provider_unavailable` abstentions. |
| `corpus_gap_abstention` | warn | 17 | 16.2 | `daily-lookup` (10), `daily-compare` (6), `daily-timeline` (1) | Top-k snippets retrieved for country/window did not explicitly support the asked sub-predicate in the 72-hour backfill corpus, so grounded generation appropriately abstained. |
| `multiturn_metrics_intent_miss` | fail | 1 | 1.0 | `daily-multiturn` (`mt_fr_t2`) | Phrasing *"And how many total events were recorded..."* did not match exact substring `"how many events"` in `_METRICS_KEYWORDS`, counting top-5 retrieved chunks instead of executing `query_event_metrics`. |
| `pass` (`none`) | pass | 34 | 32.4 | All 7 session tags | Complete verified answers or crisp expected abstentions/RBAC blocks without side effects. |

---

## 2. Comparison: Round-1 (`v0.1` Golden Set) vs Round-2 (`v1.1` L3 Multi-Task Traces)

| Dimension | Round-1 (`v0.1`, P2) | Round-2 (`v1.1`, P9) |
|---|---|---|
| Primary Failure Mode | Weak retrieval / missing query-time date+country filters (`25/100`) | Schema/token budget coupling between `sentences` and `timeline_entries` (`53/105` combined `warn`+`fail`) |
| Citation & Security Safety | `3` cross-role / prompt issues caught pre-guardrail | `0` RBAC leaks across `5` `daily-security` probes; fail-closed abstention blocked every truncated JSON payload safely |
| Multi-Task Drift Revealed | N/A (`v0.1` tested single-turn lookup QA only) | Non-timeline `lookup` / `compare` outputs silently flipped to timeline rendering (`30` traces) and `timeline` runs hit `44%` (`11/25`) JSON truncation |
| Multi-Turn Edge Cases | Not present in `golden_v1.0.0` | Natural follow-ups (*"how many total events"*) bypassed strict keyword routing; Turn-2 abstention memory stayed isolated |

---

## 3. What Real-Use Multi-Task Traces Revealed That `golden_v1.0.0` Missed

1. **Shared Pydantic Output Schema Coupling:** Unit tests and `golden_v1.0.0` tested factual QA and abstention on mocked or single-mode prompts, completely missing that exposing both `sentences` and `timeline_entries` in the same Gemini structured-output schema causes real LLMs to double-emit both fields and hit output token limits at scale (`23/105` hard truncations, including `11/25` timelines and `2/8` timeline DEV items).
2. **Permissive Verifier Routing (`guardrails.py`):** Routing `if task == "timeline" or bool(response.timeline_entries)` allowed Gemini to accidentally flip `lookup`, `compare`, and `security` responses into `- YYYY-MM-DD:` timeline bullet format whenever `timeline_entries` was non-empty alongside `sentences`.
3. **Follow-Up Phrasing Sensitivity:** Real multi-turn phrasing (*"how many total events"*) varies subtly from canonical keywords (*"how many events"*).

---

## 4. Selected Top Fix (`#1`: Mutual Exclusion + Guardrail Scope + Token Headroom)

1. **`src/gdelt_intel/agent/nodes.py`**: Instruct `_SYSTEM_CITED_ANSWER` to emit `timeline_entries=[]` exclusively (`sentences` only), instruct `_SYSTEM_TIMELINE_ANSWER` to emit `sentences=[]` exclusively (`<= 6` concise `timeline_entries` only), and raise `max_output_tokens` to `1000` (standard) / `1600` (`timeline`).
2. **`src/gdelt_intel/agent/guardrails.py`**: Change timeline verifier activation to `if task == "timeline" or (not response.sentences and bool(response.timeline_entries))` so populated `sentences` on non-timeline runs are never overridden.
3. **Locked Test:** `tests/unit/test_timeline_and_freshness.py::test_lookup_task_ignores_stray_timeline_entries_when_sentences_present`.
