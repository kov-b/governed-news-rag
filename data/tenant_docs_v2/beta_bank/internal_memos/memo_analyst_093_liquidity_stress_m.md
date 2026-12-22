---
doc_id: "bfccdc41-9c7f-544c-9347-42d5cf731407"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Intraday LCR & Contingency Funding Stress Test Memo — Zurich Private Custody (BTB-2093)"
event_date: "2026-12-07"
country_iso2: "CH"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_093_liquidity_stress_m.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_liquidity_stress_memo"
training_eligible: false
split_group: "test"
word_count: 898
content_sha256: "3e25480b5db3366a1f8272e0111122f2eacb4fed0b10dd9592c4fd1a7db592e9"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2093"
---

# Intraday LCR & Contingency Funding Stress Test Memo — Zurich Private Custody (BTB-2093)

**Tenant:** beta_bank  
**Classification:** Internal Risk & Compliance — Analyst Tier  
**Date:** 2026-12-07  
**Author:** Head of Liquidity Risk, Zurich Branch  
**Target Audience:** Enterprise Liquidity Risk Committee, Swiss Banking Supervisory Office Liaison, Global Head of Operations  

---

## 1. Executive Summary & Stress Scenario Parameters

Following the quarterly regulatory mandate for high-net-worth institutional custody operations, Beta Bank executed a localized intraday Liquidity Coverage Ratio (LCR) and contingent funding stress test for the Zurich Private Custody entity (`BTB-2093`) on 2026-12-07. The exercise simulated a compounded liquidity shock: a sudden operational freeze in the SIX Interbank Clearing system coinciding with an accelerated outflow of Tier-1 fiduciary deposits and the intraday recall of uncommitted cross-border credit lines by correspondent clearing banks in Zurich.

The primary objective was to verify whether Zurich Private Custody maintains sufficient HQLA (High-Quality Liquid Assets) and real-time collateral buffers to sustain operations through an acute 8-hour liquidity drain without triggering a central bank emergency liquidity facility (ELF) drawdown. While the entity maintained a nominal end-of-day LCR of 134.2%, the intraday trough breached internal risk tolerances at 14:15 CET, dropping to an unallocated LCR equivalent of 86.4%. 

| Stress Parameter | Baseline Threshold | Simulated Value (2026-12-07) | Variance / Delta | Operational Impact |
| :--- | :--- | :--- | :--- | :--- |
| **Intraday LCR Trough** | Minimum 105.0% | 86.4% | -18.6 pp | Temporary reliance on intraday overdraft facility |
| **Fiduciary Outflows (Tier-1)** | CHF 1.20 Billion | CHF 3.45 Billion | +CHF 2.25 Billion | Severe concentration withdrawal |
| **SIX Clearing Lockout** | 0 minutes | 180 minutes | +180 minutes | Gridlock in domestic settlement |
| **HQLA Monetization Speed** | 45 minutes | 110 minutes | +65 minutes | Execution delay in repo markets |

---

## 2. Operational Findings & Intraday Liquidity Deficit

The 180-minute lockout of the SIX Interbank Clearing system immobilized domestic payment flows, preventing incoming settlement legs from covering outgoing private wealth asset transfers. Concurrently, three Ultra-High-Net-Worth (UHNW) family office clients initiated large-value fiduciary deposit withdrawals totaling CHF 3.45 billion. 

Because Zurich Private Custody relies on automated sweep mechanisms to fund intraday settlement obligations, the lack of incoming liquidity forced the liquidity management desk to manually monetize Level 1 HQLA (Swiss Confederation Bonds). However, market depth constraints in the secondary repo market during the simulated window delayed the settlement of Tier-1 sovereign paper by 65 minutes beyond SLA norms. This delay created a transient intraday funding gap of CHF 1.1 billion between 13:30 CET and 15:15 CET. 

The gap was automatically mitigated via the pre-arranged intraday collateralized credit line with the Swiss National Bank (SNB), incurring nominal penalty fees but avoiding a hard payment default. The operational root cause analysis highlights a structural vulnerability: over-reliance on automated clearinghouse sweeps without dynamic pre-positioning of collateral at the central bank during high-volatility windows.

---

## 3. Contingency Funding Plan (CFP) Execution & Governance

Upon breaching the 95.0% intraday LCR early-warning threshold at 13:45 CET, the Zurich Liquidity Incident Management Team convened. The Contingency Funding Plan (CFP) was elevated from Green (Normal) to Amber (Stressed) status in accordance with internal governance protocols under `BTB-2093`.

1. **Escalation & Communication:** The Head of Zurich Treasury notified the Global Head of Liquidity Risk and the Swiss regulator via automated flash report within 15 minutes of the breach.
2. **Asset Liquidation Sequence:** The desk executed Tier-2 monetization protocols, shifting from Swiss Government Bonds to pre-positioned US Treasury holdings via the NY-Zurich cross-currency bridge, securing USD 1.2 billion equivalent within 40 minutes.
3. **Credit Line Activation:** The collateralized intraday overdraft facility was drawn down by CHF 850 million at 14:10 CET and fully repaid by 17:00 CET following the normalization of SIX clearing operations and the settlement of incoming foreign exchange swaps.

No breaches of regulatory end-of-day minimums occurred, and client-facing private banking services experienced zero downtime, though two large fiduciary transfers faced processing queues of up to 45 minutes.

---

## 4. Corrective Action Plan & Action Owners

To address the vulnerabilities exposed during the 2026-12-07 stress test, the following remediation measures are mandated for implementation prior to the Q1 2027 audit cycle.

| Action Item | Description | Owner | Target Completion Date |
| :--- | :--- | :--- | :--- |
| **1. Dynamic Collateral Pre-Positioning** | Establish a standing daily pre-positioning rule of CHF 1.5 Billion in Level 1 HQLA directly within the SNB custody account prior to opening of business. | Head of Zurich Custody Operations | 2027-01-31 |
| **2. Intraday LCR Early-Warning Calibration** | Lower the automated Amber CFP escalation trigger from 95.0% to 105.0% intraday LCR to allow earlier desk intervention. | Enterprise Risk Quantitative Lead | 2026-12-20 |
| **3. Fiduciary Concentration Limits** | Implement hard intraday outflow caps for top-10 UHNW custody accounts to prevent correlated simultaneous withdrawals. | Head of Private Banking Risk | 2027-02-15 |
| **4. SIX Clearing Redundancy Protocol** | Formalize an alternative bilateral settlement fallback procedure with primary Swiss dealer banks for liquidity gridlock events. | Senior Operations Manager, Clearing | 2027-03-01 |

All owners must submit fortnightly progress reports to the Risk and Compliance Committee starting 2026-12-21.


## 5. Verified Control Annex
Audited control record BTB-2093 for Zurich Private Custody (CH) mandates a binding operational reserve ceiling of 181 CHF_million effective 2026-12-08.
