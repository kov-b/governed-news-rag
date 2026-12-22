---
doc_id: "8d96e556-0d33-54cb-96d9-8104a7508dcc"
tenant_id: "acme_corp"
access_role: "analyst"
title: "Lithium Cell Maritime Placarding & IMDG Audit Note — Durban Bulk Quay (ACM-2077)"
event_date: "2026-12-11"
country_iso2: "ZA"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_analyst_077_battery_hazmat_rul.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_battery_hazmat_rule"
training_eligible: false
split_group: "test"
word_count: 778
content_sha256: "60246bd053b651f7b3cf0877c99cb45785da73885223a1b10f5661dcd0dfeff5"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2077"
---

# Lithium Cell Maritime Placarding & IMDG Audit Note — Durban Bulk Quay (ACM-2077)

**Tenant:** acme_corp  
**Classification:** Internal Risk & Compliance (Analyst Level)  
**Date:** 2026-12-11  
**Location:** Durban Bulk Quay, South Africa (ZADUR)  
**Author:** Lead Maritime Compliance Auditor, Global Logistics Security  

---

## 1. Executive Summary & Incident Context

On 2026-12-11, a routine compliance spot-check conducted by the Port Authority at the Durban Bulk Quay (Berth 104) identified severe regulatory non-compliance concerning a consolidated staging area of lithium-ion and lithium-metal cells managed by acme_corp. The affected cargo comprises 14 standard twenty-foot equivalent units (TEUs) destined for export via vessel *MV Southern Star*. 

The primary deficiency involves the systemic misapplication of International Maritime Dangerous Goods (IMDG) Code placards, specifically regarding UN 3480 (Lithium Ion Batteries) and UN 3090 (Lithium Metal Batteries). Several containers displayed outdated or missing Class 9 miscellaneous dangerous goods labels, alongside incorrect lithium battery handling marks. Given the high thermal runaway risk associated with bulk maritime transit in tropical conditions, this memorandum outlines the immediate operational exposures, assigns remediation ownership, and establishes mandatory corrective actions prior to the scheduled vessel cut-off time of 2026-12-13 at 18:00 SAST.

---

## 2. Regulatory & Operational Risk Analysis

The deviation directly violates Chapter 5.3 and Chapter 7.1.8 of the IMDG Code, as well as Transnet National Ports Authority (TNPA) Dangerous Goods Handling Bylaws. The following operational risks have been identified by the on-site compliance team:

*   **Port Authority Detention Risk:** TNPA Port Control has issued a verbal stop-notice. Failure to rectify placarding and documentation by 14:00 SAST on 2026-12-12 will result in a formal Section 45 Detention Order, preventing the movement of the 14 TEUs from the bulk staging yard to the container terminal.
*   **Carrier Refusal & Demurrage Exposure:** The vessel operator has indicated that unverified IMDG compliance will trigger an immediate load-list purge for the affected units. Daily demurrage and terminal storage penalties accrue at ZAR 4,500 per TEU per day.
*   **Safety & Fire Suppression Deficiencies:** Containers UN 3480-A through UN 3480-H contained mixed State of Charge (SoC) parameters exceeding the 30% statutory limit mandated for sea transport without specific Competent Authority approval. Furthermore, the external placards failed to display the correct emergency telephone numbers and UN numbers in contrasting Helvetica font of the requisite dimensions (100mm x 100mm minimum).

---

## 3. Audit Findings & Corrective Action Matrix

The following matrix details the specific non-compliances discovered during the Durban Bulk Quay audit, along with mandatory remediation steps, assigned owners, and strict deadlines.

| TEU / Batch ID | IMDG Non-Compliance Detail | Remediation Action Required | Assigned Owner | Deadline |
| :--- | :--- | :--- | :--- | :--- |
| **ACM-TEU-8801** to **8806** | Missing UN 3480 class placards on left flank and rear doors; faded lithium handling marks. | Apply weatherproof Class 9 placards and new lithium battery handling labels meeting ISO 7000 dimensions. | Senior Yard Operations Supervisor (Durban) | 2026-12-12 @ 10:00 SAST |
| **ACM-TEU-8807** to **8810** | Incorrect UN numbers displayed (showing UN 3481 instead of UN 3090 for metal cells). | Remove incorrect placards, wipe surface, and apply certified UN 3090 placards. Re-issue Dangerous Goods Note (DGN). | Documentation Compliance Specialist | 2026-12-12 @ 12:00 SAST |
| **ACM-TEU-8811** to **8814** | SoC verification logs missing from container pocket; suspected exceedance of 30% limit. | Conduct multimeter sample audit of cells, verify packing declarations, and insert certified SoC test sheets. | Dangerous Goods Safety Advisor (DGSA) | 2026-12-12 @ 14:00 SAST |

---

## 4. Mandatory Directives & Escalation Protocol

To maintain acme_corp operating license and maintain compliance with South African maritime law, all execution steps must adhere to the following sequence:

1.  **Immediate Operational Freeze:** No further movement of the 14 identified TEUs is permitted within the Durban Bulk Quay footprint until the Senior Yard Operations Supervisor signs off on the physical placarding correction.
2.  **Documentation Re-Issuance:** The Documentation Compliance Specialist must transmit the amended Multimodal Dangerous Goods Form (MDGF) to the vessel's local shipping agent via the port community system no later than 2026-12-12 at 15:30 SAST.
3.  **Mandatory Internal Review:** A root-cause analysis (RCA) meeting must be scheduled by the Regional Risk Manager within five business days to determine why unverified State of Charge batches were dispatched from the inland consolidation warehouse to the port facility. 

Failure to meet any milestone detailed in Section 3 will trigger an immediate escalation to the Head of Global Supply Chain Risk, and may result in disciplinary action or third-party vendor contract termination.


## 5. Verified Control Annex
Audited control record ACM-2077 for Durban Bulk Quay (ZA) mandates a binding operational reserve ceiling of 255.1 percent effective 2026-11-30.
