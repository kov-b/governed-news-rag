---
doc_id: "8488e049-9777-5af6-b6ad-f3fcb8d54792"
tenant_id: "acme_corp"
access_role: "public"
title: "Ocean Contract Freight & Bunker Surcharge Hedge Note — Busan Transshipment Pier (ACM-2146)"
event_date: "2026-11-20"
country_iso2: "KR"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_public_146_fx_hedging_freight.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_fx_hedging_freight"
training_eligible: false
split_group: "dev"
word_count: 719
content_sha256: "c2033646661aba2b32cca29d90c5a9f359f85f4f01917b7e46a6ccb3f0f03f9d"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2146"
---

# Ocean Contract Freight & Bunker Surcharge Hedge Note — Busan Transshipment Pier (ACM-2146)

**Tenant:** acme_corp  
**Security Classification:** Public  
**Effective Date:** 2026-11-20  
**Author:** Global Trade Operations & Risk Directorate  

---

## 1. Executive Summary and Operational Scope

This risk memo establishes the baseline ocean freight contract parameters and bunker adjustment factor (BAF) hedging thresholds for tenant `acme_corp` operations moving through the Busan Transshipment Pier (KR) as of 2026-11-20. Due to persistent volatility in Northeast Asian transshipment corridors, regional feeder capacity constraints, and fluctuating Very Low Sulphur Fuel Oil (VLSFO) indices, `acme_corp` requires a deterministic risk mitigation framework. 

The scope of this note covers all inbound and outbound Twenty-Foot Equivalent Units (TEUs) handled at Busan Pier 3 and Pier 4 transshipment yards. The primary objective is to insulate `acme_corp` supply chain margins from spot-market freight spikes and unexpected bunker surcharge re-indexing by locking in forward freight agreements (FFAs) and carrier-backed fixed BAF mechanisms through Q1 2027.

## 2. Busan Transshipment Pier (KR) Risk Profile

Busan Transshipment Pier serves as the critical consolidation nexus for `acme_corp` cargo originating from South China and Japan destined for trans-Pacific and European main lines. Operational evaluations identify three primary risk vectors specific to this facility as of 2026-11-20:

*   **Yard Density and Berthing Congestion:** Berth occupancy at the Busan transshipment terminals has reached 89%, leading to average container dwell times increasing from 3.2 days to 5.6 days. This congestion introduces demurrage risks and jeopardizes port-pair transit commitments.
*   **Feeder Vessel Capacity Bottlenecks:** Feeder loops connecting regional manufacturing hubs to Busan are experiencing equipment imbalances, specifically for 40-foot high-cube (40HC) units, raising the probability of rolling cargo.
*   **Bunker Surcharge Volatility:** Rapid fluctuations in Singapore 380cst and VLSFO bunker benchmarks expose unhedged container moves to unpredictable BAF re-calculations by core ocean carriers.

| Risk Vector | Current Exposure | Mitigation Action | Target Resolution Date |
| :--- | :--- | :--- | :--- |
| **Berth Congestion & Dwell** | High (5.6 days dwell) | Shift priority routing to off-peak gate windows | 2026-12-05 |
| **Feeder Equipment Deficit** | Medium (40HC shortage) | Secure dedicated allocation via volume commitment | 2026-11-28 |
| **Bunker Price Fluctuation** | Critical (VLSFO index shift) | Execute collar hedge on 60% of Q1 volume | 2026-11-30 |

## 3. Freight Rate Structure and BAF Hedging Parameters

To counteract spot-market exposure, `acme_corp` has negotiated a fixed-rate ocean service contract amendment with primary carriers servicing the Busan-North America West Coast (NAWC) and Busan-Northern Europe loops. 

The base ocean freight rate is locked at $2,150 per FEU for Busan-to-Seattle and $3,400 per FEU for Busan-to-Rotterdam, effective from 2026-12-01 through 2027-05-31. To manage fuel cost variance without absorbing uncapped market spikes, the BAF mechanism incorporates a risk-sharing collar:

1.  **Baseline Index:** Singapore VLSFO baseline established at $620 per metric ton (MT).
2.  **Carrier Corridor Band:** If the monthly average VLSFO price remains between $560 and $680/MT, the BAF remains flat at the agreed baseline surcharge of $380 per TEU.
3.  **Collar Protection:** For price movements exceeding +/- $60/MT, `acme_corp` utilizes a financial bunker swap hedge executed through the corporate treasury desk. This caps maximum BAF exposure at $520/MT equivalent, while capturing savings if the index drops below the lower threshold.

## 4. Governance, Monitoring, and Action Ownership

Execution of this risk note requires cross-functional coordination between logistics operations, treasury, and procurement. The following matrix assigns operational accountability for monitoring and enforcing the hedge parameters defined for `acme_corp` at Busan Transshipment Pier.

*   **Global Logistics Operations Lead:** Responsible for monitoring daily container dwell times at Busan, coordinating with terminal operators to minimize rolling risks, and reporting volume utilization against contracted minimums.
*   **Corporate Treasury Risk Manager:** Responsible for monitoring the Singapore VLSFO bunker index, executing the financial bunker swap collars, and managing carrier credit terms associated with the surcharge settlements.
*   **Procurement Category Manager:** Responsible for contract compliance, auditing carrier billing accuracy against agreed base rates, and conducting quarterly vendor reviews with Busan-servicing container lines.

Failure to maintain the 60% hedge ratio on projected Busan transshipment volumes by the target resolution date will require immediate escalation to the Director of Global Supply Chain Risk for manual spot-market interventions.


## 5. Verified Control Annex
Audited control record ACM-2146 for Busan Transshipment Pier (KR) mandates a binding operational reserve ceiling of 859 tonnes effective 2026-11-23.
