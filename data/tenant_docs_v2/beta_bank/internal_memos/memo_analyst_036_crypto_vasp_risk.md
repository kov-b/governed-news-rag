---
doc_id: "6b0df614-8172-59b0-b57e-2e2578762fcd"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Virtual Asset Service Provider Nested Exposure Policy — Sao Paulo Trade Finance Desk (BTB-2036)"
event_date: "2026-11-30"
country_iso2: "BR"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_036_crypto_vasp_risk.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_crypto_vasp_risk"
training_eligible: false
split_group: "dev"
word_count: 758
content_sha256: "a2297fff07d50fbe9e238fd7dcd6e0cced9b2a8a148003738214c615a33fad2d"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2036"
---

# Virtual Asset Service Provider Nested Exposure Policy — Sao Paulo Trade Finance Desk (BTB-2036)

**Tenant:** `beta_bank`  
**Security Classification:** Analyst  
**Effective Date:** 2026-11-30  
**Owner:** Head of Latin America Compliance & Financial Crime Risk  

---

## 1. Executive Summary & Operational Scope

Recent typologies identified by the Financial Intelligence Unit of Brazil (COAF) and internal transaction monitoring escalations have highlighted vulnerabilities regarding Virtual Asset Service Provider (VASP) nested exposures within trade finance corridors. Specifically, the Sao Paulo Trade Finance Desk (BR) has exhibited indirect settlement flows involving unregulated or offshore VASPs operating as intermediaries for import-export counterparties. 

This policy mandates immediate operational controls, enhanced due diligence (EDD) thresholds, and automated screening protocols for all trade finance transactions originating, terminating, or clearing through the Sao Paulo desk. The objective is to mitigate illicit finance risks, specifically trade-based money laundering (TBML) utilizing decentralized finance (DeFi) rails and unhosted wallet settlements disguised as traditional commercial invoices.

## 2. Risk Profile & Typology Analysis

The Sao Paulo desk frequently processes agricultural, manufacturing, and technology imports from jurisdictions with varying virtual asset regulatory frameworks. The primary vector of risk involves corporate clients settling commercial payment obligations via fiat-to-crypto gateways operated by VASPs that maintain opaque beneficial ownership structures or lack robust Travel Rule compliance.

| Risk Vector | Observable Indicator | Regulatory Impact (BACEN/COAF) | Mandatory Action |
| :--- | :--- | :--- | :--- |
| **Nested VASP Settlement** | Incoming/outgoing wire originator or beneficiary matches known VASP proprietary liquidity accounts without direct onboarding. | Breach of Circular 3.978/20 (KYC/AML governance) and Law 9.613/98. | Immediate transaction freeze and Level 2 AML review. |
| **Invoice-to-Hash Discrepancy** | Discrepancy between declared bill of lading value and actual blockchain settlement volume routed through intermediary fintechs. | Suspicion of over/under-invoicing for capital flight or crypto arbitrage. | Mandatory trade documentation audit prior to release. |
| **Unhosted Wallet Payouts** | Corporate trade counterparty directing residual balances or escrow funds to unhosted wallets managed via offshore APIs. | Non-compliance with normative instructions on virtual asset asset-holding identification. | Prohibition of unhosted wallet disbursements for trade finance. |

## 3. Mandatory Operational Controls & Thresholds

Effective 2026-11-30, the Sao Paulo Trade Finance Desk must enforce the following hard stops and verification steps prior to the issuance or confirmation of Letters of Credit (LCs), documentary collections, and open-account trade loans.

1. **VASP Intermediary Screening:** All intermediary financial institutions identified in SWIFT MT103/MT202 messages or local PIX/TED settlement instructions must be screened against the internal VASP Entity Registry. If an intermediary is classified as Tier-3 (Unregulated or High-Risk Offshore), the transaction must be suspended automatically.
2. **Beneficial Ownership Verification:** For any corporate trade client utilizing fintech or payment service provider (PSP) rails to fund trade operations, the desk must obtain proof of the ultimate payment originator's identity. PSPs failing to disclose underlying merchant or corporate details will be treated as high-risk nested VASPs.
3. **Transaction Value Triggers:** 
   - Transactions exceeding BRL 500,000 (or equivalent in USD) involving non-traditional counterparties require dual-authorization from the Trade Desk Manager and the Regional AML Officer.
   - Any trade flow exhibiting rapid round-tripping (fiat to stablecoin to fiat across borders within a 72-hour window) must be flagged for SAR (Suspicious Activity Report) filing consideration within 24 hours of detection.

## 4. Implementation Timeline & Governance Responsibilities

Compliance with this policy is mandatory for all personnel operating within or supporting the Sao Paulo Trade Finance Desk. Failure to adhere to these screening protocols will result in internal disciplinary review and potential regulatory censure under Banco Central do Brasil (BACEN) oversight.

| Implementation Phase | Milestone Description | Target Date | Accountable Role |
| :--- | :--- | :--- | :--- |
| **Phase I** | Deployment of updated SWIFT message filtering rules for VASP keywords in Sao Paulo core processing systems. | 2026-11-15 | Head of Transaction Monitoring Operations |
| **Phase II** | Mandatory refresher training for all Sao Paulo Trade Finance desk analysts regarding nested VASP indicators. | 2026-11-22 | Regional Compliance Training Lead |
| **Phase III** | Full policy go-live, enforcement of zero-tolerance unhosted wallet restrictions, and audit logging activation. | 2026-11-30 | Head of Latin America Compliance |

Exceptions to this policy require explicit, documented sign-off from the Global Head of Financial Crime Risk and the Chief Risk Officer for tenant `beta_bank`. No verbal waivers are permitted under any operational circumstances.


## 5. Verified Control Annex
Audited control record BTB-2036 for Sao Paulo Trade Finance Desk (BR) mandates a binding operational reserve ceiling of 268 USD_million effective 2026-11-29.
