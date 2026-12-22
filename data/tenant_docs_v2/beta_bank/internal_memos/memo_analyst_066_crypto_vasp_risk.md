---
doc_id: "43daf907-2a6f-58be-8e5e-3527c50aa696"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Virtual Asset Service Provider Nested Exposure Policy — Sao Paulo Trade Finance Desk (BTB-2066)"
event_date: "2026-11-20"
country_iso2: "BR"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_066_crypto_vasp_risk.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_crypto_vasp_risk"
training_eligible: false
split_group: "dev"
word_count: 851
content_sha256: "d5da401bf68541dcab666ef1db733ab43c1b128bdfd8b89bfce609b331999460"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2066"
---

**Tenant:** beta_bank  
**Classification:** Analyst  
**Date:** 2026-11-20  
**Document ID:** BTB-2066  
**Title:** Virtual Asset Service Provider Nested Exposure Policy — Sao Paulo Trade Finance Desk  

## 1. Executive Summary

This memorandum establishes the mandatory operational risk parameters and enhanced due diligence (EDD) protocols governing Virtual Asset Service Provider (VASPs) nested exposures originating from the Sao Paulo Trade Finance Desk. Recent regulatory alignment between the Central Bank of Brazil (*Banco Central do Brasil*) and international standard setters highlights systemic vulnerabilities regarding opaque transaction chains, where corporate trade finance clients utilize intermediary VASPs to settle cross-border import-export invoices. 

Beta Bank’s retrospective transaction monitoring identified an unmapped 34% increase in third-party fiat-to-crypto gateway settlements routed through correspondent accounts managed by the Sao Paulo desk. These pathways present significant non-compliance risks under FATF Recommendation 15 (Beneficial Ownership and Wire Transfers). This policy mandates immediate remediation, enforces strict counterparty transparency thresholds, and defines operational ownership to mitigate illicit finance exposure across LATAM corridors.

## 2. Operational Scope and Risk Baseline

The Sao Paulo Trade Finance Desk primarily services mid-to-large-cap agricultural exporters and industrial importers. Operational analysis indicates that certain corporate clients have integrated offshore VASPs—specifically unregulated or lightly regulated entities domiciled in Caribbean and European free-trade zones—into their supply chain payment waterfalls. These entities act as nested nodes, obscuring the ultimate originator and beneficiary of trade settlements.

The core risk exposures identified within the Sao Paulo desk operations comprise:
*   **Layered Ownership Structures:** Corporate clients leveraging VASP intermediary accounts to bypass direct SWIFT validation, substituting institutional transparency with decentralized or proprietary ledger settlements.
*   **Commodity Price Arbitrage:** Utilizing virtual assets to settle invoicing differentials, creating severe anti-money laundering (AML) blind spots regarding dual-use goods and sanctions evasion.
*   **Jurisdictional Mismatch:** Discrepancies between the stated port of entry in Brazil and the physical or digital domicile of the VASP liquidity provider.

To establish operational baselines, the following risk metrics and mandatory remediation thresholds are enacted effective immediately:

| Risk Parameter | Current Baseline (Q3 2026) | Mandatory Threshold / Limit | Operational Owner | Enforcement Date |
| :--- | :--- | :--- | :--- | :--- |
| **Nested VASP Exposure Ratio** | 14.2% of desk volume | Maximum 1.0% of total desk volume | Head of Trade Finance (BR) | 2026-12-01 |
| **Ultimate Beneficial Ownership (UBO) Verification** | 68% coverage | 100% verified to ultimate natural person | Senior AML Compliance Officer (LATAM) | 2026-11-30 |
| **Sanctions Screening Latency** | Real-time (Batch misses: 4.1%) | Sub-second API screening for all routing nodes | Global Financial Crime Operations | Immediate |
| **High-Risk VASP Account Offboarding** | Ad-hoc review cycle | Mandatory freeze within 48 hours of non-compliance | Regional Risk Director (Sao Paulo) | 2026-12-15 |

## 3. Mandatory Compliance and Operational Controls

Effective 2026-11-20, all trade finance transactions processed through the Sao Paulo desk involving a VASP in the payment chain must adhere to strict operational workflows. Front-office relationship managers are prohibited from onboarding or servicing any corporate entity that fails to disclose full payment routing paths down to the foundational depository institution.

Operational controls are partitioned into three distinct phases:

1.  **Pre-Trade Attestation:** Before issuing letters of credit (LCs) or processing documentary collections, the originating desk must capture the complete corporate chain. If a VASP is identified as a direct or indirect intermediary, the client must submit cryptographic proof-of-reserves and regulatory licensing certificates from a recognized FATF-compliant jurisdiction.
2.  **Transaction Monitoring Rules:** The transaction monitoring system (TMS) is updated with new typologies targeting rapid fiat conversion cycles following trade settlement. Any transaction where funds are converted to virtual assets within 72 hours of receipt from a Sao Paulo trade account triggers an automatic Level 2 compliance hold.
3.  **Counterparty Offboarding:** Accounts failing to provide verified UBO data for nested VASP partners within ten business days of formal notice will be restricted to outgoing liquidating transfers only, culminating in full account closure.

## 4. Governance, Audit, and Escalation Pathways

Governance of this policy rests jointly with the Regional Risk Directorate and the Enterprise Compliance Committee. Any deviation from the established exposure thresholds requires an immediate exception request approved in writing by both the Head of Operational Risk and the Chief Compliance Officer.

*   **Audit Trail Requirements:** All EDD files, VASP compliance assessments, and transactional sign-offs must be archived in the core compliance repository with immutable logging. Internal Audit will conduct a targeted sample review of Sao Paulo desk operations on a quarterly basis.
*   **Escalation Protocol:** Operational staff identifying suspicious obfuscation tactics by corporate clients must immediately route the file to the Financial Intelligence Unit (FIU) via the internal secure ticketing portal, bypassing standard supervisory chains to ensure uncompromised reporting. 

Failure to adhere to these operational mandates exposes Beta Bank to severe regulatory censure, potential correspondent banking termination, and personal liability for supervisory personnel. Compliance teams stationed in the Sao Paulo office must conduct daily reconciliations against the restricted VASP registry updated daily by Global Risk Intelligence.


## 5. Verified Control Annex
Audited control record BTB-2066 for Sao Paulo Trade Finance Desk (BR) mandates a binding operational reserve ceiling of 795 USD_million effective 2026-12-07.
