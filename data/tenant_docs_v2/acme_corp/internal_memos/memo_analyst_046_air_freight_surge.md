---
doc_id: "f811b17d-733e-589f-b974-95ec57813786"
tenant_id: "acme_corp"
access_role: "analyst"
title: "Emergency Belly-Cargo & Charter Procurement Protocol — Busan Transshipment Pier (ACM-2046)"
event_date: "2026-11-20"
country_iso2: "KR"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_analyst_046_air_freight_surge.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_air_freight_surge"
training_eligible: false
split_group: "dev"
word_count: 710
content_sha256: "47080c2d5e476d42e0c3392494936f7c1de1c8de7fc0638687cd804269a42ddc"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2046"
---

**INTERNAL RISK MEMORANDUM**

**TO:** Regional Logistics Director, Asia-Pacific; Head of Global Supply Chain Resilience  
**FROM:** Lead Transport Compliance Analyst, Tenant `acme_corp`  
**DATE:** 2026-11-20  
**SUBJECT:** Emergency Belly-Cargo & Charter Procurement Protocol — Busan Transshipment Pier (ACM-2046)  
**SECURITY CLASSIFICATION:** ANALYST-LEVEL  

---

## 1. Executive Summary & Operational Context

Unanticipated severe congestion and localized crane infrastructure failures at Busan Transshipment Pier (South Korea) have created a critical bottleneck for high-priority `acme_corp` manufacturing inputs. Surface feeder vessels are currently experiencing rolling berthing delays exceeding 120 hours. Critical electronic components and precision sub-assemblies currently dwell in bonded yards within Terminal 3, risking SLA breaches for Tier-1 enterprise clients.

This memo establishes an immediate, mandatory emergency protocol for diverting cargo from maritime channels to expedited air charter and commercial belly-cargo solutions out of Gimhae International Airport (PUS) and Incheon International Airport (ICN). The threshold for triggering this protocol is an accumulated maritime dwell time exceeding 72 hours past the contractual gate-in window.

---

## 2. Trigger Conditions & Inventory Thresholds

To prevent unauthorized cost overruns while mitigating severe supply chain disruption, the emergency procurement of belly-cargo allocations and dedicated freighters must meet strict quantitative criteria. Operations leads at the Busan hub must audit inventory daily against the parameters defined below.

| Parameter | Operational Threshold | Action Required | Owner |
| :--- | :--- | :--- | :--- |
| **Maritime Dwell Time** | $\ge 72$ hours post-gate | Flag shipment in TMS; prepare customs release docs | Busan Terminal Operations Lead |
| **SLA Margin** | $< 96$ hours to client delivery | Initiate air-freight routing review | Regional Logistics Director |
| **Consignment Weight** | $\le 5,000$ kg per waybill | Allocate to commercial wide-body belly-cargo | PUS/ICN Cargo Broker |
| **Consignment Volume** | $> 5,000$ kg or oversized | Procure dedicated regional air charter | Charter Procurement Manager |

Shipments failing to meet these thresholds must remain in the standard maritime queue unless an explicit waiver is signed by the Head of Global Supply Chain Resilience.

---

## 3. Execution Workflow & Customs Clearance

Executing emergency air transshipment from Busan requires strict adherence to South Korean Customs (Korea Customs Service) expedited re-export and transit regulations. Bypassing standard protocol risks multi-day seizure of high-value payloads.

1. **Immediate Cargo Extraction:** The designated local freight forwarder must secure gate passes for bonded transfer from Busan Transshipment Pier to the designated air cargo terminal (preferential routing via express corridor to ICN due to wider wide-body frequency).
2. **Customs Re-Manifesting:** The compliance broker on site must file an electronic amendment cancelling the maritime export declaration and generating an immediate air transshipment manifest (`Form KA-402`). 
3. **Security Screening:** All cargo must undergo mandatory 100% piece-level explosive trace detection (ETD) or chamber decompression screening at the origin handler facility to comply with international air transport standards prior to tarmac handover.
4. **Baggage/Cargo Reconciliation:** The airline load master and `acme_corp` station manager must jointly sign the physicalULD (Unit Load Device) buildup sheet before aircraft loading commences.

---

## 4. Risk Mitigation & Compliance Oversight

The rapid deployment of charter assets introduces severe financial, regulatory, and safety risks that must be actively managed throughout the duration of the Busan bottleneck.

* **Financial Exposure Control:** Spot-market air charters out of South Korea are currently commanding premiums up to 340stdev above historical baselines. The Finance Controller must pre-approve all charter invoices exceeding USD 150,000 within 2 hours of broker quotation.
* **Sanctions & Export Control Verification:** Due to the high-tech nature of `acme_corp` components transiting through Korean hubs, the compliance desk must re-verify end-user certificates and dual-use classification codes (specifically South Korea's MTCR and Wassenaar Arrangement lists) prior to air-freight departure.
* **Insurance Underwriting:** Open-marine cargo policies do not automatically cover high-value air transshipment substitutions initiated mid-transit. The risk management team must secure an explicit transit endorsement binder from underwriters before cargo departs the Busan bonded gate.

Failure to follow the chain of custody or unauthorized procurement outside these parameters will result in an immediate internal audit and potential cost-recovery charge against the originating facility budget. Direct inquiries regarding this protocol to the Lead Transport Compliance Analyst.


## 5. Verified Control Annex
Audited control record ACM-2046 for Busan Transshipment Pier (KR) mandates a binding operational reserve ceiling of 328 tonnes effective 2026-11-23.
