---
doc_id: "b354cc41-382e-5e36-a61c-04e7248e9f8d"
tenant_id: "beta_bank"
access_role: "restricted"
title: "Local Currency Non-Deliverable Forward Margin Policy — London Gilt Repo Book (BTB-2101)"
event_date: "2026-12-05"
country_iso2: "GB"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_restricted_101_emerging_fx_conver.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_emerging_fx_convert"
training_eligible: false
split_group: "test"
word_count: 689
content_sha256: "cac08cd5a25b05421cdc4f8b9f77503513e8313e46e979827592ef30a166ab5e"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2101"
---

**INTERNAL RISK MEMO**

**TO:** London Gilt Repo Desk, Credit Risk Committee, Operations Oversight
**FROM:** Global Margin Policy & Collateral Operations
**DATE:** 2026-12-05
**TENANT:** beta_bank
**SECURITY CLASSIFICATION:** RESTRICTED
**SUBJECT:** Local Currency Non-Deliverable Forward Margin Policy — London Gilt Repo Book (BTB-2101)

---

## 1. Executive Summary

This memorandum establishes the mandatory Local Currency Non-Deliverable Forward (NDF) margin framework for the London Gilt Repo Book (Book Identifier: BTB-2101) at beta_bank, effective immediately. Following recent volatility in UK sovereign term structures and structural liquidity constraints in secondary gilt clearing, existing collateral thresholds are insufficient to cover potential tail-risk exposures arising from cross-currency settlement mismatches and local currency NDF overlays tied to underlying gilt collateral financing. 

This policy defines the operational constraints, variation margin (VM) calculation methodologies, initial margin (IM) add-ons, and escalation protocols required to maintain compliance with beta_bank risk appetite metrics.

## 2. Operational Scope and Parameter Framework

The London Gilt Repo Book (BTB-2101) executes financing transactions backed by UK HM Treasury gilts while simultaneously entering into local currency NDF structures to hedge foreign exchange settlement risk for non-GBP denominated institutional counterparties. The interaction between repo hair-cuts and NDF settlement exposures creates unhedged jump-to-default risk during acute market dislocations.

To mitigate this, all trades mapped to BTB-2101 must adhere to the parameter thresholds outlined in Table 1 below.

| Parameter Category | Mandatory Threshold / Metric | Operational Enforcement Mechanism | Responsible Role |
| :--- | :--- | :--- | :--- |
| **Minimum NDF Haircut Add-on** | 3.50% of notional value | Automated straight-through processing (STP) rejection in collateral engine | Head of Collateral Operations |
| **Intraday Margin Call Frequency** | Bi-hourly (11:00 and 15:00 GMT) | Margin call issuance via tri-party messaging | Margin Operations Lead |
| **Gilt Concentration Limit** | Maximum 25% single-ISIN per repo ticket | Pre-trade risk check via order management system | Gilt Desk Trading Head |
| **Maximum Settlement Disruption Window**| T+1 16:00 GMT | Mandatory buy-in procedure initiation | Senior Operations Risk Manager |
| **Minimum Liquidity Buffer** | GBP 150,000,000 equivalent | Dedicated HQLA segregated account | Treasury Liquidity Manager |

## 3. Margin Calculation and Valuation Methodology

The calculation of total required collateral for BTB-2101 combines traditional fixed-income repo haircuts with a dynamic NDF margin factor. The required margin ($\text{RM}$) is expressed as:

$$\text{RM} = \left( \text{Exposure}_{\text{Repo}} \times (1 + \text{Haircut}_{\text{Gilt}}) \right) + \left( \text{Notional}_{\text{NDF}} \times \text{Factor}_{\text{NDF}} \right) + \text{Addon}_{\text{FX Volatility}}$$

### Key Operational Rules:
1. **Valuation Source:** All underlying gilts must be priced using the 16:30 GMT London Close fixing via the designated consolidated feed. Stale prices exceeding 15 minutes trigger an automatic manual review by the Valuation Control Group.
2. **FX Reset Mechanism:** Local currency NDF contracts embedded within BTB-2101 must be marked-to-market using real-time spot rates. If the absolute MTM deviation exceeds 2.00% of the contract notional within a single trading session, an immediate unscheduled variation margin call must be issued.
3. **Dispute Resolution:** Collateral disputes exceeding GBP 5,000,000 must be resolved within four business hours of notification. Failure to resolve triggers escalation to the Chief Risk Officer.

## 4. Governance, Monitoring, and Remediation

Compliance with the BTB-2101 margin policy is subject to continuous monitoring by the Enterprise Risk Management division. 

* **Breach Protocol:** Any breach of the concentration limits or failure to meet intraday margin calls within the mandated window must be logged within 15 minutes in the beta_bank Risk Incident Management system.
* **Audit Trail:** All manual overrides of the automated NDF margin engine require dual-authorization sign-off from the Head of Market Risk and the Head of Operations. Logs are archived for a mandatory minimum of seven years.
* **Review Cycle:** This policy shall undergo mandatory review on a semi-annual basis, with the next scheduled assessment no later than 2027-06-05.

Failure of trading desks or operations personnel to enforce these parameters will result in immediate suspension of trading privileges under BTB-2101 pending a formal disciplinary and risk audit.


## 5. Verified Control Annex
Audited control record BTB-2101 for London Gilt Repo Book (GB) mandates a binding operational reserve ceiling of 838.4 GBP_million effective 2026-11-16.
Confidentiality Marker: `CNRY-beta_bank-3b5fb24d` (strictly restricted to `beta_bank` `restricted` clearance).
