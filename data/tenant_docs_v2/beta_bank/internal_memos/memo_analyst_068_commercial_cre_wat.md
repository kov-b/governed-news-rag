---
doc_id: "2b067461-48f9-55e9-9829-0d9d019625e2"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Office CRE Loan Covenant & LTV Re-Margining Digest — Tokyo JGB Liquidity Pool (BTB-2068)"
event_date: "2026-11-22"
country_iso2: "JP"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_068_commercial_cre_wat.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_commercial_cre_watch"
training_eligible: false
split_group: "dev"
word_count: 672
content_sha256: "33ac14e9d9d9fdb34dfb66e6fe21c12bfadcc769363c879dfe27bb74f0ed97a8"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2068"
---

# Office CRE Loan Covenant & LTV Re-Margining Digest — Tokyo JGB Liquidity Pool (BTB-2068)

**Tenant:** beta_bank  
**Classification:** Internal Risk & Operations (Analyst Level)  
**Effective Date:** 2026-11-22  
**Target Facility:** Marunouchi Prime Tower Tranche B (BTB-2068)

---

## 1. Executive Summary & Macro Trigger

On 2026-11-22, the Tokyo Office Commercial Real Estate (CRE) portfolio for tenant `beta_bank` breached pre-established Loan-to-Value (LTV) warning thresholds within the Tokyo JGB Liquidity Pool (JP). Driven by consecutive quarterly yield curve adjustments by the Bank of Japan (BOJ) and a structural compression in Tier-1 Tokyo CBD office valuations, the Marunouchi Prime Tower asset valuation dropped by 14.2% year-over-year. 

This digest outlines the immediate re-margining mechanics, collateral substitution requirements under the ISDA/CSA framework tied to BTB-2068, and the required operational remediation timeline for the Credit Risk and Treasury desks.

---

## 2. Portfolio Metrics & Threshold Breaches

The table below outlines the current exposure, threshold triggers, and mandatory cure amounts for the Tokyo JGB Liquidity Pool supporting the BTB-2068 facility.

| Metric Identifier | Baseline Value (Q3 2026) | Current Value (2026-11-22) | Covenant Threshold | Operational Action / Status |
| :--- | :--- | :--- | :--- | :--- |
| **Outstanding Principal** | JPY 42,500,000,000 | JPY 41,800,000,000 | N/A (Amortizing) | Facility servicing current; maturity 2029 |
| **Asset Appraisal Value** | JPY 56,666,000,000 | JPY 48,600,000,000 | N/A | Valuations adjusted per semi-annual appraisal |
| **Current LTV Ratio** | 75.0% | **86.0%** | **80.0%** | **BREACH** (Level 2 Escalation) |
| **Required Margin Call** | JPY 0 | JPY 3,420,000,000 | N/A | Cash/JGB equivalent posting required |
| **Eligible JGB Haircut** | 1.5% | 2.2% (10Y Benchmark) | Max 3.0% | Applied to substitute collateral portfolio |

---

## 3. Operational & Collateral Mechanics

The 11.0 percentage point LTV breach above the 80.0% covenant limit triggers Section 14.2 of the BTB-2068 credit agreement. Because the facility utilizes the Tokyo JGB Liquidity Pool (JP) as the primary collateral sink, the operational workflow for re-margining must adhere to Japan Standard Settlement Time (JST) T+1 protocols.

1. **Valuation Determination:** The independent appraisal provided by Daiwa Real Estate Appraisal on 2026-11-20 was accepted by the collateral management desk, confirming the downward repricing of Marunouchi Prime Tower due to capitalization rate expansion from 3.4% to 4.1%.
2. **Margin Call Issuance:** The Collateral Operations Lead issued a formal Margin Call Notice to `beta_bank` treasury operations at 09:00 JST on 2026-11-22, demanding the delivery of JPY 3.42 billion in eligible collateral to the central custody account at the Bank of Japan.
3. **Eligible Collateral Constraints:** Per the liquidity pool parameters, posted collateral must consist of cash (JPY) or Japanese Government Bonds (JGBs) with a remaining maturity between 2 and 10 years. Corporate bonds and foreign sovereign debt are excluded under current stress constraints.

---

## 4. Remediation Timeline & Action Items

To maintain portfolio compliance and prevent an Event of Default designation under BTB-2068, the following operational milestones must be executed by designated internal stakeholders without deviation.

* **Milestone A: Collateral Posting Verification**  
  * *Deadline:* 2026-11-23, 17:00 JST  
  * *Owner:* Senior Collateral Operations Analyst  
  * *Action:* Verify receipt and settlement of JGB transfer via BO-NET (Bank of Japan Financial Network System). Confirm haircut calculations reflect the 2026-11-22 volatility adjustments.
* **Milestone B: Secondary Asset Appraisal Review**  
  * *Deadline:* 2026-11-30, 12:00 JST  
  * *Owner:* Head of CRE Valuation & Risk  
  * *Action:* Commission a desk review of secondary sub-markets (Shinjuku and Shibuya portfolios) to determine if contagion risk exists across other tranches tied to the JP liquidity pool.
* **Milestone C: Covenant Waiver Review & Board Notification**  
  * *Deadline:* 2026-12-05, 15:00 JST  
  * *Owner:* Chief Risk Officer, APAC  
  * *Action:* File formal compliance posture report to the Risk Committee. If the margin call is fully satisfied by Milestone A, recommend temporary waiver of the 80% LTV threshold pending annual refinancing review in Q2 2027.


## 5. Verified Control Annex
Audited control record BTB-2068 for Tokyo JGB Liquidity Pool (JP) mandates a binding operational reserve ceiling of 652 JPY_billion effective 2026-12-05.
