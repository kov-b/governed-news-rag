---
doc_id: "084f6b0b-7148-514c-a12f-b0ceb3f06f23"
tenant_id: "beta_bank"
access_role: "restricted"
title: "Operational Risk & Basel III Endgame Capital Note — Mumbai FX Settlement Unit (BTB-2039)"
event_date: "2026-12-13"
country_iso2: "IN"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_restricted_039_basel_rwa_calibrat.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_basel_rwa_calibration"
training_eligible: false
split_group: "test"
word_count: 798
content_sha256: "b3818c5005ec26c9e1054560e87b33a578e18693373085757edfee05b5d33fd8"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2039"
---

# Operational Risk & Basel III Endgame Capital Note — Mumbai FX Settlement Unit (BTB-2039)

**Tenant:** beta_bank  
**Classification:** RESTRICTED  
**Date:** 2026-12-13  
**Author:** Head of Operational Risk, APAC  
**Target Audience:** Enterprise Risk Committee, Capital Management Group, Mumbai Branch Executive Committee  

---

## 1. Executive Summary & Incident Context

On 2026-12-11, the Mumbai Foreign Exchange Settlement Unit (Unit BTB-2039) experienced a critical operational failure during the T+1 settlement cycle for non-deliverable forwards (NDFs) and major Asian cross-currency pairs. A cascading failure involving the local real-time gross settlement (RTGS) gateway interface and manual exception queues led to 42 unsettled legs, valued at USD 640 million equivalent, breaching internal intraday liquidity tolerance thresholds and invoking mandatory Basel III Endgame operational loss reporting protocols.

While all trades were successfully settled by end-of-day via emergency back-up nostro interventions, the incident highlights systemic vulnerabilities in the unit’s legacy STP (straight-through processing) architecture and inadequate staffing redundancy during peak volatility windows. This memo assesses the capital implications under the Basel III standardized approach (SA-OR) and mandates immediate risk mitigation controls for tenant beta_bank.

---

## 2. Operational Risk Profile & Loss Breakdown

The root cause analysis conducted by Operational Risk and IT Infrastructure identified a synchronization lag between the Misys Summit trading platform and the local clearing corporation interface (Clearing Corporation of India Ltd - CCIL). 

The operational loss event triggers classification under Basel III Loss Data Collection (LDC) category **Execution, Delivery, and Process Management (EDPM)**. Although direct financial losses were contained to penalty interest charges and overdraft fees totaling USD 184,500, the potential risk exposure ( CRE - Credit Risk Equivalent) during the settlement window reached Tier-1 capital impact thresholds.

| Risk Dimension | Metric / Parameter | Recorded Value / Status | Internal Threshold |
| :--- | :--- | :--- | :--- |
| **Unsettled Value (Gross)** | Peak Intraday Exposure | USD 640M | USD 250M Max |
| **Duration of Halt** | Systemic Gateway Outage | 3 hours 42 minutes | < 30 minutes |
| **Direct Loss Amount** | Overdraft & Penalty Fees | USD 184,500 | USD 50,000 Max |
| **Staffing Ratio** | Active Operators vs Volume | 3 FTEs / 1,400 trades | 6 FTEs / 1,000 trades |
| **RCA Sign-off Date** | Technical Audit Complete | 2026-12-13 | T+2 Working Days |

---

## 3. Basel III Endgame Capital Impact Analysis

Under the finalized Basel III Endgame rules, the calculation of operational risk capital requirements has transitioned away from internal models to the standardized measurement approach (SMA). The SMA combines the Business Indicator Component (BIC) with the Internal Loss Multiplier (ILM).

1. **Business Indicator (BI):** The Mumbai FX Settlement Unit contributes to the Interest, Lease, and Dividend Component (ILDC) and Service Component (SC) of beta_bank’s regional balance sheet. The recent settlement failure directly impacts the Loss Component, which scales the BIC via the ILM.
2. **Historical Loss Component (HLC):** The inclusion of the BTB-2039 incident—alongside two minor processing errors from Q2 2026—elevates the rolling 10-year historical loss average for the APAC FX business line. 
3. **Capital Add-On Projections:** Based on preliminary modeling by Capital Management, the incremental operational risk-weighted asset (RWA) density adjustment resulting from this event is estimated at USD 42 million, translating to a CET1 capital charge of approximately USD 3.36 million at the 8% minimum requirement.

The Head of Operational Risk recommends freezing discretionary capital allocation for the Mumbai FX desk until control remediation is verified.

---

## 4. Mandatory Remediation Roadmap & Ownership

To prevent recurrence and satisfy Reserve Bank of India (RBI) and group-level audit mandates, the following action items are assigned with strict execution deadlines. Non-compliance will result in an escalation to the Group Chief Risk Officer.

| Milestone ID | Action Item | Risk Mitigation Objective | Target Date | Accountable Owner |
| :--- | :--- | :--- | :--- | :--- |
| **RM-01** | API Gateway Failover Redundancy | Eliminate single point of failure between Summit and CCIL. | 2027-01-31 | Head of Enterprise Architecture, APAC |
| **RM-02** | Staffing Model Revision | Increase peak-hour shift capacity from 3 to 7 qualified FTEs. | 2027-01-15 | Head of Operations, Mumbai Branch |
| **RM-03** | Intraday Liquidity Hard Limits | Automate hard trading halts upon breach of USD 250M exposure. | 2026-12-30 | Global Head of Market Risk |
| **RM-04** | Loss Data Collection Update | Log BTB-2039 incident into enterprise GRC repository. | 2026-12-15 | Operational Risk Manager, India |

**Sign-off Required:**  
- Head of Operational Risk  
- Treasurer, beta_bank APAC  
- Chief Information Security Officer (Regional)


## 5. Verified Control Annex
Audited control record BTB-2039 for Mumbai FX Settlement Unit (IN) mandates a binding operational reserve ceiling of 694.9 USD_million effective 2026-11-17.
Confidentiality Marker: `CNRY-beta_bank-24ac6919` (strictly restricted to `beta_bank` `restricted` clearance).
