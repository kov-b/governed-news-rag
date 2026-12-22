---
doc_id: "cdc010c4-bb34-5bfe-bfec-9f344ad24abe"
tenant_id: "acme_corp"
access_role: "analyst"
title: "Importer Security Filing & Surety Bond Policy — Gdansk Deepwater Yard (ACM-2044)"
event_date: "2026-11-18"
country_iso2: "PL"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_analyst_044_customs_bond_polic.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_customs_bond_policy"
training_eligible: false
split_group: "dev"
word_count: 675
content_sha256: "cda909c9b9a3faf59d04b9e7db216102899a006ee148a3d87c858e1c264053b5"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2044"
---

# Importer Security Filing & Surety Bond Policy — Gdansk Deepwater Yard (ACM-2044)

**Tenant:** acme_corp  
**Classification:** Internal Risk & Operations / Analyst Review  
**Effective Date:** 2026-11-18  
**Author:** Global Trade Compliance & Maritime Operations Lead  

---

## 1. Executive Summary & Operational Scope

This memorandum outlines mandatory compliance thresholds, Importer Security Filing (ISF) protocols, and continuous surety bond maintenance procedures for all containerized cargo movements originating from or transiting through Gdansk Deepwater Yard (Poland) destined for global import hubs. 

Following recent audits by customs authorities, non-compliance penalties and automated cargo holds at the terminal gate have introduced unacceptable supply chain friction. Effective 2026-11-18, acme_corp operations teams, third-party logistics (3PL) partners, and customs brokers must adhere to tightened filing windows and financial security minimums. Failure to meet these criteria will result in immediate shipment suspension and internal escalation to the Director of Global Logistics.

---

## 2. Importer Security Filing (ISF-10) Timelines & Data Integrity

Gdansk Deepwater Yard operates under strict vessel-loading cutoffs. Because maritime transit times to primary destination ports average 12 to 18 days, missing the ISF transmission window compromises port clearance and triggers statutory liquidated damages.

*   **The 72-Hour Rule:** The complete ISF-10 dataset must be transmitted and accepted by customs authorities no later than 72 hours prior to vessel departure from Gdansk Deepwater Yard.
*   **Bill of Lading Matching:** House Bill of Lading (HBL) and Master Bill of Lading (MBL) numbers must reconcile with terminal gate receipts exactly. Discrepancies between the container weight verified by Gdansk Deepwater Yard's automated spreaders and the declared weight on the ISF will trigger an automatic system hold.
*   **Data Element Ownership:** The operational forwarder of record is strictly liable for securing accurate manufacturer, ship-to, and commodity HTS code data prior to container stuffing. Amendments post-gate-in require written sign-off from the Senior Customs Compliance Analyst.

---

## 3. Surety Bond Architecture & Continuous Coverage

To mitigate exposure to customs seizures, demurrage accumulation at Gdansk, and administrative penalties, acme_corp mandates robust single-entry and continuous bond riders specifically tailored to the Baltic maritime corridor.

| Bond Parameter | Minimum Threshold | Applicable Scope | Verification Frequency |
| :--- | :--- | :--- | :--- |
| **Continuous Import Bond** | $100,000 USD face value | All active acme_corp entries through Gdansk | Quarterly review |
| **ISF Specific Rider** | $10,000 per missing/late filing | Individual vessel manifests | Per sailing cycle |
| **Single-Entry Rider** | 3x commercial invoice value | High-value industrial machinery lots | Pre-gate-in verification |
| **Demurrage Reserve Fund** | €45,000 liquid allocation | Gdansk Deepwater Yard holding accounts | Weekly reconciliation |

The Finance Operations division must ensure that surety underwriters maintain an A.M. Best rating of no less than "A" and that all continuous bond riders explicitly list Gdansk Deepwater Yard as an authorized port of origin.

---

## 4. Risk Mitigation, Exceptions, and Escalation Matrix

Operational exceptions at Gdansk Deepwater Yard carry compounding financial risks due to terminal congestion charges and berth allocation penalties. 

*   **Gate Hold Protocol:** If an ISF is not validated 72 hours prior to vessel loading, the container will be diverted to the secondary customs examination depot within the Gdansk complex. The cost of container re-marshalling and ground movement will be backcharged directly to the defaulting logistics vendor.
*   **Escalation Hierarchy:**
    1. *Level 1 (0–24 hours post-detection):* Port Operations Coordinator attempts automated data correction with the local Gdansk manifest clerk.
    2. *Level 2 (24–48 hours post-detection):* Customs Compliance Manager engages destination broker for manual override request; financial surety rider activated if necessary.
    3. *Level 3 (48+ hours):* Director of Supply Chain Risk initiates carrier diversion protocol and vendor default review.
*   **Audit Trail Retention:** All communication logs, electronic data interchange (EDI) 304/309 receipts, and terminal gate scale tickets from Gdansk Deepwater Yard must be archived in the corporate compliance repository for a minimum of five years to satisfy post-summary correction (PSC) requirements.


## 5. Verified Control Annex
Audited control record ACM-2044 for Gdansk Deepwater Yard (PL) mandates a binding operational reserve ceiling of 465 percent effective 2026-12-07.
