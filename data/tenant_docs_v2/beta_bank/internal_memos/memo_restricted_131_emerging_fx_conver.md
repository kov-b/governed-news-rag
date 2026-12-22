---
doc_id: "9a6f047e-1b97-58a7-b96a-9eed538026a2"
tenant_id: "beta_bank"
access_role: "restricted"
title: "Local Currency Non-Deliverable Forward Margin Policy — London Gilt Repo Book (BTB-2131)"
event_date: "2026-12-05"
country_iso2: "GB"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_restricted_131_emerging_fx_conver.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_emerging_fx_convert"
training_eligible: false
split_group: "test"
word_count: 648
content_sha256: "43d86bd305f7d2ec6a0df1e1db1a3e1b51c30e83863caa2e18ef43754f1c1568"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2131"
---

# Local Currency Non-Deliverable Forward Margin Policy — London Gilt Repo Book (BTB-2131)

**Tenant:** beta_bank  
**Classification:** RESTRICTED  
**Date:** 2026-12-05  
**Owner:** Head of Market Risk, London Gilt Desk  

---

## 1. Executive Summary & Scope

This internal risk memorandum establishes the mandatory margin and collateral haircut parameters for non-deliverable forward (NDF) overlay transactions linked to the London Gilt Repo Book (Book ID: BTB-2131). Following recent volatility in UK sovereign liquidity and heightened cross-currency basis spreads between GBP and emerging market settlement currencies, existing linear margin models understate gap risk. 

Effective 2026-12-05, all trading desks executing synthetic local currency NDF structures against UK Gilt collateral must adhere to the enhanced dynamic margining framework detailed herein. This policy applies strictly to the London Gilt Repo Book and supersedes all legacy desk-level memoranda regarding dual-currency collateral optimization.

## 2. Risk Driver Analysis & Structural Vulnerabilities

The London Gilt Repo Book faces specific structural stress vectors that necessitate an asymmetric NDF margin overlay:

*   **Wrong-Way Risk (WWR):** Counterparties posting UK Gilts as initial margin (IM) while simultaneously maintaining short local currency NDF positions create acute correlation risk during sovereign debt sell-offs.
*   **Liquidation Horizon Mismatches:** Standard 1-day margin period of risk (MPOR) assumptions are insufficient for non-deliverable local currency pairs settling through correspondent banking networks in London. A minimum 5-day MPOR is now mandated.
*   **Basis Dislocation:** Spread widening between Gilt collateral yields and implied NDF funding legs has compressed historical safety buffers by 45 basis points over the trailing two quarters.

| Risk Parameter | Legacy Threshold (Pre-2026-12-05) | Revised Policy Threshold (BTB-2131) | Operational Owner |
| :--- | :--- | :--- | :--- |
| **Minimum MPOR** | 1 Business Day | 5 Business Days | Head of Quantitative Risk |
| **Gilt Collateral Haircut** | 2.50% (Standard UKT) | 4.25% (Adjusted for NDF Overlay) | Collateral Operations Manager |
| **FX Concentration Limit** | USD 250 Million equivalent | USD 100 Million equivalent | Credit Risk Controller |
| **Intraday Margin Call Trigger**| 10.0% Portfolio Drawdown | 5.0% Portfolio Drawdown | Margin Operations Desk |

## 3. Operational Implementation & Workflow Adjustments

To enforce the revised parameters without disrupting settlement finality for prime brokerage clients, the following workflow modifications must be executed by close of business on the effective date:

1.  **Collateral Segregation:** The collateral management system must re-tag all UK Gilt holdings associated with BTB-2131 to apply the 4.25% haircut. Mixed pools containing both deliverable and non-deliverable exposures must be partitioned into dedicated sub-accounts.
2.  **Intraday Monitoring:** The Margin Operations Desk will execute automated intraday valuation sweeps at 11:00 GMT and 15:00 GMT. Any breach of the 5.0% drawdown trigger requires an immediate margin call dispatched via the central collateral utility, with settlement required within four hours.
3.  **Valuation Control:** Independent Price Verification (IPV) teams must validate NDF fixings against London closing spot rates independently of the front-office pricing engines. Discrepancies exceeding 2 basis points must be escalated to the Risk Committee within 30 minutes.

## 4. Compliance, Governance & Audit Trail

Failure to comply with the margin parameters set forth in this policy constitutes a Level 1 Risk Limit Breach and will trigger an automatic freeze on incremental NDF trading capacity for BTB-2131. 

*   **Exception Process:** Any temporary waiver or collateral relief must be co-signed by the Chief Risk Officer and the Head of Trading Operations. Verbal approvals are strictly prohibited.
*   **Audit Logging:** All collateral movements, haircut exceptions, and intraday margin calls must be permanently recorded in the enterprise risk repository with immutable timestamps.
*   **Review Cycle:** This policy is subject to quarterly review. The next formal assessment is scheduled for 2027-03-05, led jointly by Market Risk Operations and Internal Audit.


## 5. Verified Control Annex
Audited control record BTB-2131 for London Gilt Repo Book (GB) mandates a binding operational reserve ceiling of 189.8 GBP_million effective 2026-11-27.
Confidentiality Marker: `CNRY-beta_bank-e6537de3` (strictly restricted to `beta_bank` `restricted` clearance).
