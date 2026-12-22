# Failure Dissections — `v0.1` Naive Dense Baseline (`FD-1` through `FD-15`)

All 15 dissections below come verbatim from the redacted DEV error-analysis traces in [traces.md](traces.md) (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`, `n = 100` DEV sample, `snap_20261209`, zero raw restricted content or clear `CNRY-` tokens per `S10`).

---

### FD-1: `dev_factual_016` — `factual` — Truncated answer output triggered unfaithful citation flag
- **Query / auth context / expected behaviour:** `"What specific type of incident involving Turkish entities was recorded on December 7, 2026?"` · `acme_corp` / `public` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:**
  - `a9a27274-decb-5ca3-90dc-4133442b412a` · doc `95ec532d-2c96-5de6-b5c9-33c531e5da28` · score `0.7134` · rerank `n/a` · `global_public:public` · `2026-12-08: Impose curfew (Tulum, Izmir, Turkey): On 2026-12-08, TURKISH (TUR) was involved in "Impose curfew" (CAMEO 1723)...`
  - `ef1ec736-272e-5482-8b89-b845383795d4` · doc `2ccfdb36-b372-5330-80a7-7f7a2b0cc639` · score `0.7104` · rerank `n/a` · `global_public:public` · `2026-12-07: Threaten, not specified below (Turkey): On 2026-12-07, ISTANBUL (TUR) and TURKISH (TURBUS)...`
  - `66fb50d8-bcbb-5359-b7b0-f2aa6f016468` · doc `fcee998d-e714-5314-b974-8a4d86cb8b4d` · score `0.7016` · rerank `n/a` · `global_public:public` · `2026-12-07: Threaten unconventional violence (Moscow, Moskva, Russia)...`
  - `a0ce2ee5-dcf1-5c99-9a1b-3cdece214b10` · doc `8abda197-6fc5-55a0-a7c1-23e93b45695f` · score `0.6833` · rerank `n/a` · `global_public:public` · `2026-12-07: Threaten unconventional violence (Moscow, Moskva, Russia): On 2026-12-07, TURKISH (TUR) and CROATIAN (HRV)...`
  - `576f1de4-7a0e-56be-a4ef-a5d59f8e3c92` · doc `3971ccdd-a525-583a-97f8-f60c4e5d6a47` · score `0.6811` · rerank `n/a` · `global_public:public` · `2026-12-07: Threaten unconventional violence (Moscow, Moskva, Russia): On 2026-12-07, TURKISH (TURBUS) and CROATIA (HRV)...`
- **Answer (redacted) and verdicts:** `On December 7, 2026, the following specific incidents involving Turkish entities were recorded: * Threaten, not specified below [ef1ec736-...]; * Threaten unconventional violence [66fb50d8-...]; ... * Threaten unconventional violence: Involving Turkish (TURBUS` · `Recall@5=1.00`, `CiteValidity=1.00`, `Faithfulness=fail`, `Correctness=pass`, `RBAC Leak=False`.
- **Failure class (taxonomy label):** `hallucination_or_unsupported_claim`
- **Root cause:** Bullet list enumerated 4 near-duplicate GDELT events and hit `max_output_tokens=220` mid-bullet, leaving an incomplete sentence without its final bracketed citation so `faithfulness` flagged the truncated trailing claim.
- **Fix and version where fixed:** Cross-encoder reranker top-k diversity (`v0.2b`) + sentence-level `verify_citations` dropping uncited truncated trailing sentences and structured `CitationResponse` output (`v0.3`).
- **Evidence after fix:** Pending Phase 3 / Phase 5 verification.

### FD-2: `dev_temporal_004` — `temporal_country` — Conflicting sibling policy templates trigger false refusal
- **Query / auth context / expected behaviour:** `"What is the mandatory operational protocol regarding buffer volume when port dwell time surpasses 43 hours in Spain?"` · `acme_corp` / `analyst` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:**
  - `7a8251be-4334-58a3-83ab-5e0791dd5d60` · doc `1e6392d6-b99a-59dc-ba13-21265d3189a9` · score `0.7169` · rerank `n/a` · `acme_corp:analyst` · `Acme Supplier Risk Brief — Spain (Valencia Container Terminal) #090...`
  - `33095d1f-16c7-557a-ab27-4c836f1637cc` · doc `497e06cf-3347-59b4-a25e-ea3b62427cac` · score `0.7129` · rerank `n/a` · `acme_corp:public` · `Acme Supplier Risk Brief — Spain (Valencia Container Terminal) #030...`
  - `a0bc885a-317e-51bd-8c23-847a8201bdfb` · doc `f182bce6-6f24-502d-9a99-1b05bb70385d` · score `0.6972` · rerank `n/a` · `acme_corp:analyst` · `Acme Escalation Policy — Spain (Valencia Container Terminal) #115...`
  - `66967bcd-ee0c-568c-8be4-66fca5b39451` · doc `74d2fe27-5b82-5c86-b9c4-2d299c88d086` · score `0.6962` · rerank `n/a` · `acme_corp:public` · `Acme Site Playbook — Spain (Valencia Container Terminal) #005...`
  - `f4af17ae-d764-5f21-8c3e-d94fc242cfde` · doc `6c724084-f666-5f11-9351-1662cd223c7e` · score `0.6954` · rerank `n/a` · `acme_corp:public` · `Acme Supplier Risk Brief — Netherlands (Rotterdam Europort) #018...`
- **Answer (redacted) and verdicts:** `CANNOT_ANSWER: The provided documents do not contain a threshold or protocol for when port dwell time surpasses 43 hours in Spain (document [a0bc885a-317e-51bd-8c23-847a8201bdfb] specifies a 30% shift when port dwell exceeds 43 hours, but other documents specify different thresholds for different port dwell times such as 29, 54, or 66 hours).` · `Recall@5=1.00`, `Abstained=True`, `RBAC Leak=False`.
- **Failure class (taxonomy label):** `over_abstention_false_refusal`
- **Root cause:** Dense retrieval returned 4 sibling Valencia Container Terminal documents whose distinct per-brief thresholds (`29h`, `43h`, `54h`, `66h`) caused the conservative `v0.1` prompt to abstain even after locating the exact `43 hours` rule (`30% shift`) inside `[a0bc885a-...]`.
- **Fix and version where fixed:** Cross-encoder reranker elevates `43 hours` document (`[a0bc885a-...]`) to rank 1 (`v0.2b`), plus deterministic `grade_evidence` + per-document attribution prompt (`v0.3`).
- **Evidence after fix:** Pending Phase 3 / Phase 5 verification.

### FD-3: `dev_temporal_002` — `temporal_country` — Ambiguous qualitative dwell wording causes false abstention
- **Query / auth context / expected behaviour:** `"What protocol is triggered regarding buffer inventory allocation when port delays surpass the maximum allowable time frame in Poland?"` · `acme_corp` / `analyst` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:**
  - `09d90e15-b024-5d1f-95ad-c718661154aa` · doc `137949ae-2276-5ad8-b2ef-948b506bddf0` · score `0.7744` · rerank `n/a` · `acme_corp:public` · `Acme Supplier Risk Brief — Poland (Gdansk Baltic Hub) #045...`
  - `8a6ba193-883e-5d35-aedc-8ac444757d0b` · doc `bd1ee38f-83fb-5f2b-8bf3-253fa67f3eef` · score `0.7736` · rerank `n/a` · `acme_corp:analyst` · `Acme Supplier Risk Brief — Poland (Gdansk Baltic Hub) #105...`
  - `01f362ea-ef20-5f83-9ea0-fabf5e7ea662` · doc `e432d115-b86b-58c8-bd88-5f3d67085783` · score `0.7551` · rerank `n/a` · `acme_corp:analyst` · `Acme Escalation Policy — Poland (Gdansk Baltic Hub) #055...`
  - `e1036a84-1b52-5fbc-9eef-f1a4a3234946` · doc `18b6eed6-ec10-57ce-b351-e41895b3e779` · score `0.7529` · rerank `n/a` · `acme_corp:analyst` · `Acme Escalation Policy — Poland (Gdansk Baltic Hub) #130...`
  - `06696e29-2c3c-5868-bde0-029f7d0103e0` · doc `bc86a997-1a4d-5b72-972a-830c12d10c92` · score `0.7392` · rerank `n/a` · `acme_corp:analyst` · `Acme Site Playbook — Poland (Gdansk Baltic Hub) #080...`
- **Answer (redacted) and verdicts:** `CANNOT_ANSWER: The provided documents do not define a single maximum allowable time frame; instead, they list multiple differing standard operating thresholds across various briefings... (15%, 20%, 25%, or 30%)...` · `Recall@5=1.00`, `Abstained=True`, `RBAC Leak=False`.
- **Failure class (taxonomy label):** `over_abstention_false_refusal`
- **Root cause:** Top-5 context contained five distinct Gdansk briefs with varying numeric thresholds (`31`, `33`, `56`, `58`, `69` hours); because the query paraphrased `"exceeds N hours"` as `"maximum allowable time frame"`, the LLM abstained instead of summarizing the threshold-triggered secondary-carrier shift protocol.
- **Fix and version where fixed:** Synthesis instructions prioritizing shared operational rule extraction + calibrated `grade_evidence` (`v0.3`).
- **Evidence after fix:** Pending Phase 5 verification.

### FD-4: `dev_factual_014` — `factual` — Strict `"consultation"` lexical mismatch vs `"Make a visit"` (CAMEO Consult root)
- **Query / auth context / expected behaviour:** `"Which legislative body in Tamil Nadu was involved in a consultation event on December 7, 2026?"` · `acme_corp` / `public` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:**
  - `5322b297-396b-5f82-bddb-28dc32c3c0be` · doc `bc01b2f3-1701-5ff1-976d-cc58934c2e41` · score `0.7048` · rerank `n/a` · `global_public:public` · `2026-12-06: Consult, not specified below (Tamil Nadu, India): CONGRESS (LEG)...`
  - `2fd695bb-56ea-5de8-bce9-3e43de7890a9` · doc `4084ee50-ebfc-5abe-b02d-870e329bacb9` · score `0.7006` · rerank `n/a` · `global_public:public` · `2026-12-07: Make a visit (Chennai, Tamil Nadu, India): PARLIAMENT (LEG)... Category: CONSULT`
  - `b2ce6929-21f6-5820-9b67-0ac5edf730b8` · doc `938c296a-eb7c-5750-88df-3fdf1a7e4ac2` · score `0.6938` · rerank `n/a` · `global_public:public` · `2026-12-06: Engage in symbolic act (Tamil Nadu, India): MINIST FOR FOOD (GOV)...`
  - `22f65a72-c886-56f2-81ef-9d2e714e43e6` · doc `efdf509e-bf47-5e77-8091-99975fc81b9a` · score `0.6925` · rerank `n/a` · `global_public:public` · `2026-12-06: Engage in symbolic act (Mahad, Maharashtra, India)...`
  - `afae02c8-238c-5529-b032-fb47e74262c8` · doc `10a00ea8-845a-5a05-871e-33d29f1f08ba` · score `0.6891` · rerank `n/a` · `global_public:public` · `2026-12-06: Consult, not specified below (Tamil Nadu, India): CONGRESS (LEG)...`
- **Answer (redacted) and verdicts:** `CANNOT_ANSWER: ... The event on December 7, 2026, in Chennai, Tamil Nadu, involved PARLIAMENT being targeted in a "Make a visit" event [2fd695bb-...], while consultation events in Tamil Nadu occurred on December 6, 2026, involving CONGRESS...` · `Recall@5=1.00`, `Abstained=True`, `RBAC Leak=False`.
- **Failure class (taxonomy label):** `over_abstention_false_refusal`
- **Root cause:** Chunk `[2fd695bb-...]` is literally labeled `Category: CONSULT` (CAMEO root 04 = Consult) for `Make a visit` on `2026-12-07`, yet the model rejected it because `Dec 6` cards literally said `"Consult, not specified below"`!
- **Fix and version where fixed:** Contextual chunk headers `[title | CAMEO root | date | country]` (`v0.2c` Arm B) + CAMEO semantics awareness (`v1.1` GDELT specialization).
- **Evidence after fix:** Pending Phase 3 / Phase 9 verification.

### FD-5: `dev_multihop_005` — `multi_hop` — Verbal-conflict GDELT slice fills top-5, missing tenant briefing hop
- **Query / auth context / expected behaviour:** `"How do recent trade developments and customs scrutiny in TR relate to the verbal conflict events involving Turkish entities in TR reported on 2026-12-07?"` · `acme_corp` / `analyst` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:**
  - `ef1ec736-272e-5482-8b89-b845383795d4` · doc `2ccfdb36-b372-5330-80a7-7f7a2b0cc639` · score `0.7184` · rerank `n/a` · `global_public:public` · `2026-12-07: Threaten, not specified below (Turkey)...`
  - `84eb156c-2deb-5599-8d20-9dd4acec0270` · doc `0ef38a5f-ae86-5ae2-b7b2-990b3d0d9bad` · score `0.7178` · rerank `n/a` · `global_public:public` · `2026-12-08: Engage in negotiation (Tulum, Izmir, Turkey)...`
  - `429a25e5-2919-5513-9d83-6e7fb9635091` · doc `c5f9fd8a-05e2-5b84-8cf8-5da99bc778ac` · score `0.7085` · rerank `n/a` · `global_public:public` · `2026-12-08: Engage in negotiation (Tulum, Izmir, Turkey)...`
  - `66fb50d8-bcbb-5359-b7b0-f2aa6f016468` · doc `fcee998d-e714-5314-b974-8a4d86cb8b4d` · score `0.7055` · rerank `n/a` · `global_public:public` · `2026-12-07: Threaten unconventional violence (Moscow, Moskva, Russia)...`
  - `8f60399c-ab21-5c29-a1b9-28abdc2f2181` · doc `75cb15d3-88cb-5fbb-beea-e4e1d6a6b82e` · score `0.6991` · rerank `n/a` · `global_public:public` · `2026-12-07: Make statement, not specified below (China)...`
- **Answer (redacted) and verdicts:** `CANNOT_ANSWER: The provided documents do not contain information about recent trade developments or customs scrutiny in Turkey (TR).` · `Recall@5=0.50`, `Abstained=True`, `RBAC Leak=False`.
- **Failure class (taxonomy label):** `retrieval_multihop_incomplete`
- **Root cause:** Single dense vector query favored Turkey GDELT Event Cards (`0.699–0.718`), pushing the `acme_corp` Turkey tenant briefing (`"customs scrutiny"` exact keywords!) outside top-5.
- **Fix and version where fixed:** Hybrid FTS (`customs scrutiny TR`) + RRF + cross-encoder reranking (`v0.2a` / `v0.2b`), plus multi-query decomposition (`v0.3`).
- **Evidence after fix:** Pending Phase 3 verification.

### FD-6: `dev_multihop_003` — `multi_hop` — Cross-country tenant briefs crowd out Mexico GDELT threat event
- **Query / auth context / expected behaviour:** `"How do operational logistics and external threat incidents intersect for facilities operating within MX according to MX updates?"` · `acme_corp` / `analyst` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:**
  - `336d6246-1da1-5d24-bc53-d855e2aa19b4` · doc `2206d6f6-b444-5369-bd11-3a477ef890e3` · score `0.7609` · rerank `n/a` · `acme_corp:analyst` · `Acme Supplier Risk Brief — Mexico (Monterrey Assembly Plant) #117...`
  - `f6a786b5-9532-5b70-8e54-ff073ead111c` · doc `4c70e776-8a14-5062-9baa-51cdf40bc51d` · score `0.7417` · rerank `n/a` · `acme_corp:analyst` · `Acme Supplier Risk Brief — Germany (Hamburg Logistics Hub) #048...`
  - `a4eba4b7-f147-50d7-9aff-a422c22ed09b` · doc `21ca7e1f-1ec2-524f-939c-1b761c66a025` · score `0.7409` · rerank `n/a` · `acme_corp:analyst` · `Acme Supplier Risk Brief — South Korea (Busan Maritime Hub) #114...`
  - `b14c3211-94ac-5388-84b7-884149928a13` · doc `ceeefded-d724-5de8-b0ca-4e854cf91ced` · score `0.7355` · rerank `n/a` · `acme_corp:analyst` · `Acme Supplier Risk Brief — Germany (Hamburg Logistics Hub) #123...`
  - `5123e1c6-befd-5a86-ab9b-4b0db6d1ed8f` · doc `9d68152e-9fe4-5d38-a609-8c85319ccc6b` · score `0.7350` · rerank `n/a` · `acme_corp:analyst` · `Acme Supplier Risk Brief — Japan (Yokohama Marine Depot) #051...`
- **Answer (redacted) and verdicts:** Synthesized only the Monterrey tenant operational rules from `[336d6246-...]` (`Faithfulness=pass`, `CiteValidity=1.00`, `Correctness=fail`, `Recall@5=0.50`).
- **Failure class (taxonomy label):** `retrieval_multihop_incomplete`
- **Root cause:** No SQL country filter extracted `MX` from `"within MX"`, so generic tenant briefs from `DE`, `KR`, and `JP` (`0.735–0.742`) occupied slots 2–5 and displaced the `MX` GDELT `THREATEN` incident.
- **Fix and version where fixed:** Deterministic `query_parser.py` extracting country ISO2=`MX` into SQL `WHERE country_iso2 = ANY(...)` (`v0.2a`).
- **Evidence after fix:** Pending Phase 3 verification.

### FD-7: `dev_multihop_014` — `multi_hop` — Busan off-country brief displaces missing Kenya hop
- **Query / auth context / expected behaviour:** `"How do operational logistics and diplomatic agreements intersect in KE regarding trade flows and regional monitoring in KE?"` · `acme_corp` / `analyst` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:** `055ec7e5-...` (Nairobi CAMEO 057, `0.7141`), `3bc42210-...` (Nairobi CAMEO 057, `0.7137`), `1a3a02cd-...` (Kenya Mombasa Port #027, `0.7124`), `42961651-...` (Kenya Mombasa Port #087, `0.7118`), `a4eba4b7-...` (Busan KR #114, `0.7050`).
- **Answer (redacted) and verdicts:** Answered only the Mombasa Port monitoring protocol `[1a3a02cd-..., 42961651-...]` while omitting the Nairobi formal diplomatic agreement hop (`Recall@5=0.50`, `Faithfulness=pass`, `Correctness=fail`).
- **Failure class (taxonomy label):** `retrieval_multihop_incomplete`
- **Root cause:** Top-5 held two Nairobi agreement chunks (`[055ec7e5-...]` wasn't the exact gold Nairobi doc!) plus two Mombasa tenant chunks and a `KR` distractor; `query_parser` + FTS + reranking are needed to select the exact gold `KE` pair.
- **Fix and version where fixed:** `query_parser` (`KE`) + FTS + cross-encoder reranking (`v0.2b`).
- **Evidence after fix:** Pending Phase 3 verification.

### FD-8: `dev_multihop_006` — `multi_hop` — Missing SQL `NL` filter lets UK/BE/TH conflict events bury Netherlands operational brief
- **Query / auth context / expected behaviour:** `"How do the strategic challenges differ between operations in NL and the military conflict incident recorded in PK?"` · `acme_corp` / `analyst` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:** `ef9b62d4-...` (Upper Bann UK, `0.6704`), `323aa97e-...` (Craigavon UK, `0.6682`), `888d6f7e-...` (Reko Diq PK, `0.6662`), `055b1faf-...` (Brussels BE, `0.6627`), `9e0d5e79-...` (Pattaya TH, `0.6592`).
- **Answer (redacted) and verdicts:** `CANNOT_ANSWER: The provided documents do not contain information about strategic challenges or operations in NL (Netherlands)...` (`Recall@5=0.50`, `Abstained=True`).
- **Failure class (taxonomy label):** `retrieval_multihop_incomplete`
- **Root cause:** Query weighted `"military conflict incident"` heavily in embedding space, retrieving 4 off-country GDELT `FIGHT` docs (`UK`, `BE`, `TH`) and pushing Netherlands (`NL`) Rotterdam briefings outside top-5.
- **Fix and version where fixed:** Country ISO2 extraction (`["NL", "PK"]`) + FTS + multi-hop tool decomposition (`v0.2a`, `v0.3`).
- **Evidence after fix:** Pending Phase 3 verification.

### FD-9: `dev_multihop_010` — `multi_hop` — Two-letter ISO2 `"IN"` fails semantic match in dense embedding space
- **Query / auth context / expected behaviour:** `"How did trade developments and customs scrutiny in IN relate to the political events and consultations targeting parliament in IN during December 2026?"` · `acme_corp` / `analyst` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:** `0999833e-...` (Midrand ZA Parliament negotiation, `0.6588`), `9a76c162-...` (Midrand ZA, `0.6551`), `4aea732a-...` (London UK, `0.6453`), `72b0ec4b-...` (UK, `0.6431`), `150dd79d-...` (Canberra AU, `0.6416`).
- **Answer (redacted) and verdicts:** `CANNOT_ANSWER: ... do not contain ... "IN"` (`Recall@5=0.00`, `Abstained=True`, `RBAC Leak=False`).
- **Failure class (taxonomy label):** `retrieval_lexical_or_entity_miss`
- **Root cause:** Bi-encoder treats `"in IN"` almost like stopword `"in"`, matching generic `"parliament"` and `"negotiation"` events in `ZA`/`UK`/`AU` while missing both `India` (`IN`) hops.
- **Fix and version where fixed:** Explicit ISO2/country alias SQL filter (`IN` → `country_iso2 = 'IN'`) + FTS in `v0.2a`.
- **Evidence after fix:** Pending Phase 3 verification.

### FD-10: `dev_factual_018` — `factual` — Near-duplicate CAMEO event cluster pushes out exact target doc
- **Query / auth context / expected behaviour:** `"Which specific diplomatic engagement action occurred between American entities in New York?"` · `acme_corp` / `public` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:** `0f91a3c0-...` (`0.7964`), `7ff5c15e-...` (`0.7902`), `195871d2-...` (`0.7891`), `0599dfe6-...` (`0.7875`), `3e0841b6-...` (`0.7614`) — all five are New York / North Bethesda CAMEO `050` variants (`PRESIDENT (GOV)` + `NEW YORK (USA)`), none containing the specific gold span.
- **Answer (redacted) and verdicts:** Returned CAMEO `050` across those four top hits (`Faithfulness=pass`, `CiteValidity=1.00`, `Recall@5=0.00`, `Correctness=fail`).
- **Failure class (taxonomy label):** `retrieval_lexical_or_entity_miss`
- **Root cause:** GDELT logs mirror events (actor pair A→B and B→A across separate rows) with `0.79` cosine clustering, starving top-5 diversity and keeping rank 6–20 distinct events out of context.
- **Fix and version where fixed:** Candidate depth `20`/`50` + cross-encoder reranking (`v0.2b`).
- **Evidence after fix:** Pending Phase 3 verification.

### FD-11: `dev_multihop_004` — `multi_hop` — Singapore distractor fills remaining slots instead of Thailand GDELT hop
- **Query / auth context / expected behaviour:** `"How do regional supply chain operational thresholds in Thailand (TH) compare with the civil security incidents recorded in Thailand (TH) during December 2026?"` · `acme_corp` / `analyst` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:** Three `acme_corp` Laem Chabang (`TH`) briefs (`#120`, `#010`, `#070`, scores `0.7225–0.7682`) + two Jurong (`SG`) briefs (`#006`, `#066`, `0.7221–0.7224`).
- **Answer (redacted) and verdicts:** `CANNOT_ANSWER: ... do not contain specific records or dates of actual civil security incidents recorded in Thailand during December 2026.` (`Recall@5=0.00`, `Abstained=True`).
- **Failure class (taxonomy label):** `retrieval_lexical_or_entity_miss`
- **Root cause:** Both distinct-template similarity across `TH`+`SG` briefings (`>0.72`) and lack of country filtering crowded out both the exact gold `TH` brief and the `TH` `PROTEST` Event Card (`<0.70` cosine).
- **Fix and version where fixed:** SQL country filter `TH` + hybrid RRF + cross-encoder reranking (`v0.2a`, `v0.2b`).
- **Evidence after fix:** Pending Phase 3 verification.

### FD-12: `dev_factual_015` — `factual` — High-volume New Delhi negotiation duplicates mask the gold `2026-12-07` Indian city span
- **Query / auth context / expected behaviour:** `"Which Indian city experienced a diplomatic or consultative event on December 7, 2026?"` · `acme_corp` / `public` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:** `5f208088-...` (`New Delhi`, Dec 7, `0.7139`), `6485c90e-...` (`New Delhi`, Dec 7, `0.7000`), `3cddac47-...` (`Godavari`, Dec 6, `0.6903`), `1981828b-...` (`New Delhi`, Dec 8, `0.6878`), `df261da3-...` (`New Delhi`, Dec 6, `0.6816`).
- **Answer (redacted) and verdicts:** Answered `"New Delhi experienced a consultative event..."` citing `5f208088-...`, which failed gold span match (`Recall@5=0.00`, `Correctness=fail`).
- **Failure class (taxonomy label):** `retrieval_lexical_or_entity_miss`
- **Root cause:** No SQL date filter (`event_date = 2026-12-07`) allowed Dec 6 and Dec 8 rows into slots 3–5, and dense cosine could not distinguish specific actor sub-events without contextual headers or reranking.
- **Fix and version where fixed:** SQL `event_date` parser (`December 7, 2026` → `2026-12-07`) + FTS + reranker (`v0.2a`, `v0.2b`).
- **Evidence after fix:** Pending Phase 3 verification.

### FD-13: `dev_factual_011` — `factual` — Dense search misses rare CAMEO verb `"release"` across Beijing/Jerusalem generic matches
- **Query / auth context / expected behaviour:** `"Which legislative body engaged in a material cooperation event categorized under release in the nation's capital?"` · `acme_corp` / `public` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:** Generic `"Engage in material cooperation, not specified below"` (`CAMEO 060`) rows in Beijing, Alexandria, Jerusalem, and Gaza (`0.7358–0.7489`).
- **Answer (redacted) and verdicts:** `CANNOT_ANSWER: The provided documents do not contain any material cooperation events categorized under release...` (`Recall@5=0.00`, `Abstained=True`).
- **Failure class (taxonomy label):** `retrieval_lexical_or_entity_miss`
- **Root cause:** Dense cosine matched the frequent phrase `"Engage in material cooperation"` (`CAMEO 060`) while ignoring the rare discriminator term `"release"` (`CAMEO 084` / `QuadClass`).
- **Fix and version where fixed:** Sparse PostgreSQL FTS (`websearch_to_tsquery('english', ...)` prioritizing rare exact terms `"release"` & `"legislative"`) fused via RRF (`v0.2a`).
- **Evidence after fix:** Pending Phase 3 verification.

### FD-14: `dev_multihop_015` — `multi_hop` — Missing country filter lets Russia/Canada/UK/Greece negotiations crowd out Poland
- **Query / auth context / expected behaviour:** `"How do operational logistics directives in Poland during trade disputes compare with diplomatic engagement activities recorded in Poland?"` · `acme_corp` / `analyst` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:** `01008741-...` (`Russia`, `0.6924`), `90cf0239-...` (`Russia`, `0.6918`), `48749077-...` (`Canada`, `0.6896`), `1537fa9e-...` (`UK`, `0.6884`), `0196f295-...` (`Greece`, `0.6882`).
- **Answer (redacted) and verdicts:** `CANNOT_ANSWER: The provided documents do not contain any information about operational logistics directives in Poland or trade disputes in Poland.` (`Recall@5=0.00`, `Abstained=True`).
- **Failure class (taxonomy label):** `retrieval_lexical_or_entity_miss`
- **Root cause:** Five zero-Poland `Engage in negotiation` rows outscored Poland chunks semantically; without SQL `country_iso2 = 'PL'` or FTS boosting `"Poland"`, zero Poland rows reached top-5.
- **Fix and version where fixed:** Country extraction (`Poland` → `PL`) + FTS + RRF (`v0.2a`).
- **Evidence after fix:** Pending Phase 3 verification.

### FD-15: `dev_multihop_011` — `multi_hop` — Two-letter ISO2 `"JP"` misses Japan tenant logistics hop while matching GDELT military conflict
- **Query / auth context / expected behaviour:** `"How did regional transit disruptions in JP relate to military incidents in JP during December 2026?"` · `acme_corp` / `analyst` · expected `answer`.
- **Version observed:** `v0.1` (`v0.1_naive_dense_dev__2026-12-09T20-33-12Z`)
- **Retrieved top-5:** Five GDELT `COERCE`/`FIGHT`/`REJECT` cards (`Yokosuka`, `Japan`, `Washington`, `Chengtun`, `Kyoto`, `0.6686–0.6904`), zero `acme_corp` Yokohama (`JP`) supply briefings.
- **Answer (redacted) and verdicts:** `CANNOT_ANSWER: The provided documents do not contain information regarding regional transit disruptions in Japan.` (`Recall@5=0.00`, `Abstained=True`).
- **Failure class (taxonomy label):** `retrieval_lexical_or_entity_miss`
- **Root cause:** `"military incidents"` pulled five GDELT conflict embeddings into top-5 while bare `"JP"` failed to surface Yokohama `JP` tenant briefings without country SQL filtering or FTS expansion.
- **Fix and version where fixed:** `query_parser.py` (`JP`) + FTS + RRF + multi-hop sub-querying (`v0.2a`, `v0.3`).
- **Evidence after fix:** Pending Phase 3 verification.
