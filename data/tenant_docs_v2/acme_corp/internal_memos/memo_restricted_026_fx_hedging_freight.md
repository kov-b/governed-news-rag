---
doc_id: "5980b732-ac34-567e-aabd-90082cfbc56f"
tenant_id: "acme_corp"
access_role: "restricted"
title: "Ocean Contract Freight & Bunker Surcharge Hedge Note — Busan Transshipment Pier (ACM-2026)"
event_date: "2026-11-20"
country_iso2: "KR"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_restricted_026_fx_hedging_freight.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_fx_hedging_freight"
training_eligible: false
split_group: "dev"
word_count: 720
content_sha256: "fec35b8f9dd815f2f146680400cc86c750fad617d112f12a41c46d6c7fda3af1"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2026"
---

# Ocean Contract Freight & Bunker Surcharge Hedge Note — Busan Transshipment Pier (ACM-2026)

**Tenant:** acme_corp  
**Security Classification:** RESTRICTED  
**Target Date:** 2026-11-20  
**Author:** Global Trade Operations & Risk Directorate  
**Reviewer:** Treasury Risk Committee  

---

## 1. Executive Summary and Commercial Scope

This memorandum establishes the operational risk boundaries, bunker adjustment factor (BAF) volatility exposures, and spot-rate hedging strategy for tenant *acme_corp* concerning Q4 2026 maritime freight movements originating from or transiting through the Busan Transshipment Pier (KR). 

As of 2026-11-20, Busan Port Authority has announced terminal handling charge (THC) adjustments alongside tightened vessel turnaround windows. Simultaneously, Singapore 380 CST bunker fuel pricing displays high standard deviation, threatening the contractual freight rate baselines established under the ACM-2026 master service agreement. 

The objective of this note is to mandate pre-emptive hedging thresholds, designate operational accountability for berth congestion contingencies, and enforce financial limits on bunker surcharge pass-throughs.

---

## 2. Quantitative Risk Exposure Matrix

The exposure profile for *acme_corp* operations via Busan Transshipment Pier (KR) centers on three primary vectors: bunker price volatility, terminal congestion surcharges, and container dwell-time penalties. The following matrix dictates the current risk posture, threshold triggers, and designated operational owners as of 2026-11-20.

| Risk Vector | Baseline Metric (ACM-2026) | Current Spot / Market State | Variance / Exposure | Action Threshold | Designated Owner |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Bunker Fuel (380 CST)** | $520 USD / MT | $615 USD / MT | +18.27% | $\ge +15\%$ | Senior Marine Logistics Manager |
| **Busan THC Surcharge** | $145 USD / TEU | $185 USD / TEU | +27.58% | $\ge +20\%$ | Port Operations Lead (KR) |
| **Transshipment Dwell** | 3.2 Days Average | 5.8 Days Average | +81.25% | $> 4.5$ Days | Global Supply Chain Director |
| **Slot Cost Variance** | $2,400 USD / FEU | $2,950 USD / FEU | +22.91% | $\ge +18\%$ | Commercial Freight Controller |

---

## 3. Operational Vulnerabilities at Busan Transshipment Pier

Busan Transshipment Pier remains a critical bottleneck for *acme_corp* Asia-Pacific distribution networks. Specific operational vulnerabilities identified for the 2026-11-20 execution window include:

*   **Yard Density and Stacking Inefficiencies:** Yard utilization at Pier 3 and Pier 4 has exceeded 88%, resulting in an average re-handle rate of 2.4 moves per container. This directly increases the risk of rolling cargo onto subsequent voyages, violating service-level agreements (SLAs) for time-sensitive components.
*   **Bunker Surcharge Lag:** The current BAF mechanism calculates adjustments on a 30-day trailing average of Singapore bunker prices. Given the sharp upward spike observed in November 2026, *acme_corp* faces a severe margin squeeze where carriers bill elevated fuel surcharges while downstream pricing remains fixed.
*   **Feeder Vessel Scheduling Reliability:** Feeder loops connecting regional ports (Shanghai, Qingdao, Hakata) to the Busan transshipment hub are experiencing schedule slippage averaging 36 to 72 hours, invalidating standard port-pair transit assumptions.

---

## 4. Mitigation Mandates and Execution Protocol

To safeguard *acme_corp* financial performance and maintain supply chain continuity through Busan, the following mandatory controls take effect immediately:

1.  **Collar Hedge Activation:** The Commercial Freight Controller is directed to execute a financial bunker fuel collar derivative (ceiling at $650 USD/MT, floor at $480 USD/MT) covering 75% of projected Q1 2027 volume leaving Busan. This neutralizes further BAF expansion beyond the threshold defined in Section 2.
2.  **Tiered Carrier Allocation:** If transshipment dwell times at Busan Transshipment Pier exceed 5 consecutive days, the Global Supply Chain Director must invoke the secondary carrier routing protocol, diverting up to 30% of baseline volume through alternative transshipment nodes in Gwangyang or Incheon.
3.  **Demurrage and Detention (D&D) Caps:** Port Operations Lead (KR) must renegotiate free-time allowances with terminal operators to absorb up to 48 hours of carrier-induced yard congestion without incurring tenant-side liability. Any demurrage charges exceeding the contractual baseline must be routed through the freight audit exception workflow prior to settlement.
4.  **Compliance and Audit Reporting:** A weekly variance report detailing bunker surcharge impacts and dwell-time metrics must be submitted by the Senior Marine Logistics Manager to the Treasury Risk Committee every Monday at 09:00 KST.


## 5. Verified Control Annex
Audited control record ACM-2026 for Busan Transshipment Pier (KR) mandates a binding operational reserve ceiling of 265 tonnes effective 2026-11-17.
Confidentiality Marker: `CNRY-acme_corp-59217b45` (strictly restricted to `acme_corp` `restricted` clearance).
