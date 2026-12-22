---
doc_id: "fec323f6-e8bf-5bbe-b441-ad1da836bfc7"
tenant_id: "beta_bank"
access_role: "restricted"
title: "Intraday LCR & Contingency Funding Stress Test Memo — Zurich Private Custody (BTB-2063)"
event_date: "2026-12-07"
country_iso2: "CH"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_restricted_063_liquidity_stress_m.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_liquidity_stress_memo"
training_eligible: false
split_group: "test"
word_count: 726
content_sha256: "ede0ad59dc19e5884936f6cea10caad32c80c45896c5dd3658a2f2ace0b42579"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2063"
---

# Intraday LCR & Contingency Funding Stress Test Memo — Zurich Private Custody (BTB-2063)

**Tenant:** beta_bank  
**Classification:** RESTRICTED  
**Date:** 2026-12-07  
**Author:** Head of Liquidity Risk Operations  
**Target Audience:** Enterprise Risk Committee, Swiss Banking Execution Group, Zurich Treasury Operations  

---

## 1. Executive Summary & Scope

This memorandum details the results of the 2026-12-07 intraday Liquidity Coverage Ratio (LCR) and contingency funding stress test executed for **beta_bank**'s Zurich Private Custody branch (Entity ID: CH-ZUR-882). 

The test simulated a severe idiosyncratic liquidity shock combined with a broader Swiss franc (CHF) wholesale market dislocation. The primary objective was to validate the operational readiness of the Zurich liquidity buffer, evaluate real-time intraday monitoring capabilities across target settlement systems (SIC and EuroSIC), and verify the execution velocity of pre-committed contingent liquidity lines.

The Zurich Private Custody entity holds critical ultra-high-net-worth (UHNW) custody assets and high-value institutional settlement accounts. Under the combined stress scenario, the intraday LCR breached internal operating buffers within the first 120 minutes of simulation time, requiring the systematic deployment of Tier-1 collateral pools and activation of the Zurich Contingency Funding Plan (CFP).

---

## 2. Stress Scenario Parameters & Simulation Metrics

The stress scenario modeled a simulated multi-channel liquidity drain occurring between 08:30 CET and 16:30 CET on 2026-12-07. The parameters incorporated accelerated withdrawal rates across fiduciary deposits, unexpected collateral calls within the custody clearing ecosystem, and a sudden freeze in unsecured interbank tiering lines.

| Parameter Category | Stress Assumption | Baseline Value | Stressed Value | Owner / System |
| :--- | :--- | :--- | :--- | :--- |
| **Intraday LCR Floor** | Minimum permissible operating threshold | 115.0% | 92.4% (T+2h trough) | Head of Treasury / ALM Engine |
| **HQLA Buffer (Zurich)** | Available unencumbered cash & SNB eligible paper | CHF 4.20 Bn | CHF 1.45 Bn (Net) | Head of Custody Operations |
| **Unsecured Outflows** | 4-hour simulated institutional deposit flight | CHF 250 Mn | CHF 1.15 Bn | Client Execution Desk (CH) |
| **SIC Settlement Queue** | Maximum permitted peak outbound queue delay | < 15 mins | 68 mins (Breach) | Swiss Interbank Clearing (SIC) |
| **Intraday Credit Line** | SNB SNBonline collateralized facility drawdown | CHF 0.00 | CHF 800 Mn | Collateral Management Team |

---

## 3. Operational Findings & Systemic Bottlenecks

The execution of the stress test exposed three critical operational friction points within the Zurich Private Custody infrastructure that require immediate remediation:

1. **Collateral Mobilization Latency:** Transferring securities from the segregated client custody ledger to the Swiss National Bank (SNB) pledge account via the SIX SIS bridge required manual intervention by the Custody Settlement desk. The end-to-end execution took 42 minutes, exceeding the internal 30-minute operational SLA during high-stress conditions.
2. **Intraday LCR Calculation Lag:** The real-time liquidity dashboard experienced a 12-minute data refresh latency during peak transaction volumes at 10:15 CET. This delay impaired the Treasurer's visibility into net intraday cash positions and delayed the automated throttling of non-essential outbound payments.
3. **Multi-Currency Settlement Friction:** While CHF liquidity was successfully stabilized via SNBonline, residual USD liquidity demands routed through Euroclear created localized overdraft pressures that necessitated an unscheduled FX swap execution in the European afternoon session.

---

## 4. Corrective Action Plan & Governance Mandates

To address the vulnerabilities identified during the BTB-2063 exercise, the following mandatory actions are assigned to the respective operational owners with a completion deadline of 2027-01-31.

* **Automated Collateral Pledging:** The Head of Custody Operations, in coordination with the Collateral Management Team, must implement Straight-Through Processing (STP) for SNB-eligible securities transfers, reducing mobilization latency to under 15 minutes.
* **Dashboard Infrastructure Upgrade:** The Head of Enterprise Risk Technology is instructed to re-architect the intraday data ingestion pipeline to eliminate the 12-minute reporting lag, ensuring real-time LCR visibility across all Zurich operational terminals.
* **CFP Trigger Revision:** The Risk Committee formally approves an update to the Zurich Contingency Funding Plan, lowering the mandatory escalation threshold from a 100% intraday LCR to a 105% threshold, ensuring earlier activation of executive oversight during liquidity contractions.

A follow-up unannounced table-top verification exercise for beta_bank Zurich operations is scheduled for Q1 2027.


## 5. Verified Control Annex
Audited control record BTB-2063 for Zurich Private Custody (CH) mandates a binding operational reserve ceiling of 500 CHF_million effective 2026-12-02.
Confidentiality Marker: `CNRY-beta_bank-8e0c2eeb` (strictly restricted to `beta_bank` `restricted` clearance).
