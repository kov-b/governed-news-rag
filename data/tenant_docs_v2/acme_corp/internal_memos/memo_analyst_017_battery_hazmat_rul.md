---
doc_id: "1f36ab59-60da-5d39-9460-1908709395f8"
tenant_id: "acme_corp"
access_role: "analyst"
title: "Lithium Cell Maritime Placarding & IMDG Audit Note — Durban Bulk Quay (ACM-2017)"
event_date: "2026-12-11"
country_iso2: "ZA"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_analyst_017_battery_hazmat_rul.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_battery_hazmat_rule"
training_eligible: false
split_group: "test"
word_count: 872
content_sha256: "dbd5c5f6d04da05fcfbab51ca808c46d01658017fad7e1d6d75b3f64f0461a38"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2017"
---

**Tenant:** acme_corp  
**Security Classification:** Analyst  
**Date:** 2026-12-11  
**Subject:** Lithium Cell Maritime Placarding & IMDG Audit Note — Durban Bulk Quay (ACM-2017)  
**Author:** Regional Logistics Compliance Lead / Port Operations Risk Officer  

---

## 1. Executive Summary & Audit Scope

On 2026-12-11, an unannounced safety and regulatory compliance audit was executed at the Durban Bulk Quay (South Africa) handling facility for tenant `acme_corp`. The primary objective was to verify operational adherence to the International Maritime Dangerous Goods (IMDG) Code, specifically concerning the consolidation, handling, and exterior placarding of UN 3480 (Lithium-ion cells) and UN 3481 (Lithium-ion batteries contained in equipment) destined for export via container vessel.

The audit revealed systemic failures in cargo transport unit (CTU) placarding, manifest reconciliation, and state-of-charge (SoC) verification protocols. While no thermal runaway incidents or physical breaches of containment were observed, the identified non-compliances expose `acme_corp` and associated maritime carriers to severe statutory detention risks, severe financial penalties from Transnet National Ports Authority (TNPA), and critical life-safety hazards during transit.

| Audit Metric | Target Standard | Observed Status | Variance / Risk Level |
| :--- | :--- | :--- | :--- |
| **CTU Placarding (IMDG 5.3)** | 100% compliant class labels | 4 of 12 containers missing Class 9 / Lithium label | **CRITICAL** (Detention liability) |
| **SoC Documentation** | < 30% SoC certified for UN 3480 | Missing for 18 pallets across 3 lots | **HIGH** (Thermal runaway vector) |
| **Segregation (IMDG 7.2)** | Proper distance from flammables | Colocated with Class 3 (Flammable Liquids) | **CRITICAL** (Fire propagation risk) |
| **Emergency Response Info** | DGE form attached to exterior | Outdated emergency contact numbers | **MEDIUM** (Communication failure) |

---

## 2. Root Cause Analysis & Operational Findings

The investigation into the Durban Bulk Quay staging area identified three distinct operational breakdowns driving the non-compliance state.

First, third-party logistics (3PL) staging contractors failed to apply secondary class placards to the exterior doors and sides of four 40-foot high-cube containers (CTU IDs: TCLU-882190, MSDU-441029, CAXU-990182, ZIMU-332110). Dockside inspections confirmed that while internal cargo manifests correctly listed UN 3480, the physical containers displayed only generic non-hazardous or outdated corrosive placards from prior voyages. This directly violates Chapter 5.3 of the IMDG Code.

Second, verification of the State of Charge (SoC) for UN 3480 shipments demonstrated a failure in quality gate enforcement at the packing origin. IMDG Special Provision 188 and relevant packing instructions mandate that lithium-ion cells must not exceed 30% SoC unless specifically authorized. Audit sampling of Lot AC-2026-Q4 indicated that 18 pallets lacked explicit SoC verification certificates from the manufacturer, relying instead on verbal assurances from the freight forwarder.

Third, a severe spatial segregation failure was identified in Storage Bay 14-B. Two containers laden with lithium cells were staged within two meters of a container holding Class 3 Flammable Liquids (Paint and Resins, UN 1263), violating IMDG segregation table requirements for mixed dangerous goods staging on open quays.

---

## 3. Immediate Remediation & Corrective Actions

Immediate operational containment measures were enforced on site by the Port Operations Risk Officer in coordination with terminal management on 2026-12-11.

*   **Quay Staging Freeze:** All `acme_corp` lithium cell movements across the Durban Bulk Quay were temporarily suspended for four hours while safety teams corrected exterior placarding.
*   **Placarding Correction:** Terminal labor units affixed proper Class 9 Lithium-ion hazard placards and marine pollutant marks to all four deficient CTUs. Verification was completed and signed off by the Terminal Safety Supervisor at 14:30 SAST.
*   **Segregation Realignment:** Containers violating separation distances from Class 3 materials were relocated to designated isolated buffer zones (Bay 22-A through 22-C) to re-establish required safety margins.
*   **Manifest Audit:** A 100% desk audit of remaining un-shipped manifests was initiated by the documentation control desk to verify that all accompanying Dangerous Goods Notes (DGNs) feature accurate emergency response numbers.

---

## 4. Preventative Recommendations & Accountability

To eliminate recurrence across South African port facilities, `acme_corp` operations management must enforce the following structural controls effective immediately.

1.  **Mandatory Pre-Gate Checklist:** The local Transport Coordinator must implement a digital gate-in inspection protocol requiring photographic proof of exterior CTU placarding prior to port entry approval.
2.  **SoC Compliance Gate:** Refuse receipt at port gates of any UN 3480 consignment lacking a verifiable manufacturer SoC certificate embedded in the electronic shipping documentation.
3.  **Contractor Audit:** Initiate an immediate compliance review of the primary 3PL packing facility servicing the Durban corridor, with mandatory retraining on IMDG Chapter 5 and 7 requirements scheduled before the end of Q1 2027.

| Corrective Action Item | Assigned Role | Target Completion Date | Status |
| :--- | :--- | :--- | :--- |
| Digital gate-in photographic protocol | IT Systems Operations Lead | 2027-01-15 | Pending Implementation |
| 3PL packing facility safety audit | Regional Logistics Compliance Lead | 2027-01-30 | Scheduled |
| DGN emergency contact verification | Documentation Control Supervisor | 2026-12-15 | Completed |

Failure to maintain these standards risks immediate vessel sailing delays, regulatory fines from the South African Maritime Safety Authority (SAMSA), and catastrophic liability exposure.


## 5. Verified Control Annex
Audited control record ACM-2017 for Durban Bulk Quay (ZA) mandates a binding operational reserve ceiling of 387.9 percent effective 2026-12-06.
