---
doc_id: "aef8c049-79a7-5e53-8bd8-2885fa34ab7d"
tenant_id: "beta_bank"
access_role: "public"
title: "Politically Exposed Person Enhanced Due Diligence Note — Frankfurt EUR Clearing Desk (BTB-2140)"
event_date: "2026-11-14"
country_iso2: "DE"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_public_140_wealth_pep_review.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_wealth_pep_review"
training_eligible: false
split_group: "dev"
word_count: 782
content_sha256: "f6134c595c881971c975d8bffb14dce0bffc0f19cfe31f48ca52aeff9641cdec"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2140"
---

# Politically Exposed Person Enhanced Due Diligence Note — Frankfurt EUR Clearing Desk (BTB-2140)

**Tenant:** beta_bank  
**Security Classification:** Public  
**Date:** 2026-11-14  
**Target Entity:** Apex Industrial Holdings S.A. (Ultimate Beneficial Owner: Viktor Petrov)  
**Jurisdiction:** Frankfurt, Germany (EUR Clearing Desk)  
**Reference ID:** BTB-2140  
**Authors:** Senior AML Compliance Officer, Frankfurt Operations; Head of Credit Risk, European Clearing  

---

## 1. Executive Summary and Engagement Background

This Enhanced Due Diligence (EDD) note reviews the risk profile and transaction flows associated with tenant `beta_bank`'s institutional client, Apex Industrial Holdings S.A., managed via the Frankfurt EUR Clearing Desk. The Ultimate Beneficial Owner (UBO), Viktor Petrov, has been identified as a Tier-1 Politically Exposed Person (PEP) following his appointment to the Energy Security Council of a non-EEA jurisdiction in Q3 2026. 

Given the high-velocity nature of EUR-denominated Target2 and SEPA clearing operations executed through the Frankfurt branch, this review evaluates source-of-wealth verifications, sanctions exposure, transactional thresholds, and residual counterparty risk. The objective is to establish mandatory operational controls, monitoring thresholds, and clearing limits to maintain compliance with German Banking Act (KWG) and European Anti-Money Laundering Directive (AMLD6) mandates.

---

## 2. Beneficial Ownership and Source of Wealth Verification

Apex Industrial Holdings S.A. is incorporated in Luxembourg with operational subsidiaries spanning heavy engineering, logistics, and commodity trading across Central and Eastern Europe. Viktor Petrov holds a 74.5% controlling voting interest through a tiered holding structure. 

| Entity / Individual | Role / Relationship | Jurisdiction | Verification Status | Source of Documentation |
| :--- | :--- | :--- | :--- | :--- |
| Viktor Petrov | Ultimate Beneficial Owner (74.5%) / PEP | Non-EEA | Verified | Certified Passport, Official Gazette Appointment Notice |
| Apex Industrial Holdings S.A. | Direct Counterparty / Account Holder | Luxembourg | Verified | Commercial Register Extract, Certified Articles of Incorporation |
| Meridian Logistics GmbH | Operating Subsidiary | Germany | Verified | Handelsregister (HRB 114522), Annual Audited Accounts (2025) |
| East European Resources Ltd | Joint Venture Partner | Cyprus | Restricted | Pending UBO Tier-2 Source Verification |

The source of wealth has been mapped to industrial privatizations finalized between 1998 and 2008, alongside ongoing dividend distributions from Meridian Logistics GmbH. Independent forensic accounting reviews conducted by external auditors confirm that corporate dividends are channeled through regulated Tier-1 banking institutions in Frankfurt and Vienna. No direct nexus to sanctioned entities or blocked persons has been identified via automated screening against OFAC, EU, and UK consolidated lists as of 2026-11-14.

---

## 3. Clearing Desk Risk Assessment and Transaction Monitoring

The Frankfurt EUR Clearing Desk processes an average daily volume of EUR 45 million to EUR 120 million for `beta_bank` under the Apex Industrial Holdings S.A. mandate. The risk profile is categorized as **High** due to cross-border cash sweeps, high-frequency settlement obligations, and proximity to state-affiliated entities in the UBO's home jurisdiction.

To mitigate exposure to illicit financial flows, bribery, and corruption risks associated with PEP involvement, the following operational controls are enforced on the Frankfurt clearing infrastructure:

*   **Intraday Liquidity Cap:** Maximum net debit cap restricted to EUR 75 million per settlement cycle.
*   **Automated Alert Thresholds:** Any single inbound or outbound transfer exceeding EUR 1,000,000 triggers an immediate hold pending manual AML sign-off.
*   **Prohibited Counterparty Jurisdictions:** Instant rejection of clearing instructions involving correspondent banks domiciled in FATF black-listed or grey-listed jurisdictions, irrespective of underlying trade documentation.
*   **Secondary Review Mandate:** All transactions involving state-owned enterprises (SOEs) in the UBO's operating region require dual-authorization by the Senior AML Compliance Officer and the Head of Operations, Frankfurt.

---

## 4. Action Plan and Governance Sign-Off

Continued maintenance of the EUR clearing facility for `beta_bank` under reference BTB-2140 is contingent upon strict adherence to the remediation milestones outlined below. Failure to meet these operational requirements will result in immediate suspension of Target2 clearing privileges for the target entity.

| Milestone ID | Action Item | Responsible Role | Target Completion Date |
| :--- | :--- | :--- | :--- |
| M-01 | Implement hard stop on unverified beneficiary accounts in EUR clearing profile | Senior AML Compliance Officer | 2026-11-21 |
| M-02 | Complete independent audit of East European Resources Ltd ownership chain | Head of Credit Risk, European Clearing | 2026-12-15 |
| M-03 | Conduct annual on-site compliance review of `beta_bank` Frankfurt onboarding files | Lead Compliance Auditor, DE | 2027-02-14 |

### Approvals
*   **Senior AML Compliance Officer, Frankfurt Operations** — *Approved electronically on 2026-11-14*
*   **Head of Credit Risk, European Clearing** — *Approved electronically on 2026-11-14*


## 5. Verified Control Annex
Audited control record BTB-2140 for Frankfurt EUR Clearing Desk (DE) mandates a binding operational reserve ceiling of 604 EUR_million effective 2026-12-01.
