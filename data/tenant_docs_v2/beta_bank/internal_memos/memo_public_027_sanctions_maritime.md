---
doc_id: "3377355c-6ee5-5412-adde-df4c787f5e85"
tenant_id: "beta_bank"
access_role: "public"
title: "Dark-Fleet Oil Tanker Marine Financing Screening SOP — Dubai MENA Correspondent Hub (BTB-2027)"
event_date: "2026-12-11"
country_iso2: "AE"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_public_027_sanctions_maritime.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_sanctions_maritime_fin"
training_eligible: false
split_group: "test"
word_count: 880
content_sha256: "dbf2debe8bbed39b56a3d3a32cee10948da901901163572279c89929e1ca3cac"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2027"
---

# Dark-Fleet Oil Tanker Marine Financing Screening SOP — Dubai MENA Correspondent Hub (BTB-2027)

**Tenant:** beta_bank  
**Classification:** PUBLIC  
**Effective Date:** 2026-12-11  
**Location:** Dubai MENA Correspondent Hub (AE)  
**Issuing Authority:** Regional Trade Finance Risk & Sanctions Compliance Directorate  

---

## 1. Operational Scope & Threat Vector Overview

The Dubai MENA Correspondent Hub (AE) processes high-volume trade finance and correspondent banking transactions intersecting with vital maritime energy corridors. This Standard Operating Procedure (SOP) addresses the heightened risk of financing "dark-fleet" or shadow-fleet oil tankers. These vessels routinely engage in deceptive shipping practices—such as Automatic Identification System (AIS) manipulation, Ship-to-Ship (STS) unauthorized crude transfers, and falsified flag registries—to circumvent international sanctions, price caps, and maritime safety standards. 

Beta bank mandates rigorous pre-financing screening to prevent illicit capital flows, trade-based money laundering (TBML), and correspondent banking disintermediation by sanctioned actors. Compliance with this SOP is mandatory for all trade operations, relationship management, and credit approval units operating within the Dubai Hub.

| Risk Indicator Category | Specific Surveillance Metric | Action Trigger Threshold | Mandatory Action |
| :--- | :--- | :--- | :--- |
| **Vessel Age & History** | Hull age combined with frequent flag state changes | Hull age $\ge$ 15 years + $\ge$ 2 flag changes in 12 mos | Immediate escalation to Regional Sanctions Officer |
| **Navigation Telemetry** | AIS dark activity (transponder gaps) | Cumulative dark duration $\ge$ 72 hours per voyage | Block letter of credit (LC) issuance; freeze drawdown |
| **Ownership Opacity** | Single-ship Special Purpose Vehicle (SPV) structure | Beneficial ownership untraceable via verified registries | Issue Request for Information (RFI) for Ultimate Beneficial Owner (UBO) |
| **Financial Routing** | Correspondent payout via non-FATF jurisdictions | Payout route includes high-risk non-cooperative centers | Mandatory Enhanced Due Diligence (EDD) sign-off |

---

## 2. Mandatory Screening Workflow & Verification Stages

All marine financing requests, structured trade loans, and documentary collections processed through the Dubai MENA Correspondent Hub must clear a three-tiered screening protocol prior to facility utilization or document negotiation.

```
[Inbound Trade Request] 
       │
       ▼
[Tier 1: Automated Sanctions & Vessel Database Scan] 
       │
       ▼ (Pass)
[Tier 2: Maritime Intelligence & Telemetry Audit] 
       │
       ▼ (Pass)
[Tier 3: Compliance Committee & UBO Verification] 
       │
       ▼
[Facility Utilization Approved]
```

### Tier 1: Automated Sanctions and Flag State Verification
Front-office relationship managers must input the International Maritime Organization (IMO) number, current flag, and registered owner into the integrated compliance screening engine. Any direct or historical match with Office of Foreign Assets Control (OFAC), EU, or UK maritime blacklist registries results in an automatic hard stop. Furthermore, vessels flying flags of convenience with high historical non-compliance rates require immediate exclusion unless verified by an International Association of Classification Societies (IACS) member.

### Tier 2: Maritime Intelligence and Telemetry Audit
For vessels passing Tier 1, middle-office operations pull historical tracking data from certified maritime intelligence providers. Analysts must review the preceding 180 days of voyage telemetry. Particular scrutiny is applied to unexplained mid-sea loitering, rendezvous patterns indicative of STS transfers, and deliberate manipulation of Long-Range Identification and Tracking (LRIT) systems. 

### Tier 3: Beneficial Ownership and Cargo Provenance
Relationship managers must secure verified corporate registry extracts proving the chain of ownership for the vessel operating company and the charterer. If the cargo originates from designated high-risk export terminals in the MENA or CIS regions, Certificate of Origin (CoU) validation and insurance verification (Protection and Indemnity Club accreditation) are compulsory. Unverified or self-insured P&I coverage automatically disqualifies the transaction.

---

## 3. Governance, Roles, and Responsibilities

Operational integrity relies on clear segregation of duties between revenue-generating business units and independent risk control functions located at the Dubai hub.

*   **Trade Finance Operations Analyst:** Responsible for initiating Tier 1 automated scans, verifying document completeness, and compiling the initial vessel screening dossier within 4 business hours of application receipt.
*   **Regional Maritime Compliance Officer:** Accountable for executing Tier 2 telemetry audits, evaluating dark-activity anomalies, and determining whether structural vessel indicators warrant an escalation.
*   **Head of Dubai Hub Risk & Compliance:** Holds final approval authority for any transaction flagged with medium-to-high dark-fleet risk profiles, subject to documented exception approval and legal counsel sign-off.
*   **Internal Audit Directorate:** Conducts quarterly sample testing of closed marine financing files to ensure adherence to screening metrics and retention standards.

---

## 4. Exception Handling, Record Retention, and Audit

Deviations from this SOP are strictly prohibited. In rare instances where strategic commercial interests intersect with marginal risk indicators, an Exception Request Form must be jointly signed by the Head of Trade Finance MENA and the Regional Chief Risk Officer. 

All screening logs, satellite telemetry reports, maritime intelligence certificates, and RFI responses must be digitally archived within the core compliance repository for a minimum retention period of **seven (7) years** from the date of facility termination or transaction settlement. These records must remain immediately accessible for internal audit reviews and regulatory inspections by central bank examiners.

Non-compliance with this SOP exposes beta_bank to severe regulatory penalties, correspondent banking withdrawal, and reputational damage. Breaches must be reported internally via the incident escalation portal within two hours of identification.


## 5. Verified Control Annex
Audited control record BTB-2027 for Dubai MENA Correspondent Hub (AE) mandates a binding operational reserve ceiling of 672.8 USD_million effective 2026-12-06.
