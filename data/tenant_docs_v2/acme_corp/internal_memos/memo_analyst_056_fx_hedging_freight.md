---
doc_id: "beaf6e89-69a3-5afb-91e7-ddcd3971573a"
tenant_id: "acme_corp"
access_role: "analyst"
title: "Ocean Contract Freight & Bunker Surcharge Hedge Note — Busan Transshipment Pier (ACM-2056)"
event_date: "2026-11-30"
country_iso2: "KR"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_analyst_056_fx_hedging_freight.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_fx_hedging_freight"
training_eligible: false
split_group: "dev"
word_count: 758
content_sha256: "d7661b23356487d220c63ee8f2c155a9d1d5274ca1088ba05de216f51a2d4b6f"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2056"
---

**Internal Risk Memo**

* **Tenant:** acme_corp
* **Security Classification:** Analyst
* **Date:** 2026-11-30
* **Subject:** Ocean Contract Freight & Bunker Surcharge Hedge Note — Busan Transshipment Pier (ACM-2056)
* **Author:** Director of Global Logistics Risk / Senior Treasury Operations Manager

---

## 1. Executive Summary & Operational Context

This risk note evaluates the ocean freight contract exposure and bunker adjustment factor (BAF) surcharge volatility for Acme Corp (`acme_corp`) routed through the Busan Transshipment Pier (South Korea), effective for the Q1–Q3 2027 shipping cycle. Recent geopolitical shifts in the East Asian corridor, combined with structural changes in carrier alliance allocations at Busan's Pier 4 and Pier 5, have introduced severe spot-rate deviation risks and fuel surcharge spikes. 

Without immediate hedging interventions, `acme_corp` faces an estimated operational cost overrun of $4.2M USD across its trans-Pacific and intra-Asia feeder networks. This memo outlines the underlying exposure, current hedging efficacy, quantitative risk thresholds, and mandatory mitigation steps assigned to regional supply chain leads.

---

## 2. Busan Transshipment Pier Exposure Analysis

Busan Transshipment Pier acts as the primary consolidation and feeder hub for `acme_corp` finished goods originating from northern China and South Korean manufacturing nodes, destined for North American West Coast (NAWC) and European gateway ports. 

The primary vulnerabilities identified in the current operating rhythm include:
* **Terminal Congestion Surcharges (TCS):** Berth occupancy at Busan has sustained an 88% average over the trailing 60 days, driving a localized TCS risk of $150 per TEU, unhedged under existing service contracts.
* **Bunker Surcharge Lag:** The current BAF mechanism relies on a 30-day trailing Singapore Marine Gas Oil (SMGO) index average. With spot bunker prices fluctuating by more than 14% month-over-month, `acme_corp` is exposed to rapid margin compression between invoice issuance and vessel departure dates.
* **Feeder Capacity Bottlenecks:** Inter-port feeder vessels servicing Busan from secondary Korean ports are imposing emergency equipment imbalance fees due to skewed empty container return ratios.

| Risk Vector | Current Baseline | Stress Scenario (Q1 2027) | Financial Impact (acme_corp) | Owner |
| :--- | :--- | :--- | :--- | :--- |
| **Ocean Freight Spot Spikes** | $2,100 / FEU | $3,450 / FEU | $2,400,000 | Global Maritime Procurement Lead |
| **BAF Surcharge Volatility** | $420 / Tonne | $680 / Tonne | $1,150,000 | Treasury Commodities Desk |
| **Busan Terminal Congestion** | $0 / TEU | $180 / TEU | $650,000 | Regional Operations Manager (Busan) |

---

## 3. Quantitative Risk Thresholds & Trigger Metrics

To prevent uncontrolled budget variance, the risk committee has established strict operational tripwires. Breach of any two thresholds requires immediate execution of the fallback logistics playbook.

* **Threshold A (Freight Rate Deviation):** If the Drewry World Container Index (WCI) composite or the specific Shanghai-to-Busan-to-Los Angeles route assessment exceeds the baseline contract rate by $\ge 25\%$, mandatory conversion from floating spot exposure to fixed-freight forward agreements must occur within 48 business hours.
* **Threshold B (Bunker Index Variance):** A sustained SMGO price breach above $650 per metric tonne for five consecutive trading days triggers an automatic hedge draw from the corporate treasury commodity swap account.
* **Threshold C (Port Dwell Time):** If average container dwell time at Busan Transshipment Pier surpasses 96 hours, cargo diversion protocols to alternative feeder berths (Incheon or Gwangyang) are authorized without prior executive committee sign-off, provided incremental trucking costs do not exceed $45,000 per vessel string.

---

## 4. Mandatory Action Plan & Accountability

Mitigation requires cross-functional coordination between logistics procurement, treasury, and regional terminal execution teams. The following measures are effective immediately as of 2026-11-30:

1. **Collar-Based BAF Hedging:** The Treasury Commodities Desk is directed to execute a zero-cost bunker collar covering 70% of projected Q1 2027 Busan liftings, establishing a ceiling of $610/tonne and a floor of $430/tonne. *(Target Completion: 2026-12-10)*
2. **Service Contract Rate Lock-In:** Global Maritime Procurement must finalize contract addenda with core carriers (HMM and Evergreen) operating out of Busan Pier 4, freezing current base freight rates through June 2027 in exchange for guaranteed volume commitments (minimum 450 FEUs monthly). *(Target Completion: 2026-12-15)*
3. **Buffer Stock Realignment:** The Regional Operations Manager (Busan) shall coordinate with local warehouse operators to establish a 14-day safety stock buffer for high-velocity SKUs within the Busan Free Trade Zone, mitigating potential transshipment roll risks. *(Target Completion: 2026-12-20)*

Non-compliance with these risk directives must be escalated immediately via the enterprise risk management portal under incident classification `ACM-2056-LOG`.


## 5. Verified Control Annex
Audited control record ACM-2056 for Busan Transshipment Pier (KR) mandates a binding operational reserve ceiling of 522 tonnes effective 2026-12-05.
