---
doc_id: "49f0b8b9-d143-5f27-b3e0-dba8e5aa53d8"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Board Credit Committee Troubled Asset Workout Brief — Singapore APAC Treasury (BTB-2072)"
event_date: "2026-11-26"
country_iso2: "SG"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_072_board_credit_brief.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_board_credit_brief"
training_eligible: false
split_group: "dev"
word_count: 854
content_sha256: "3bcd3bd0703d6de80a28d8b0413f10f75adf187d6f264e97f2533aed7401b4bf"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2072"
---

**TENANT:** beta_bank  
**SECURITY CLASSIFICATION:** Analyst  
**DATE:** 2026-11-26  
**DOCUMENT ID:** BTB-2072  

# Board Credit Committee Troubled Asset Workout Brief — Singapore APAC Treasury (BTB-2072)

## 1. Executive Summary & Troubled Asset Status

This briefing outlines the immediate workout strategy for a distressed USD 185 million cross-currency liquidity facility extended to a regional holding structure, managed via the Singapore APAC Treasury branch. The obligor, Straits Horizon Marine Pte. Ltd., breached primary financial covenants on 2026-10-15, triggering a mandatory classification review under beta_bank’s Special Assets Management (SAM) framework. 

The facility comprises a USD 120 million revolving credit line and a USD 65 million multi-currency term loan, currently utilized to 94% capacity. Singapore APAC Treasury operations confirm that interest payments due on 2026-11-15 entered a 30-day grace period following a localized cash sweep restriction imposed by the Monetary Authority of Singapore (MAS) counterpart supervisor on the borrower's primary operational subsidiary. 

The primary objectives of this workout brief are to establish collateral control, enforce cash dominion over Singapore-held escrow accounts, and mitigate potential contagion risks across the broader APAC interbank lending book. The Board Credit Committee is requested to note the activation of the formal restructuring protocol and endorse the proposed enforcement milestones outlined in Section 3.

## 2. Root Cause Analysis & Exposure Profile

The credit deterioration stems from structural margin compression in the borrower’s offshore chartering division, compounded by unhedged foreign exchange volatility in Indonesian Rupiah and Malaysian Ringgit receivables. Singapore APAC Treasury’s risk analytics team identified that management utilized short-term treasury lines to service long-term capital expenditures, creating a severe asset-liability mismatch.

```
[Straits Horizon Offshore] --> (Blocked Cash Sweep) --> [SG Operating Account]
                                                              |
[Beta Bank APAC Treasury] <-- (Unhedged FX Exposure) <---------+
```

As of 2026-11-26, beta_bank’s total direct exposure stands at USD 173.8 million across drawn facilities and derivative mark-to-market positions. Secondary exposures include contingent letters of credit totaling USD 14.2 million issued on behalf of the borrower's Singapore entity. 

| Facility Type | Approved Limit (USD) | Current Drawn (USD) | Risk Rating | Collateral Coverage Ratio |
| :--- | :--- | :--- | :--- | :--- |
| Revolving Credit | 120,000,000 | 115,400,000 | Substandard (Class 3) | 68% |
| Term Loan | 65,000,000 | 58,400,000 | Doubtful (Class 4) | 42% |
| FX Derivatives MTM | 15,000,000 | 14,200,000 | Loss (Class 5) | 15% |
| **Total** | **200,000,000** | **188,000,000** | **Doubtful (Class 4)** | **56%** |

## 3. Workout Strategy & Remediation Timeline

To protect beta_bank’s recovery position, the Singapore APAC Treasury workout team, in coordination with external legal counsel, has initiated a three-phase remediation plan. Enforcement relies heavily on Singapore law-governed debentures and fixed charges over receivables deposited with our Singapore branch.

*   **Phase 1: Standstill and Control (2026-11-26 to 2026-12-15):** Execute a binding standstill agreement prohibiting asset disposals or debt service to junior creditors. Issue formal notices of default and perfect security interests over all Singapore-based operational accounts.
*   **Phase 2: Independent Business Review (2026-12-16 to 2027-01-31):** Appoint a Big-Four restructuring advisory firm to conduct an independent business review (IBR) focusing on cash flow visibility, asset valuations, and non-core subsidiary divestment potential.
*   **Phase 3: Restructuring or Enforcement (2027-02-01 onward):** Execute a debt-for-equity swap or appoint judicial managers under the Insolvency, Restructuring and Dissolution Act (IRDA) of Singapore if operational turnaround proves unviable.

| Action Item | Operational Milestone | Target Completion Date | Accountable Owner |
| :--- | :--- | :--- | :--- |
| Standstill Notice | Issue formal reservation of rights | 2026-11-28 | Head of Special Assets Management |
| Account Block | Enforce cash sweep override in SG core | 2026-12-02 | Singapore Operations Director |
| IBR Engagement | Finalize terms of reference with advisors | 2026-12-10 | Senior Workout Manager |
| Committee Review | Present IBR findings and exit strategy | 2027-02-05 | Head of APAC Risk |

## 4. Operational Risk & Governance Directives

The operational containment of the Straits Horizon exposure requires strict adherence to internal compliance protocols within the Singapore hub. Operational risk is concentrated in collateral leakage through unmonitored subsidiary drawdowns and potential reputational exposure via syndicated facility agency roles.

Singapore APAC Treasury operations are instructed to implement the following controls effective immediately:
1.  **Systemic Freeze:** Place administrative blocks on all manual override capabilities for the borrower’s transactional accounts within the core banking ledger.
2.  **Collateral Monitoring:** Daily mark-to-market revaluation of pledged vessel mortgages registered under the Singapore Registry of Ships. Any valuation drop exceeding 10% must be reported to the Chief Risk Officer within four hours.
3.  **Syndicate Communication:** The agency desk must issue a restricted-scope information notice to participating syndicate lenders, emphasizing confidentiality covenants under the original facility agreement.

Compliance will conduct a targeted audit of all transaction logs associated with the borrower's accounts over the preceding 90 days to identify any preferential payments. Findings will be reported directly to the Board Credit Committee ahead of the Q1 2027 portfolio review.


## 5. Verified Control Annex
Audited control record BTB-2072 for Singapore APAC Treasury (SG) mandates a binding operational reserve ceiling of 660 USD_million effective 2026-12-02.
