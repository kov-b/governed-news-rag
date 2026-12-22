---
doc_id: "4242364c-fae0-5f1f-ae6e-54cf5dcae05f"
tenant_id: "beta_bank"
access_role: "public"
title: "High-Risk Jurisdiction Nostro Account De-Risking Memo — Warsaw CEE Corporate Book (BTB-2075)"
event_date: "2026-12-09"
country_iso2: "PL"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_public_075_correspondent_exit.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_correspondent_exit"
training_eligible: false
split_group: "test"
word_count: 895
content_sha256: "77ddf2ab1be5fdbd4bcd8cb5558750623a3fabc380c639a902000d368e26a345"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2075"
---

# High-Risk Jurisdiction Nostro Account De-Risking Memo — Warsaw CEE Corporate Book (BTB-2075)

**Tenant:** beta_bank  
**Classification:** Public  
**Date:** 2026-12-09  
**Author:** Head of CEE Financial Crime Compliance  
**Target Audience:** Enterprise Risk Committee, Regional Executive Committee (Warsaw Branch)  

---

## 1. Executive Summary and Scope

This memorandum outlines the mandatory de-risking protocol for selected high-risk jurisdiction nostro accounts linked to the Warsaw CEE Corporate Book (`BTB-2075`). Recent regulatory examinations by the Polish Financial Supervision Authority (KNF) and internal transaction monitoring alerts indicate an unacceptable concentration of cross-border payment flows originating from non-cooperative jurisdictions and high-risk third countries. 

Beta Bank’s Warsaw branch operates as the primary clearing hub for Central and Eastern European corporate entities. Within this book, a subset of legacy correspondent banking relationships and associated nostro clearing accounts lack the requisite end-to-end transparency demanded by updated European Banking Authority (EBA) guidelines on counterparty credit risk and anti-money laundering (AML). 

To protect beta_bank from severe regulatory penalties, systemic sanctions exposure, and correspondent banking termination, immediate phased de-risking of specific nostro corridors is required. This document establishes the operational parameters, risk thresholds, impacted entity profiles, and execution timelines for the remediation project.

---

## 2. Risk Assessment and Exposure Analysis

An exhaustive review of the Warsaw CEE Corporate Book completed on 2026-12-01 identified structural vulnerabilities across three key operational dimensions:

*   **Beneficial Ownership Obfuscation:** Multiple corporate accounts routing through the Warsaw nostro infrastructure utilize multi-tiered holding structures in offshore financial centers, preventing definitive identification of Ultimate Beneficial Owners (UBOs) exceeding the 25% ownership threshold.
*   **High-Risk Corridor Concentration:** Outbound and inbound payment traffic involving jurisdictions listed on the FATF grey/black lists and EU high-risk third-country lists grew by 34% year-over-year, significantly outpacing the risk appetite set in the beta_bank Enterprise Risk Framework.
*   **Socio-Political Sanctions Evasion Proxies:** Transaction monitoring identified circular fund movements and anomalous invoicing patterns indicative of potential trade-based money laundering (TBML) aimed at bypassing sectoral trade restrictions.

Failure to sever or severely restrict these nostro pathways exposes beta_bank to direct enforcement actions, potential loss of USD/EUR clearing privileges, and severe reputational damage within the European clearing ecosystem.

| Metric / Indicator | Baseline Value (Q3 2026) | Target Threshold | Variance / Required Delta |
| :--- | :--- | :--- | :--- |
| **High-Risk Nostro Volume** | €412M monthly throughput | €0.00 | 100% reduction via account closure |
| **KYC Refresh Backlog** | 142 corporate entities | 0 entities | 100% remediation or offboarding |
| **UBO Verification Ratio** | 78% fully resolved | 100% resolution | +22% mandatory compliance clearance |
| **PEP/Sanctions Hit Queue** | 4.2 days average dwell time | < 24 hours | 75% operational speed improvement |

---

## 3. Phased De-Risking and Execution Plan

The de-risking of the Warsaw CEE Corporate Book will be executed across four distinct phases to ensure orderly wind-down, minimize operational friction, and maintain legal defensibility against wrongful termination claims.

### Phase 1: Freeze and Enhanced Due Diligence (EDD) (Days 1–15)
*   Implement a temporary administrative freeze on all outbound payment instructions originating from the targeted high-risk nostro sub-accounts.
*   Issue formal information requests to affected corporate clients requiring full disclosure of source of wealth, source of funds, and immediate downstream beneficiaries.

### Phase 2: Client Communication and Notice Period (Days 16–45)
*   Deliver formal notices of account termination in strict accordance with the General Business Conditions governing the Warsaw CEE branch.
*   Provide a 30-day window for clients to designate alternative banking arrangements for legitimate trade balances, subject to rigorous manual transaction review.

### Phase 3: Balances Liquidation and Account Closure (Days 46–75)
*   Transfer remaining positive fiat balances via supervised SWIFT MT103 transfers to verified accounts held in the client's home jurisdiction or EEA-regulated institutions.
*   Officially close the nostro sub-accounts within the beta_bank core ledger and archive associated AML monitoring profiles in compliance with data retention laws.

### Phase 4: Post-Execution Audit and Regulatory Reporting (Days 76–90)
*   Submit a comprehensive closure report to the KNF and internal Audit Committee detailing offboarded volumes, retained funds, and escalated suspicious transaction reports (STRs).

---

## 4. Governance, Ownership, and Next Steps

Execution of `BTB-2075` requires cross-functional coordination between legal, compliance, operations, and commercial relationship management. To ensure accountability, specific operational ownership has been assigned below.

| Role Title | Operational Responsibility | Action Item & Deadline |
| :--- | :--- | :--- |
| **Head of CEE Financial Crime Compliance** | Overall project governance and regulatory liaison | Finalize regulatory notification package by 2026-12-15 |
| **Warsaw Branch Operations Manager** | Nostro freeze implementation and fund repatriation | Execute payment blocks and SWIFT routing updates by 2026-12-20 |
| **Head of Corporate Relationship Management** | Client communication and termination notice delivery | Dispatch formal de-risking notices by 2026-12-22 |
| **Enterprise Legal Counsel** | Dispute management and contract enforcement review | Clear client offboarding terms by 2026-12-18 |

**Immediate Next Steps:**  
The Enterprise Risk Committee must formally ratify this memorandum during the emergency session scheduled for 2026-12-10. Upon approval, the Warsaw Branch Operations Manager will initiate Phase 1 operational freezes immediately. No exceptions or bilateral waivers will be granted without unanimous written consent from the Chief Risk Officer and Head of Financial Crime Compliance.


## 5. Verified Control Annex
Audited control record BTB-2075 for Warsaw CEE Corporate Book (PL) mandates a binding operational reserve ceiling of 939.6 EUR_million effective 2026-11-26.
