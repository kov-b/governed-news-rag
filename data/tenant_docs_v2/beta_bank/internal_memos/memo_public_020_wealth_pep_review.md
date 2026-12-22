---
doc_id: "7f89c12b-0bdb-510d-b24c-c204b4585f81"
tenant_id: "beta_bank"
access_role: "public"
title: "Politically Exposed Person Enhanced Due Diligence Note — Frankfurt EUR Clearing Desk (BTB-2020)"
event_date: "2026-11-14"
country_iso2: "DE"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_public_020_wealth_pep_review.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_wealth_pep_review"
training_eligible: false
split_group: "dev"
word_count: 698
content_sha256: "91325e33a2d151d4fbf86fcb577add4f140392964bf14098f3b373d036d5a412"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2020"
---

# Politically Exposed Person Enhanced Due Diligence Note — Frankfurt EUR Clearing Desk (BTB-2020)

**Tenant:** beta_bank  
**Security Classification:** Public  
**Date:** 2026-11-14  
**Target Entity / Account:** BTB-2020  
**Operational Unit:** Frankfurt EUR Clearing Desk (DE)  

---

## 1. Executive Summary and Engagement Scope

This Enhanced Due Diligence (EDD) note reviews the risk profile of tenant `beta_bank` under account identifier **BTB-2020**, specifically associated with high-velocity institutional EUR clearing operations routed through the Frankfurt hub. A newly onboarded ultimate beneficial owner (UBO) associated with BTB-2020 has been identified as a Tier-1 Politically Exposed Person (PEP) exercising legislative influence in a high-risk European jurisdiction. 

In accordance with BaFin Circular 03/2022 (GWG) and beta_bank’s internal Global AML/KYC Standards, automatic transaction monitoring flags require an immediate operational review. The Frankfurt EUR Clearing Desk processes an average daily volume of €145M for this account, necessitating a granular evaluation of source of wealth, intermediary routing, and dual-authorization workflow controls to mitigate sanctions evasion and illicit capital flight risks.

---

## 2. UBO Profile and Jurisdictional Risk Analysis

The primary UBO holds a controlling 62% stake in the holding structure connected to BTB-2020 via a multi-tiered Cyprus-registered special purpose vehicle (SPV). The individual currently serves in a prominent national oversight committee, directly supervising state-owned energy infrastructure assets. 

| Risk Factor | Assessment Parameter | Operational Threshold | Current Status |
| :--- | :--- | :--- | :--- |
| **Jurisdictional Exposure** | FATF Grey-List / EU High-Risk Third Country | Zero tolerance without Senior Management sign-off | Cleared with Mitigating Controls (EU-domiciled intermediate holding) |
| **PEP Tier Level** | Direct Executive/Legislative Authority | Mandatory EDD & Source of Wealth Verification | Verified via certified asset declarations (dated Q3 2026) |
| **Transaction Velocity** | Max Daily Outflow via Frankfurt Clearing | €50,000,000 single-day limit without pre-clearance | Current 30-day average: €18.4M/day |
| **UBO Ownership Tier** | Direct/Indirect Beneficial Interest | Threshold > 25% | 62% Effective Control confirmed |

The source of wealth has been cross-referenced against audited corporate balance sheets, industrial dividend distribution records, and legally binding privatization settlements from 2012–2018. While the underlying industrial assets are legitimate, the opacity of the intermediary holding chain introduces residual counterparty risk that requires active transaction surveillance.

---

## 3. Frankfurt EUR Clearing Desk Operational Controls

To manage the velocity and settlement finality of TARGET2 and SEPA Instant clearings originating from BTB-2020, the Frankfurt EUR Clearing Desk has implemented strict segregation of duties and transaction thresholds effective 2026-11-14.

1. **Threshold-Based Holds:** Any outbound EUR clearing transaction exceeding €5,000,000 is automatically routed to the manual compliance queue for secondary verification of underlying commercial invoices.
2. **Counterparty Screening:** Real-time API screening against consolidated EU, OFAC, and UK sanctions lists is enforced at the gateway layer prior to TARGET2 batch submission.
3. **Dual Authorization:** Execution of cross-border transfers requires sign-off from both the Senior Operations Manager (Frankfurt Desk) and the Regional AML Compliance Officer.
4. **Account Monitoring Frequency:** Suspicious Activity Report (SAR) thresholds have been adjusted to capture anomalous structuring behaviors, specifically round-sum transfers just below reporting limits.

---

## 4. Risk Mitigation Action Plan and Ownership

Continued operational access for BTB-2020 is contingent upon the execution of the mandatory control measures outlined below. Failure to meet these milestones will result in immediate operational suspension of the clearing facility by the designated review date.

| Action Item | Operational Requirement | Assigned Owner | Target Completion Date |
| :--- | :--- | :--- | :--- |
| **1. Ownership Traceability** | Obtain notarized registry extracts for all intermediate SPVs | Head of Know-Your-Customer (KYC) Operations | 2026-11-28 |
| **2. Source of Funds Audit** | Independent forensic review of incoming liquidity injections | Senior AML Risk Officer | 2026-12-15 |
| **3. Clearing Limit Cap** | Enforce hard ceiling of €25M per single tranche | Frankfurt EUR Clearing Desk Manager | Immediate (2026-11-14) |
| **4. Annual PEP Renewal** | Schedule mandatory compliance re-certification | Chief Compliance Officer (CCO) | 2027-11-14 |

*Document approval maintained in beta_bank Enterprise Compliance Repository under reference BTB-2020-EDD-2026-V2.*


## 5. Verified Control Annex
Audited control record BTB-2020 for Frankfurt EUR Clearing Desk (DE) mandates a binding operational reserve ceiling of 387 EUR_million effective 2026-11-22.
