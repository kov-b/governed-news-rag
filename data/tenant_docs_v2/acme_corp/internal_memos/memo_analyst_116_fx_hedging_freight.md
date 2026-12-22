---
doc_id: "32455065-cd3c-5210-b386-ee85cdbb596b"
tenant_id: "acme_corp"
access_role: "analyst"
title: "Ocean Contract Freight & Bunker Surcharge Hedge Note — Busan Transshipment Pier (ACM-2116)"
event_date: "2026-11-30"
country_iso2: "KR"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_analyst_116_fx_hedging_freight.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_fx_hedging_freight"
training_eligible: false
split_group: "dev"
word_count: 745
content_sha256: "47774d5c7bc22a256d3a16b0d158a43500709b509553f1933c205760b8e1a7e3"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2116"
---

# Ocean Contract Freight & Bunker Surcharge Hedge Note — Busan Transshipment Pier (ACM-2116)

**Tenant:** acme_corp  
**Classification:** Internal Risk & Compliance — Analyst Tier  
**Target Execution Date:** 2026-11-30  
**Asset Ref:** ACM-2116  

---

## 1. Executive Summary and Operational Context

Acme Corp maintains high-volume transshipment flows through the Busan Transshipment Pier (KR) to support North Asian distribution nodes. Volatility in spot freight rates and High Sulfur Fuel Oil (HSFO) bunker indices introduces severe margin compression risks heading into the fourth quarter of fiscal 2026. This memo establishes the operational risk parameters, financial exposure thresholds, and hedging structures required to lock in contract freight rates and bunker adjustment factors (BAF) for the Busan hub ahead of the 2026-11-30 deadline.

Current baseline projections indicate a 22% quarter-on-quarter variance in regional slot costs if unhedged. To protect operating income, logistics operations and treasury must execute a zero-cost collar freight structure combined with fixed-floating BAF swaps tied directly to the Singapore 380cst bunker fuel benchmark.

---

## 2. Risk Exposure and Variance Analysis

Operations at Busan Transshipment Pier are exposed to two primary cost vectors: baseline ocean slot freight and fuel-linked bunker surcharges. The convergence of peak-season port congestion surcharges and fluctuating crude oil markets creates a compound exposure profile.

*   **Freight Rate Volatility:** Spot market turbulence on the trans-Pacific and intra-Asia feeder loops threatens long-term service contract stability. Without a binding rate ceiling, Acme Corp faces spot-market spikes exceeding USD 3,200 per Forty-Equivalent Unit (FEU).
*   **Bunker Surcharge Sensitivity:** The current BAF mechanism utilized by carriers calling at Busan adjusts monthly based on historical bunker pricing lags. This creates a basis risk where Acme Corp pays inflated surcharges during falling bunker markets.
*   **Operational Bottlenecks:** Busan Transshipment Pier continues to experience berth productivity constraints, leading to potential vessel demurrage charges and container dwell-time penalties that compound freight inefficiencies.

| Risk Vector | Baseline Metric (Current) | Stress Scenario (Q4 2026) | Financial Impact (USD / Month) | Mitigation Owner |
| :--- | :--- | :--- | :--- | :--- |
| **Ocean Freight (FEU)** | $2,450 / FEU | $3,350 / FEU | $450,000 variance | Global Logistics Lead |
| **Bunker Surcharge (BAF)** | $380 / ton (HSFO) | $520 / ton (HSFO) | $210,000 variance | Treasury Operations |
| **Port Demurrage / Dwell** | 3.2 Days Average | 5.8 Days Average | $95,000 penalty exposure | Busan Port Operations Manager |

---

## 3. Hedging Structure and Execution Parameters

To insulate Acme Corp from the identified vulnerabilities, the enterprise will execute a dual-instrument hedging strategy prior to the 2026-11-30 valuation cutoff. 

### Freight Collar Execution
Treasury will enter into a zero-cost freight collar with core carrier partners covering a minimum volume threshold of 1,500 FEUs per month originating from Busan. 
*   **Floor Price:** Established at $2,200 / FEU to participate in potential downward spot corrections.
*   **Cap Price:** Locked firmly at $2,750 / FEU, capping maximum exposure during capacity crunches.

### Bunker Swap Agreement
The BAF exposure will be mitigated via a fixed-floating swap referencing the Singapore 380cst average price index. By fixing the fuel component at $410 per metric ton, Acme Corp neutralizes monthly carrier-imposed surcharge volatility. Any variance between the floating market price and the fixed strike price will be settled monthly through financial accounts rather than operational invoice adjustments, preserving streamlined carrier payment workflows.

---

## 4. Compliance, Monitoring, and Action Mandates

Execution of ACM-2116 requires strict adherence to internal treasury controls and maritime regulatory frameworks. The compliance division has cleared the structure under regional anti-trust and maritime trade guidelines, provided that volume commitments do not breach minimum operational take-or-pay thresholds.

### Action Items and Ownership
1.  **Contract Finalization:** Global Procurement and Legal Counsel must finalize the carrier rider agreements incorporating the freight collar terms by 2026-11-20.
2.  **Treasury Execution:** The Treasury Operations Desk is authorized to execute the Singapore 380cst bunker swap hedges upon market open on 2026-11-25, ensuring full alignment with the 2026-11-30 settlement date.
3.  **Operational Monitoring:** The Busan Port Operations Manager will track container dwell times daily. Any metric exceeding 4.5 days must be escalated immediately to the Global Logistics Lead to reroute transshipment feeder vessels and avoid demurrage accumulation.

Non-compliance with these execution windows or failure to maintain required hedge ratios will result in an immediate audit by the Enterprise Risk Committee.


## 5. Verified Control Annex
Audited control record ACM-2116 for Busan Transshipment Pier (KR) mandates a binding operational reserve ceiling of 915 tonnes effective 2026-11-25.
