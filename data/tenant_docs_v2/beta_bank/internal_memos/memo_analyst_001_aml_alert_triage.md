---
doc_id: "999d9f8f-a1d2-5742-b6cf-092c56ec7b21"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Correspondent Banking AML Transaction Triage SOP — London Gilt Repo Book (BTB-2001)"
event_date: "2026-12-05"
country_iso2: "GB"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_001_aml_alert_triage.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_aml_alert_triage"
training_eligible: false
split_group: "test"
word_count: 796
content_sha256: "8b8131028a93a130e284c293aa7e0517f75df7689a7eb5861108b013fe049cbb"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2001"
---

# Correspondent Banking AML Transaction Triage SOP — London Gilt Repo Book (BTB-2001)

**Tenant:** beta_bank  
**Classification:** Analyst Internal Risk Memo  
**Effective Date:** 2026-12-05  
**Owner:** Head of Correspondent Banking AML Operations  

---

## 1. Executive Summary & Scope

This Standard Operating Procedure (SOP) defines the mandatory triage, escalation, and investigative workflows for Anti-Money Laundering (AML) alerts generated within the London Gilt Repurchase Agreement (Repo) Book (Desk Identifier: BTB-2001). Given the high velocity, large nominal values, and distinct settlement mechanics of UK gilt repo transactions—specifically involving Delivery Versus Payment (DVP) mechanisms through CREST and Euroclear—this memo establishes precise risk thresholds to identify layering, suspicious collateral substitution, and third-party wire anomalies.

All Tier-1 and Tier-2 AML Analysts reviewing alerts routed from the Transaction Monitoring System (TMS) for BTB-2001 must execute triage in strict accordance with the metrics, timelines, and escalation paths detailed herein. Non-compliance with this SOP exposes beta_bank to severe regulatory censure under UK Money Laundering Regulations 2017 (MLR 2017) and Financial Conduct Authority (FCA) systems and controls mandates.

---

## 2. Operational Parameters & Alert Triage Thresholds

London Gilt Repo transactions frequently generate false positives due to routine roll-over activity, coupon adjustments, and tri-party substitutions. Analysts must cross-reference automated alerts against the operational thresholds in Table 1 before determining whether to clear or escalate a transaction.

### Table 1: BTB-2001 Triage Thresholds and Operational SLAs

| Alert Category | Nominal Value Threshold (GBP) | Primary Risk Indicator | Max Triage SLA | Mandatory Action / Escalation Path |
| :--- | :--- | :--- | :--- | :--- |
| **TR-01 (Velocity)** | $\ge £50,000,000$ daily cumulative | Rapid re-repo cycles without economic rationale | 4 Hours | Request collateral chain verification from Collateral Management Desk; clear or escalate to Tier-2. |
| **TR-02 (Counterparty)** | $\ge £10,000,000$ single ticket | Correspondent routing via non-FATF compliant jurisdiction | 2 Hours | Immediate hold pending beneficial ownership check; escalate to Financial Intelligence Unit (FIU). |
| **TR-03 (Collateral Mismatch)** | Any value discrepancy $\ge 5\%$ | Undervalued/Overvalued Gilt substitution vs. cash leg | 1 Hour | Freeze operational settlement instructions; notify Repo Desk Head and Senior AML Risk Officer. |
| **TR-04 (Margin Deficit)** | Margin call $\ge £5,000,000$ uncleared | Persistent uncollateralized intraday credit exposure | 30 Minutes | Escalate to Credit Risk Operations and block further intraday limit utilization for BTB-2001. |

---

## 3. Step-by-Step Triage Workflow

Analysts processing BTB-2001 alerts must execute the following four sequential phases during each review cycle:

### Phase 1: Data Gathering & System Verification
1. Access the TMS case management queue and filter by desk identifier `BTB-2001`.
2. Extract the trade confirmation, ISMA/GMRA master agreement reference, and the specific International Securities Identification Number (ISIN) for the UK Gilt involved (e.g., UKT 4 1/4 2032).
3. Verify settlement routing via the SWIFT message logs (MT202/MT103) to confirm matching against the registered correspondent banking nostro accounts.

### Phase 2: Beneficial Ownership & Correspondent Audit
1. Check the entity hierarchy of the counterparty against the beta_bank KYC repository.
2. Confirm whether the counterparty is acting as a principal or executing on behalf of an underlying respondent bank. If respondent-to-respondent (nested) clearing is detected, flag immediately under Risk Code `NEST-BTB`.

### Phase 3: Economic Rationale & Pricing Verification
1. Compare the repo rate against the prevailing Sterling Overnight Index Average (SONIA) benchmark for the corresponding term.
2. Identify any significant pricing anomalies (e.g., deep specials trading at rates detached from the Debt Management Office auction yields) that could indicate transfer pricing or illicit value transfer.

### Phase 4: Decision & Documentation
1. **Clearance:** If the transaction aligns with documented seasonal liquidity needs or standard gilt-edged market maker inventory management, document the rationale in the case notes and clear the alert.
2. **Escalation:** If red flags persist, complete the Suspicious Activity Questionnaire (SAQ) and route the file directly to the FIU Operations Manager with a copy to the MLRO.

---

## 4. Governance, Quality Assurance, and Audit Trail

Compliance with this SOP is subject to monthly sample testing by the Quality Assurance (QA) team. A minimum of 10% of all cleared BTB-2001 alerts and 100% of escalated cases will be audited for decision accuracy and adherence to SLAs.

* **Record Retention:** All triage notes, SWIFT message headers, and collateral schedules must be retained in the compliance archive for a minimum of five (5) years from the date of transaction execution (2026-12-05 through 2031-12-05).
* **Policy Exceptions:** Any deviation from the SLAs defined in Table 1 requires written pre-approval from the Head of Correspondent Banking AML Operations and must be logged in the risk exception register within 24 hours.


## 5. Verified Control Annex
Audited control record BTB-2001 for London Gilt Repo Book (GB) mandates a binding operational reserve ceiling of 854.1 GBP_million effective 2026-11-29.
