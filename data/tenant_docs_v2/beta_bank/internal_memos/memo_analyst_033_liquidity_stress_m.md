---
doc_id: "d3709c5d-22d6-54ac-91b8-4fc8fa50d4cc"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Intraday LCR & Contingency Funding Stress Test Memo — Zurich Private Custody (BTB-2033)"
event_date: "2026-12-07"
country_iso2: "CH"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_033_liquidity_stress_m.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_liquidity_stress_memo"
training_eligible: false
split_group: "test"
word_count: 810
content_sha256: "bd1f329f599e1d92e14252a8328f646d4afdb1ebad4666525813bd4f48aa4892"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2033"
---

**MEMORANDUM**

**TO:** Head of Enterprise Risk Management, Head of Liquidity Risk, Managing Director Zurich Private Custody  
**FROM:** Senior Director, Enterprise Compliance and Operational Risk  
**DATE:** December 7, 2026  
**SUBJECT:** Intraday LCR & Contingency Funding Stress Test Memo — Zurich Private Custody (BTB-2033)  
**TENANT:** beta_bank  
**SECURITY CLASSIFICATION:** ANALYST  

---

## 1. Executive Summary & Scope

This memorandum details the results and operational implications of the scheduled intraday Liquidity Coverage Ratio (LCR) and contingency funding stress test executed for *beta_bank*’s Zurich Private Custody (CH) legal entity on December 7, 2026. The evaluation simulates an acute, combined systemic and idiosyncratic stress event designed to test the resilience of nostro payment flows, intraday credit lines, and HQLA (High-Quality Liquid Assets) monetization capacity under FINMA supervisory expectations.

The primary objective is to verify that Zurich Private Custody can maintain adequate positive liquidity buffers throughout the settlement day without breaching intraday overdraft limits or triggering mandatory tier-one contingency funding protocols. Based on the simulation parameters, the entity experienced critical friction points regarding the velocity of cross-border collateral mobilization and rapid outflow velocity from ultra-high-net-worth (UHNW) custody sweep accounts.

| Stress Parameter | Baseline Value (CHF) | Stressed Value (CHF) | Variance / Impact |
| :--- | :--- | :--- | :--- |
| **Opening Intraday Liquidity** | 4.25 Billion | 1.85 Billion | -56.5% (Prefunded reserves) |
| **Intraday Peak Net Outflow** | 1.10 Billion | 3.80 Billion | +245.4% (T+0 settlement spike) |
| **HQLA Level 1 Buffer (SNB Repo)** | 6.50 Billion | 2.10 Billion | -67.7% (Haircut & transfer lag) |
| **Intraday LCR Indicator** | 142.0% | 88.5% | Breached internal 105% threshold |

---

## 2. Stress Scenario Mechanics & Assumptions

The simulated event model, designated BTB-2033, replicates a rapid digital bank run coupled with a simultaneous operational disruption in the Swiss Interbank Clearing (SIC) settlement infrastructure. 

The scenario incorporates three concurrent shock vectors:
1. **Accelerated UHNW Redemptions:** A 35% instantaneous withdrawal of unencumbered demand deposits domiciled within the Zurich Private Custody platform, executed within the first 120 minutes of the European opening window.
2. **Collateral Gridlock:** A 40% reduction in the operational throughput of bilateral securities settlement via SIX SIS, delaying the receipt of incoming collateral transfers by a minimum of four hours.
3. **Intraday Credit Line Restriction:** A unilateral reduction of intraday liquidity lines extended by correspondent network banks by 50%, forcing reliance entirely on prefunded balances and eligible Swiss National Bank (SNB) collateral.

The test confirmed that while end-of-day LCR compliance is technically maintained via emergency borrowing facilities, the *intraday* profile dips significantly below regulatory comfort zones between 09:30 CET and 13:15 CET.

---

## 3. Operational Vulnerabilities & Findings

The execution of BTB-2033 exposed specific operational vulnerabilities within the Zurich custody architecture that require immediate remediation by the relevant operational owners.

* **Collateral Pledging Friction:** Real-time mobilization of Level 1 sovereign debt from custody segregation accounts to the SNB secure collateral management system experienced manual intervention bottlenecks. The average time-to-pledge exceeded the targeted 15-minute SLA by 22 minutes during peak morning volume.
* **Intraday Concentration Risk:** Outflows were heavily concentrated among the top ten private banking clients, accounting for 61% of total net cash drains. The automated liquidity management engine failed to throttle non-essential nostro transfers fast enough to preserve settlement balance minimums.
* **Messaging Latency:** SWIFT FIN message queue depths for MT202/MT103 liquidity transfers expanded threefold, indicating potential bandwidth constraints within the regional processing gateway managed by the Zurich technology desk.

---

## 4. Action Plan & Mandatory Remediation

To mitigate the systemic and regulatory risks identified during the December 7, 2026 exercise, the following mandatory action items are assigned with strict compliance deadlines.

| Ref | Finding / Deficiency | Remediation Action | Owner | Target Date |
| :--- | :--- | :--- | :--- | :--- |
| R-01 | Collateral mobilization delay | Automate SIX SIS-to-SNB collateral bridge via direct API integration | Head of custody Operations (CH) | 2027-03-31 |
| R-02 | Intraday LCR threshold breach | Implement dynamic cash-flow throttling for non-client nostro legs | Head of Liquidity Risk | 2027-01-31 |
| R-03 | High client concentration drain | Establish pre-committed intraday liquidity standby lines with parent entity | Head of Treasury | 2027-02-28 |
| R-04 | Gateway messaging latency | Upgrade regional SWIFT gateway processing capacity and failover redundancy | Head of Enterprise Technology | 2027-04-15 |

Failure to execute items R-01 through R-03 prior to their respective target dates will result in an automatic downward adjustment of Zurich Private Custody’s internal risk appetite score, triggering mandatory capital add-ons under *beta_bank* governance guidelines.

---
**Distribution:** Executive Risk Committee, SNB Regulatory Reporting Desk, Chief Operations Officer (CH), Head of Internal Audit.


## 5. Verified Control Annex
Audited control record BTB-2033 for Zurich Private Custody (CH) mandates a binding operational reserve ceiling of 763 CHF_million effective 2026-12-07.
