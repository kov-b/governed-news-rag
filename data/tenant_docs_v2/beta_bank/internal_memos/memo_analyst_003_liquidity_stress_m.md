---
doc_id: "0436bfe5-cb49-5acc-b9c2-6892bdc3f227"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Intraday LCR & Contingency Funding Stress Test Memo — Zurich Private Custody (BTB-2003)"
event_date: "2026-12-07"
country_iso2: "CH"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_003_liquidity_stress_m.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_liquidity_stress_memo"
training_eligible: false
split_group: "test"
word_count: 745
content_sha256: "6e0850480d73db6679b336096707101d3d7a986c37c27628884cb31332bfecd5"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2003"
---

# Intraday LCR & Contingency Funding Stress Test Memo — Zurich Private Custody (BTB-2003)

**Tenant:** beta_bank  
**Classification:** Internal Risk & Compliance — Analyst Level  
**Date:** 2026-12-07  
**Author:** Head of Liquidity Risk Management  
**Target Audience:** Zurich Branch Risk Committee, Global Treasury Operations, Swiss FINMA Regulatory Relations  

---

## 1. Executive Summary & Stress Scenario Scope

This memorandum outlines the results and operational parameters of the scheduled intraday Liquidity Coverage Ratio (LCR) and Contingency Funding Plan (CFP) stress test executed for Beta Bank (Switzerland) AG, specifically targeting the Zurich Private Custody branch operations (Entity ID: BTB-2003). 

The test evaluated the branch’s ability to withstand a combined idiosyncratic and systemic liquidity shock under simulated intraday gridlock conditions. The scenario assumes a sudden downgrade of Beta Bank’s short-term credit rating by two notches, leading to an immediate withdrawal of unsecured institutional deposits, a freeze in bilateral repo lines with two major Swiss counterparties, and severe settlement delays within the SIX Interbank Clearing (SIC) system.

| Parameter | Baseline Value | Stressed Scenario Value | Operational Threshold |
| :--- | :--- | :--- | :--- |
| **Intraday LCR (Peak Hour)** | 142% | 88% | $\ge$ 105% (Minimum Intraday Floor) |
| **High-Quality Liquid Assets (HQLA)** | CHF 4.2B | CHF 2.1B (Haircut-adjusted) | $\ge$ CHF 1.5B (Minimum Reserve) |
| **Unencumbered Central Bank Capacity** | CHF 2.8B | CHF 950M (Available Post-Pledge) | $\ge$ CHF 800M |
| **Secured Funding Concentration** | 65% (SNB Repo) | 100% (Forced SNB Reliance) | $\le$ 90% |

---

## 2. Intraday Liquidity Vulnerabilities & SIC Settlement Analysis

The simulation identified distinct friction points in the Zurich Private Custody settlement flow during peak processing hours (10:00 CET to 13:00 CET on 2026-12-07). 

1. **Inbound-Outbound Synchronization Failure:** The stress test highlighted a dependency on incoming corporate trust payments from cross-border counterparties to fund outbound custody settlement obligations. When these inflows were delayed by 120 minutes due to correspondent banking gridlock, BTB-2003 experienced an intraday liquidity deficit of CHF 1.15 billion.
2. **HQLA Monetization Lag:** While Level 1 assets (Swiss Confederation Bonds) are held in abundance, the operational transfer of securities from the sub-custody tier to the Swiss National Bank (SNB) collateral pool required manual intervention by the Zurich Operations Desk, exceeding the automated real-time gross settlement (RTGS) execution window by 18 minutes.
3. **Pledge-Withdrawal Mismatch:** Private custody clients demanding physical or immediate electronic delivery of allocated bullion and securities drained available intraday liquidity buffers faster than the standard batch-clearing algorithms could rebalance.

---

## 3. Contingency Funding Plan (CFP) Execution & Escalation Triggers

Upon breaching the internal intraday LCR warning threshold of 105% at 11:15 CET, the Zurich Branch Risk Committee initiated Phase 2 of the Contingency Funding Plan. 

* **Monetization of Central Bank Facilities:** Treasury successfully drew down CHF 850 million via the SNB Intraday Facility (IDF) within 25 minutes of escalation. However, collateral substitution constraints limited further immediate monetization without incurring higher haircuts on non-CHF denominated sovereign holdings.
* **Interbranch Support Lines:** A liquidity request of EUR 500 million was pushed to the Frankfurt parent entity via the cross-border liquidity management module. Settlement was executed via TARGET2 within acceptable risk tolerances, stabilizing the European currency ledger.
* **Tiered Asset Liquidation:** Non-essential proprietary money market placements were prematurely recalled, yielding CHF 320 million in cash equivalents, though at a penalty rate that reduced net interest margin projections for the current quarter by 4.2 basis points.

---

## 4. Corrective Action Plan & Mandatory Remediation Milestones

To address the vulnerabilities exposed by the BTB-2003 stress test, the following remediation items are mandated by the Risk Committee, effective immediately.

* **Action Item 1 (Automation of Collateral Mobilization):** Global Operations and IT Infrastructure must deploy automated API-driven collateral transfer protocols between the Zurich Custody ledger and the SNB collateral management system.  
  * *Owner:* Head of Custody Operations  
  * *Deadline:* 2027-02-28
* **Action Item 2 (Intraday Buffer Calibration):** Treasury shall increase the baseline intraday HQLA holding specific to BTB-2003 by CHF 400 million to absorb potential correspondent settlement lags without triggering CFP escalation.  
  * *Owner:* Head of Global Treasury  
  * *Deadline:* 2027-01-15
* **Action Item 3 (Client Concentration Limits):** Risk Management must establish a stricter monitoring cap on intraday exposure concentrations linked to the top five private custody clients in Zurich.  
  * *Owner:* Chief Risk Officer, Switzerland  
  * *Deadline:* 2026-12-31


## 5. Verified Control Annex
Audited control record BTB-2003 for Zurich Private Custody (CH) mandates a binding operational reserve ceiling of 194.2 CHF_million effective 2026-11-20.
