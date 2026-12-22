---
doc_id: "a67dfe15-8576-5348-9a44-4cdd18d0c138"
tenant_id: "beta_bank"
access_role: "analyst"
title: "High-Risk Jurisdiction Nostro Account De-Risking Memo — Warsaw CEE Corporate Book (BTB-2135)"
event_date: "2026-12-09"
country_iso2: "PL"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_135_correspondent_exit.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_correspondent_exit"
training_eligible: false
split_group: "test"
word_count: 777
content_sha256: "a71f833e73de5c202c0d5ea36cf353fcc92973b23ac9008e37aabb42200c5169"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2135"
---

# High-Risk Jurisdiction Nostro Account De-Risking Memo — Warsaw CEE Corporate Book (BTB-2135)

**Tenant:** beta_bank  
**Classification:** Internal Risk & Compliance — Analyst Tier  
**Date:** 2026-12-09  
**Author:** Head of CEE Correspondent Banking Risk  
**Target Audience:** Enterprise Risk Committee, Warsaw Operations Lead, AML Director  

---

## 1. Executive Summary and Scope

This memorandum outlines the mandatory de-risking timeline and operational parameters for high-risk jurisdiction nostro accounts linked to the Warsaw CEE Corporate Book under ticket BTB-2135. Following the quarterly risk appetite recalibration of 2026-Q4, beta_bank has identified unacceptable secondary sanctions exposure and structural AML vulnerabilities originating from inbound flows routed via non-FATF compliant correspondent entities in the Central and Eastern European (CEE) corridor.

The primary objective is the systematic wind-down of legacy nostro clearing channels domiciled in Poland, specifically targeting corporate tier-two counterparties operating in dual-use industrial sectors. Operational execution requires immediate transaction freezing, targeted customer outreach, and final account closures by 2027-02-15.

| Metric / Parameter | Baseline Value | Target Threshold | Operational Deadline |
| :--- | :--- | :--- | :--- |
| **Active Nostro Accounts (PL)** | 14 corridors | 0 corridors | 2027-02-15 |
| **Daily Clearing Volume** | EUR 42.5M | EUR 0.0M | 2027-01-30 |
| **KYC Refresh Backlog** | 38 entities | 0 entities | 2026-12-20 |
| **Escalated Alerts (SARs)** | 19 pending | 0 pending | 2026-12-15 |

---

## 2. Risk Driver Analysis and Jurisdictional Exposure

The Warsaw CEE Corporate Book houses legacy nostro arrangements that historically facilitated liquidity management for regional subsidiaries headquartered in border-adjacent jurisdictions. Recent transaction monitoring audits revealed critical vulnerabilities:

1. **Opaque Ultimate Beneficial Ownership (UBO):** Three primary corporate accounts clearing through the Warsaw branch exhibited layered ownership structures utilizing offshore trusts in non-cooperative jurisdictions, obscuring the identity of Politically Exposed Persons (PEPs).
2. **High-Risk Trade-Based Laundering (TBML):** Inbound payments for industrial machinery parts frequently mismatched bill-of-lading weights and value thresholds by more than 35%, triggering automated red flags for dual-use technology diversion.
3. **Jurisdictional Contagion:** Counterparties maintain active operational ties with entities currently designated under European Union and OFAC secondary sanctions regimes, exposing beta_bank’s central settlement accounts to severe regulatory penalty risks.

Failure to sever these correspondent links immediately exposes beta_bank to enforcement actions by the Polish Financial Supervision Authority (KNF) and potential exclusion from USD/EUR clearing systems.

---

## 3. Phased Execution and Operational Roadmap

Execution of BTB-2135 is partitioned into four distinct operational phases managed jointly by Warsaw Operations, Financial Crime Compliance (FCC), and Relationship Management leads.

### Phase I: Immediate Transaction Monitoring & Freezing (Completed by 2026-12-12)
* Warsaw Operations must apply manual review holds to all outbound wire transfers exceeding EUR 100,000 originating from the targeted corporate book.
* FCC Screening Team to re-run batch sanctions screening against updated consolidated lists for all 38 active entities within the scope of BTB-2135.

### Phase II: Formal Notice of Termination (Completed by 2026-12-19)
* Relationship Managers are instructed to issue formal 60-day contract termination notices to affected corporate clients.
* No extensions or bilateral waivers will be granted without unanimous sign-off from the Chief Risk Officer and Head of AML.

### Phase III: Residual Balance Repatriation (Target: 2027-01-31)
* Treasury Operations will calculate trapped liquidity, collateral margins, and overnight interest accruals.
* Remaining fiat balances will be returned exclusively to originating accounts via verified, name-matched SWIFT MT103 transfers, preventing third-party diversion.

### Phase IV: Account Closure and System Archival (Target: 2027-02-15)
* IT Systems Administrator to revoke operational entitlements for all Warsaw-based clearing profiles linked to BTB-2135.
* Compliance records, communication logs, and suspicious activity reports (SARs) to be migrated to the secure long-term regulatory archive with a 7-year retention lock.

---

## 4. Governance, Exceptions, and Action Items

Governance oversight for BTB-2135 is maintained via weekly emergency syncs chaired by the Head of CEE Correspondent Banking Risk. No manual overrides of the de-risking workflow are permitted without a formal Risk Exception Request filed through the enterprise governance portal.

### Immediate Action Items for Assigned Roles:
* **Warsaw Operations Lead:** Validate that all automated SWIFT MT202/MT103 routing rules for the targeted nostro accounts are disabled by close of business today.
* **FCC Investigation Lead:** Expedite the closure and filing of the 19 pending SARs noted in Section 1 no later than 2026-12-15.
* **Corporate Relationship Management Lead:** Deliver termination notices to Tier-1 counterparties in Warsaw by 2026-12-14 and log acknowledgment receipts in the core CRM system.

Non-compliance with these operational timelines will be escalated directly to the enterprise internal audit committee for immediate review.


## 5. Verified Control Annex
Audited control record BTB-2135 for Warsaw CEE Corporate Book (PL) mandates a binding operational reserve ceiling of 983.9 EUR_million effective 2026-12-08.
