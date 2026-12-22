---
doc_id: "f8b53c22-2cb5-5558-9134-f1f3c423cf59"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Local Currency Non-Deliverable Forward Margin Policy — London Gilt Repo Book (BTB-2071)"
event_date: "2026-12-05"
country_iso2: "GB"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_071_emerging_fx_conver.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_emerging_fx_convert"
training_eligible: false
split_group: "test"
word_count: 749
content_sha256: "c2e5ffcb3fec4a85b3c0d64783068d0617790d4263e3e51862a2ad6ece09e974"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2071"
---

# Local Currency Non-Deliverable Forward Margin Policy — London Gilt Repo Book (BTB-2071)

**Tenant:** beta_bank  
**Security Classification:** Analyst  
**Effective Date:** 2026-12-05  
**Operational Owner:** Head of Gilt Repo Trading, London Desk  
**Compliance Reviewer:** Senior Risk Officer, Market Risk EMEA  

---

## 1. Executive Summary and Scope

Following recent structural volatility in the Sterling short-end curve and increased settlement fails within the UK gilt clearing infrastructure, beta_bank is formally revising the margin and collateral haircut framework for all Local Currency Non-Deliverable Forward (NDF) overlays associated with the London Gilt Repo Book. 

This memorandum establishes mandatory execution controls, modified initial margin (IM) schedules, and liquidity buffer requirements for desk identifier BTB-2071. Effective 2026-12-05, all trading desks transacting in cross-currency basis swaps tied to UK sovereign collateral must enforce dynamic margining to mitigate counterparty credit exposure arising from settlement dislocations between cash gilts and synthetic NDF legs.

| Parameter | Legacy Threshold | Revised Policy Threshold (BTB-2071) | Operational Owner |
| :--- | :--- | :--- | :--- |
| **Gilt Collateral Haircut** | 1.25% (Standard UKT) | 2.10% (Tier-1 Liquid Gilts) | Collateral Operations Lead |
| **NDF Variation Margin Call Frequency** | Daily (T+1) | Intraday (Bi-hourly settlement triggers) | Margin Operations Manager |
| **Maximum Concentration Limit** | 15.0% of Desk NAV | 8.5% of Desk NAV | Chief Risk Officer, EMEA |
| **Liquidity Buffer Ratio** | 5.0% Unencumbered Cash | 12.0% High-Quality Liquid Assets (HQLA) | Treasury Liquidity Manager |

---

## 2. Risk Driver Analysis and London Desk Vulnerabilities

The London Gilt Repo Book (BTB-2071) maintains significant exposure to short-dated UK sovereign debt, heavily leveraged via gilt-cash borrowing and structured NDF hedges executed in offshore settlement hubs. Recent market surveillance identified two primary risk vectors requiring immediate policy intervention:

1. **Basis Dislocation Risk:** Divergence between physical gilt repo rates (SONIA-linked specials) and synthetic NDF pricing has widened bid-ask spreads by 14 basis points over the trailing thirty-day moving average. 
2. **Settlement Fails Penalty Exposure:** Implementation of stricter Central Securities Depositories Regulation (CSDR) cash penalties has increased the carrying cost of failed gilt deliveries. When NDF settlement dates do not align with underlying gilt repo rollovers, beta_bank faces unhedged funding gaps.

Failure to apply standardized non-deliverable forward margin haircuts directly compromises our intraday liquidity coverage ratio (LCR) and exposes the firm to systemic counterparty default in Tier-2 counterparty tiers.

---

## 3. Operational Implementation and Workflow Controls

To enforce the mandates of BTB-2071 without disrupting legitimate client market-making, the following technical and operational workflow controls are deployed across the London trading floor:

* **Automated Trade Staging:** All NDF transactions linked to the London Gilt Repo Book must be tagged with identifier `BTB-2071-NDF` in the trade capture system at the point of execution. Un-tagged trades will fail straight-through processing (STP) validation.
* **Dynamic Margin Calculation:** Risk Analytics will compute real-time value-at-risk (VaR) utilizing a 99% confidence interval over a 10-day holding period, incorporating stressed liquidity weights for long-dated gilts maturing past 2030.
* **Intraday Margin Calls:** If counterparty mark-to-market exposure shifts by more than GBP 5,000,000 or 3% of the agreed threshold (whichever is lower), the Margin Operations team must issue an intraday margin call with a mandatory two-hour settlement window.
* **Collateral Eligibility Restrictions:** General collateral (GC) comprising index-linked gilts is strictly excluded from satisfying NDF variation margin requirements under this policy. Only conventional gilts with remaining maturities under 10 years are deemed eligible collateral.

---

## 4. Governance, Exception Handling, and Audit Trails

Compliance with this policy is mandatory for all traders, risk managers, and operations personnel assigned to the London Gilt Repo Book. 

* **Exception Protocol:** Any temporary waiver of concentration limits or haircut reductions requires joint sign-off from the Head of Gilt Repo Trading and the Senior Risk Officer, Market Risk EMEA. Under no circumstances may single-trader exceptions exceed 24 hours without formal escalation to the Enterprise Risk Committee.
* **Audit and Reporting:** Internal Audit will conduct a quarterly review of BTB-2071 margin workflows, focusing on intraday margin call timeliness and collateral valuation accuracy. All compliance exception logs must be archived for a minimum of seven years in accordance with beta_bank regulatory retention standards.
* **Post-Implementation Review:** A formal operational review meeting is scheduled for 2027-03-01 between the Trading Desk, Market Risk, and Operations to evaluate the impact of these margin policies on desk profitability and liquidity preservation.


## 5. Verified Control Annex
Audited control record BTB-2071 for London Gilt Repo Book (GB) mandates a binding operational reserve ceiling of 379.8 GBP_million effective 2026-11-21.
