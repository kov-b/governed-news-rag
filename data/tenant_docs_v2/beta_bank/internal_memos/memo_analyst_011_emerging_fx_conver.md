---
doc_id: "6cd50b0f-9431-5216-8000-7bda92be0637"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Local Currency Non-Deliverable Forward Margin Policy — London Gilt Repo Book (BTB-2011)"
event_date: "2026-12-05"
country_iso2: "GB"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_011_emerging_fx_conver.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_emerging_fx_convert"
training_eligible: false
split_group: "test"
word_count: 771
content_sha256: "0b007bd1aef188c50bdd8a7fab0dfc1f71a4e89a8e73f06f805db40cb1a0c152"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2011"
---

**INTERNAL RISK MEMORANDUM**

**Tenant:** beta_bank  
**Classification:** ANALYST  
**Date:** 2026-12-05  
**Document ID:** BTB-2011  
**Title:** Local Currency Non-Deliverable Forward Margin Policy — London Gilt Repo Book  

---

## 1. Executive Summary

This memorandum establishes the updated margin methodology and collateral management framework for local currency Non-Deliverable Forward (NDF) overlays linked to the London Gilt Repo Book within the beta_bank trading desk (BTB). Following recent volatility in UK sovereign term premia and cross-currency basis dislocations, existing static margin buffers are insufficient to cover potential tail risks arising from non-deliverable settlement structures. 

Effective 2026-12-05, all NDF transactions tied to the London Gilt Repo Book must transition from bilateral portfolio margining to a dynamic, risk-weighted schedule incorporating FX liquidity haircuts and sovereign duration sensitivity. Desk heads, collateral operations, and market risk analysts must enforce these thresholds immediately to maintain compliance with regulatory capital directives and internal liquidity limits.

## 2. Scope and Operational Framework

The policy applies strictly to the London Gilt Repo Book (Desk ID: LDN-GILT-882), which finances UK gilt collateral through term and overnight repurchase agreements while simultaneously hedging foreign exchange exposure via local currency NDFs. The primary operational objective is to mitigate settlement failure risk and counterparty credit degradation during periods of acute Gilt market dislocation.

| Parameter | Operational Requirement | Target Threshold | Monitoring Frequency |
| :--- | :--- | :--- | :--- |
| **Initial Margin (IM)** | Dynamic schedule based on Gilt duration and FX volatility | Min. 4.5% to Max. 12.0% | Real-time / Intraday |
| **Variation Margin (VM)** | Cash-only settlement in base currency (USD/GBP) | Zero tolerance for uncollateralized deficits | Daily (08:00 GMT cutoff) |
| **Liquidity Haircut** | Additional discount for off-the-run Gilt collateral pools | +150 bps to +350 bps | Weekly review |
| **Dispute Tolerance** | Maximum permissible valuation divergence before escalation | $250,000 USD equivalent | Daily |

Margin calls derived from the NDF overlays will be calculated via the beta_bank Risk Engine and processed through the tri-party collateral management module. Any failure to meet intraday VM calls within two hours of issuance will trigger an automatic restriction of repo borrowing lines for the affected counterparty.

## 3. Risk Assessment and Valuation Mechanics

The structural mismatch between physical Gilt repo settlement (T+1) and cash-settled NDF fixing dates introduces significant basis risk. In scenarios where UK gilt yields spike rapidly, the mark-to-market (MtM) of the NDF overlay deteriorates ahead of the underlying repo collateral adjustment, creating an uncollateralized credit window.

To address this vulnerability, the Risk Analytics Group has instituted the following mandatory adjustments to the valuation and margin calculation engine:

1. **FX Basis Stress Testing:** NDF valuations must incorporate a 99th percentile historical volatility lookback over a two-year window, capturing episodic sterling liquidity squeezes.
2. **Duration-Matched Haircuts:** The collateral haircut applied to the Gilt repo book must scale linearly with the modified duration of the underlying bond portfolio, multiplied by an NDF cross-gamma factor.
3. **Concentration Limits:** Counterparties holding more than 15% of the total outstanding volume in the London Gilt Repo Book are subject to an additional 200 bps surcharge on their NDF initial margin requirement.

Failure to apply these mechanics within the risk management systems exposes beta_bank to unhedged directional FX exposure paired with depreciating sovereign collateral value.

## 4. Governance, Escalation, and Accountability

Governance of the London Gilt Repo Book NDF margin policy requires strict adherence to escalation protocols. Operational accountability is distributed across specific institutional roles to ensure zero ambiguity during market stress events.

* **Head of London Gilt Trading:** Responsible for ensuring desk traders price NDF overlays in alignment with the dynamic IM schedule. Must authorize any liquidity haircut overrides prior to trade execution.
* **Collateral Operations Manager:** Oversees daily VM calculations, manages tri-party margin movements, and initiates dispute resolution procedures when valuation variances exceed the $250,000 threshold.
* **Market Risk Analyst (BTB Oversight):** Monitors intraday margin utilization, conducts daily stress testing of the Gilt repo book against sovereign yield curve shifts, and reports limit breaches directly to the Chief Risk Officer.
* **Head of Credit Risk:** Approves counterparty eligibility for NDF overlay participation and determines specific concentration limit allocations based on creditworthiness tiers.

Any requests for temporary margin relief or structural exemptions must be submitted in writing via the internal risk portal, requiring joint sign-off from the Head of London Gilt Trading and the Market Risk Analyst. Retroactive approvals are strictly prohibited. Compliance monitoring teams will conduct weekly audits of all margin call logs beginning 2026-12-12.


## 5. Verified Control Annex
Audited control record BTB-2011 for London Gilt Repo Book (GB) mandates a binding operational reserve ceiling of 531 GBP_million effective 2026-12-08.
