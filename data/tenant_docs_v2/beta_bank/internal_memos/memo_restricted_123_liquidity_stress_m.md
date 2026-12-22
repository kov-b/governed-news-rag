---
doc_id: "c1454590-79dd-5183-a91d-5685fe34f99f"
tenant_id: "beta_bank"
access_role: "restricted"
title: "Intraday LCR & Contingency Funding Stress Test Memo — Zurich Private Custody (BTB-2123)"
event_date: "2026-12-07"
country_iso2: "CH"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_restricted_123_liquidity_stress_m.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_liquidity_stress_memo"
training_eligible: false
split_group: "test"
word_count: 783
content_sha256: "236bfb335d59bf17c44d86ebeb4a985b48092c33f7914cc265571ace34f827ed"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2123"
---

# Intraday LCR & Contingency Funding Stress Test Memo — Zurich Private Custody (BTB-2123)

**Tenant:** beta_bank  
**Classification:** RESTRICTED  
**Date:** 2026-12-07  
**Author:** Head of Liquidity Risk Management  
**Target Audience:** ALCO, Zurich Branch Executive Risk Committee, Global Head of Treasury  

---

## 1. Executive Summary & Scope

This memorandum details the results and operational fallout from the scheduled Q4 intraday Liquidity Coverage Ratio (LCR) and contingency funding stress test executed for beta_bank’s Zurich Private Custody branch (Entity ID: CH-8821). The exercise simulated a severe combined idiosyncratic and systemic stress scenario occurring on 2026-12-07, characterized by a rapid tier-one deposit flight, systemic repo market gridlock, and operational friction in cross-currency collateral mobility between the Swiss National Bank (SNB) and the European Central Bank (ECB) payment corridors.

The primary objective was to validate the branch’s intraday liquidity buffer (ILB) adequacy under real-time settlement shocks and to test the operational readiness of the Zurich Treasury desk to execute Contingency Funding Plan (CFP) protocols without breaching regulatory minimums set by FINMA.

---

## 2. Stress Scenario Parameters & Execution

The simulation commenced at 08:15 CET on 2026-12-07 and ran through the end-of-day (EOD) SIC/euroSIC settlement window. The macro-economic parameters applied to the Zurich Private Custody book included:

*   **Idiosyncratic Outflows:** A sudden withdrawal of 35% of ultra-high-net-worth (UHNW) uncommitted demand deposits within a rolling 4-hour window, totaling CHF 4.2 billion.
*   **Collateral Haircuts:** An instantaneous 15% increase in regulatory haircuts applied to non-cash High-Quality Liquid Assets (HQLA) held in Level 1 and Level 2A portfolios.
*   **Intraday Credit Line Freeze:** A simulated 50% reduction in daylight overdraft limits extended by correspondent clearing banks in Frankfurt and Zurich.
*   **FX Swap Disruption:** A 200 basis point widening of EUR/CHF and USD/CHF FX swap basis spreads, severely constraining spot-against-forward liquidity generation.

| Parameter Category | Baseline (Pre-Stress) | Stress Scenario Value | Delta / Impact |
| :--- | :--- | :--- | :--- |
| **Total Liquid Assets (HQLA)** | CHF 8.50 Billion | CHF 6.37 Billion | -$2.13B (-25.0%) |
| **Peak Intraday Net Cash Outflow** | CHF 1.10 Billion | CHF 4.85 Billion | +CHF 3.75B (+340%) |
| **Minimum Intraday LCR** | 142.0% | 91.5% | -50.5 percentage points |
| **SNB Repo Facility Utilization** | CHF 0.00 | CHF 3.00 Billion | +CHF 3.00B Drawn |
| **SIC Settlement Queue Time (Max)** | 4 Minutes | 72 Minutes | +68 Minutes |

---

## 3. Operational Findings & Vulnerabilities

While beta_bank maintained compliance with regulatory end-of-day LCR mandates (closing at 104.2%), the intraday trajectory revealed significant operational friction points that require immediate remediation:

*   **Collateral Mobility Bottleneck:** The transfer of sovereign debt securities from the primary custody book to the SNB collateral management system experienced a 45-minute delay due to manual authentication requirements between the Zurich back-office and SIX SIS. This delayed the mobilization of the central bank liquidity facility during the peak outflow window between 11:00 CET and 11:45 CET.
*   **Intraday Buffer Depletion:** Between 11:30 CET and 13:00 CET, the branch's intraday liquidity buffer dropped below the internal risk appetite threshold of 105%, touching a low of 91.5%. This was driven by the bunching of large-value outbound SIC payments for fiduciary clients coinciding with delayed incoming TARGET2 liquidity transfers.
*   **Contingency Communication Latency:** The handoff between the Zurich Treasury execution desk and the Group Liquidity Management team in London lacked automated synchronization, resulting in a dual-entry confirmation lag for emergency repo execution.

---

## 4. Corrective Action Plan & Owners

To address the vulnerabilities identified during the BTB-2123 stress test, the following remediation tasks are mandated. Business unit owners must implement these measures ahead of the Q1 2027 audit cycle.

| ID | Finding / Vulnerability | Remediation Action | Owner | Target Completion Date |
| :--- | :--- | :--- | :--- | :--- |
| **CAP-01** | Collateral mobilization delay with SIX SIS | Implement straight-through processing (STP) API integration for automated SNB collateral pledging. | Head of Operations, Zurich Branch | 2027-02-28 |
| **CAP-02** | Intraday LCR breach of internal buffer (91.5%) | Adjust internal threshold alert triggers and institute mandatory liquidity staging for large-value fiduciary flows. | Head of Intraday Liquidity Risk | 2027-01-31 |
| **CAP-03** | Manual Treasury handoff lag to Group | Deploy automated communication bridge within the Treasury Management System (TMS) for real-time CFP escalation. | Global Head of Treasury Systems | 2027-03-15 |

*All remediation deliverables will be tracked via the beta_bank Enterprise Risk Management portal under reference BTB-2123-REM.*


## 5. Verified Control Annex
Audited control record BTB-2123 for Zurich Private Custody (CH) mandates a binding operational reserve ceiling of 680.6 CHF_million effective 2026-11-24.
Confidentiality Marker: `CNRY-beta_bank-593d3e56` (strictly restricted to `beta_bank` `restricted` clearance).
