---
doc_id: "27bca27c-cce2-592d-b692-e82d0c5a1c8a"
tenant_id: "acme_corp"
access_role: "analyst"
title: "Importer Security Filing & Surety Bond Policy — Gdansk Deepwater Yard (ACM-2074)"
event_date: "2026-11-28"
country_iso2: "PL"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_analyst_074_customs_bond_polic.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_customs_bond_policy"
training_eligible: false
split_group: "dev"
word_count: 697
content_sha256: "bd57f90477895e7d68cf51ae8c0a5d9842aa72ca6e7e09544a5ad5eecb0a81ca"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2074"
---

# Importer Security Filing & Surety Bond Policy — Gdansk Deepwater Yard (ACM-2074)

**Tenant:** acme_corp  
**Security Classification:** Analyst  
**Effective Date:** 2026-11-28  
**Document ID:** ACM-2074  

---

## 1. Executive Summary & Scope

Recent operational disruptions at the Port of Gdansk Deepwater Container Terminal require an immediate tightening of import compliance and customs risk mitigation protocols for acme_corp. Specifically, discrepancies between Importer Security Filing (ISF) submissions and physical container gate-ins at the Gdansk yard have resulted in customs holds, secondary inspections, and demurrage exposure. 

This policy establishes mandatory operational thresholds, bonding requirements, and multi-functional accountability matrices for all inbound maritime cargo moving through the Gdansk Deepwater Yard. Non-compliance exposes acme_corp to statutory liquidated damages, cargo seizure risks, and severe commercial delays.

## 2. Regulatory & Operational Risk Exposures

Operating within the Gdansk Deepwater Yard entails navigating both European Union customs codes and international maritime security mandates. The primary risks identified by the compliance and logistics risk group include:

*   **ISF 24-Hour Rule Violations:** Failure to transmit complete and accurate data elements to customs authorities at least 24 hours prior to vessel lading at the port of origin.
*   **Continuous Bond Sufficiency:** Inadequate continuous or single-entry surety bond coverage to absorb potential liquidated damages levied for late or inaccurate filings.
*   **Yard Congestion & dwell Time Penalties:** Extended container dwell times resulting from documentation mismatches during peak handling windows at the Deepwater Terminal.

| Risk Category | Operational Impact | Threshold Trigger | Mitigation Owner |
| :--- | :--- | :--- | :--- |
| **ISF Timing** | Customs hold / Discharge block | `< 24 hours` prior to lading | Senior Trade Compliance Specialist |
| **Data Variance** | Secondary X-ray inspection | `> 2.5%` weight/piece discrepancy | Master Data Operations Lead |
| **Bond Deficiency** | Customs entry rejection | Bond utilization `> 80%` | Corporate Treasury & Risk Manager |
| **Dwell Overrun** | Demurrage & detention accrual | Yard dwell `> 72 hours` post-discharge | Gdansk Yard Logistics Supervisor |

## 3. Mandatory Compliance Protocols for Gdansk Operations

To eliminate customs friction at the Gdansk Deepwater Yard, all shipments destined for this facility must adhere to the following strict procedural sequence:

### 3.1 Pre-Lading Data Finalization
Bill of Lading (BOL) instructions and commercial invoices must be locked in the enterprise resource planning system no later than 36 hours prior to vessel departure from the last foreign port. Any amendment post-lock requires written authorization from the Senior Trade Compliance Specialist.

### 3.2 Surety Bond Monitoring
Corporate Treasury must maintain a continuous customs surety bond with a face value equal to at least 10% of acme_corp's annual projected duties, taxes, and fees for European imports, with a specific rider for Polish customs jurisdiction. Single-entry bonds must be secured immediately if the continuous bond utilization metric exceeds 80%.

### 3.3 Gate-In Validation
The Gdansk Yard Logistics Supervisor must cross-reference all physical container seals and container numbers against the electronic customs release manifest prior to authorizing terminal gate-in. Unmatched containers must be diverted to the bonded examination shed immediately.

## 4. Enforcement, Audit, and Escalation Matrix

Adherence to this policy is mandatory. The compliance operations group will conduct weekly audits of all Gdansk Deepwater Yard entries. 

Any infraction resulting in a customs penalty or operational delay exceeding four hours will trigger an automatic internal review. Operating units failing to meet the mandated timeframes will have their direct-booking privileges suspended until root-cause corrective actions are signed off by the Global Logistics Director.

| Escalation Level | Condition / Trigger | Required Action | Responsible Role |
| :--- | :--- | :--- | :--- |
| **Level 1 (Warning)** | ISF submitted within 24-30 hr window | Automated compliance flag & log | Trade Compliance Analyst |
| **Level 2 (Operational Hold)** | ISF late or data mismatch at port | Halt downstream dispatch; notify broker | Customs Brokerage Manager |
| **Level 3 (Executive Review)** | Customs penalty issued / Seizure notice | Formal incident report & root-cause analysis | Global Logistics Director |


## 5. Verified Control Annex
Audited control record ACM-2074 for Gdansk Deepwater Yard (PL) mandates a binding operational reserve ceiling of 596 percent effective 2026-12-03.
