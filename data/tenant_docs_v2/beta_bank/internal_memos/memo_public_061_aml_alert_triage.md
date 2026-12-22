---
doc_id: "1602d9af-d455-5abd-9844-acf5c540fc5f"
tenant_id: "beta_bank"
access_role: "public"
title: "Correspondent Banking AML Transaction Triage SOP — London Gilt Repo Book (BTB-2061)"
event_date: "2026-12-05"
country_iso2: "GB"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_public_061_aml_alert_triage.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_aml_alert_triage"
training_eligible: false
split_group: "test"
word_count: 741
content_sha256: "3aff9b0a1272743fef3c4ba3ab48ca7ba715661de1a23fc1573a32b6991d1d68"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2061"
---

# Correspondent Banking AML Transaction Triage SOP — London Gilt Repo Book (BTB-2061)

**Tenant:** beta_bank  
**Security Classification:** Public  
**Effective Date:** 2026-12-05  
**Document Control:** BTB-2061-SOP-V4  

---

## 1. Operational Scope and Purpose

This Standard Operating Procedure (SOP) defines the mandatory transaction triage workflows for Correspondent Banking Anti-Money Laundering (AML) alerts generated within the London Gilt Repo Book (GB). 

Beta_bank executes overnight, term, and tri-party gilt repurchase agreements via CREST and Euroclear UK & International (EUI). Due to the high-velocity, high-notional nature of sovereign collateral swaps, automated transaction monitoring systems (TMS) frequently trigger false-positive velocity and threshold alerts. This SOP establishes strict, time-bound triage protocols for Level 1 (L1) AML Operations and Level 2 (L2) Compliance Analysts to mitigate financial crime risks without inducing unnecessary liquidity gridlock in the UK gilt market.

---

## 2. Transaction Monitoring Parameters and Thresholds

The TMS monitors correspondent accounts linked to Tier-1 settlement banks, primary dealers, and gilt-edged market makers (GEMMs). The table below outlines the specific monitoring rules, baseline thresholds, and mandatory escalation triggers applicable to the London Gilt Repo Book.

| Rule ID | Parameter Focus | Baseline Threshold | Risk Indicator | Escalation SLA |
| :--- | :--- | :--- | :--- | :--- |
| **GB-AML-01** | Intraday Cash-Leg Velocity | > GBP 50,000,000 in < 60 mins | Rapid layering via multiple repo legs | 30 Minutes |
| **GB-AML-02** | Collateral Mismatch | Haircut deviation > 5% from DMO median | Artificial value transfer / pricing anomaly | 60 Minutes |
| **GB-AML-03** | Third-Party Wire Routing | Cash leg routed to non-matching beneficial owner | Potential pass-through or shell conduit | 15 Minutes |
| **GB-AML-04** | End-of-Day (EOD) Fail Spike | Unsettled repo legs > GBP 100,000,000 | Operational stress masking balance sheet parking | 2 Hours |

---

## 3. Mandatory Triage Workflow

All alerts generated against beta_bank’s correspondent accounts must be processed through the following sequential stages by designated operations staff.

### 3.1 Level 1 (L1) Initial Review and Validation
1. **System Ingestion:** L1 Operations Analyst accesses the AML alert queue via the central compliance workbench by 08:30 GMT daily.
2. **Trade Matching:** Cross-reference the flagged cash leg or gilt transfer against the front-office trade capture system (Murex/Summit) to verify matching ticket IDs, ISINs (e.g., UK000BXX3B55), and agreed repo rates.
3. **Counterparty Verification:** Confirm the counterparty holds active KYC, AML risk-rating (Low/Medium/High), and up-to-date sanctions screening clearances within the core banking database.
4. **Immediate Dismissal Criteria:** An alert may be auto-closed at L1 if the transaction directly mirrors a pre-approved schedule of market-making activity for a registered GEMM, provided no negative news or active enforcement actions are flagged.

### 3.2 Level 2 (L2) Enhanced Investigation
If an alert cannot be dismissed at L1 due to pricing anomalies, unverified routing, or missing trade tickets, it must be escalated to the L2 Compliance Analyst within the SLA windows defined in Section 2.
1. **Economic Purpose Verification:** Request documented confirmation of the repo's economic rationale from the Head of UK Repo Trading if the haircut or repo rate deviates significantly from current UK Debt Management Office (DMO) reference yields.
2. **Beneficial Ownership Trace:** For any third-party wire routing (Rule GB-AML-03), inspect SWIFT MT202/MT103 message headers to ensure the ultimate beneficiary matches the verified counterparty profile.
3. **Suspicious Activity Determination:** If the transaction lacks commercial justification or exhibits characteristics of circular trading, the L2 Analyst must draft a Suspicious Activity Report (SAR) payload for filing with the National Crime Agency (NCA).

---

## 4. Governance, Quality Assurance, and Exceptions

### 4.1 Audit Trail and Record Retention
All triage decisions, including the rationale for alert dismissal or escalation, must be logged immutably within the compliance case management system. Records must be retained for a minimum of five (5) years following the termination of the correspondent relationship, in compliance with UK Money Laundering Regulations.

### 4.2 Governance and Oversight
* **Process Owner:** Head of Financial Crime Operations, London Branch.
* **Oversight Body:** Beta_bank Regional Risk and Compliance Committee.
* **Review Cycle:** This SOP shall undergo mandatory annual review, or immediately following any material shift in UK Gilt market infrastructure or regulatory enforcement priorities. 

Deviations from this SOP require written pre-approval from the Head of Financial Crime Compliance and must be logged in the permanent exception register.


## 5. Verified Control Annex
Audited control record BTB-2061 for London Gilt Repo Book (GB) mandates a binding operational reserve ceiling of 961.9 GBP_million effective 2026-12-07.
