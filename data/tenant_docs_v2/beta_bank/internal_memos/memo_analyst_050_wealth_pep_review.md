---
doc_id: "e036009d-0741-5634-933d-ae556adaa766"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Politically Exposed Person Enhanced Due Diligence Note — Frankfurt EUR Clearing Desk (BTB-2050)"
event_date: "2026-11-24"
country_iso2: "DE"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_050_wealth_pep_review.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_wealth_pep_review"
training_eligible: false
split_group: "dev"
word_count: 888
content_sha256: "ae59753885d17eccc61c5b6472d725bc14336e74a36a547324ad428f765295a5"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2050"
---

# Politically Exposed Person Enhanced Due Diligence Note — Frankfurt EUR Clearing Desk (BTB-2050)

**Tenant:** beta_bank  
**Security Classification:** Analyst  
**Date:** 2026-11-24  
**Operational Unit:** Frankfurt EUR Clearing Desk (DE)  
**Reference:** BTB-2050  
**Author:** Head of AML Compliance, Frankfurt Branch  

---

## 1. Executive Summary and Scope

This Enhanced Due Diligence (EDD) note evaluates the ongoing clearing relationship and transaction profile for corporate entity *Vostok Industrial Logistics GmbH* (Registry: HRB 114220, Frankfurt am Main), mapped under internal account identifier `BTB-2050`. The review was triggered by a periodic risk re-rating following the identification of a direct beneficial owner who qualifies as a Politically Exposed Person (PEP) under the German Money Laundering Act (*Geldwäschegesetz* - GwG). 

The Frankfurt EUR Clearing Desk provides high-volume TARGET2 and EBA STEP2 settlement services for this entity. Given the velocity of capital movements, the jurisdictional exposure to Central and Eastern European trade corridors, and the PEP status of the ultimate beneficial owner, this note establishes mandatory operational controls, transaction monitoring thresholds, and review cadences to mitigate financial crime and sanctions evasion risks.

---

## 2. Beneficial Ownership and PEP Attribution

Due diligence investigations conducted by the Frankfurt AML Operations unit confirmed that 51% of the voting shares in *Vostok Industrial Logistics GmbH* are held via a Cyprus-registered holding vehicle (*Caspian Holdings Ltd.*) by Mr. Alexei Volkov. 

Mr. Volkov was appointed as a Deputy Minister of Regional Infrastructure for a non-EU jurisdiction between 2018 and 2023. Under current beta_bank risk matrices and the European Banking Authority (EBA) guidelines, foreign PEP classifications endure for a minimum of 12 months post-office departure, placing Mr. Volkov under active PEP oversight until at least January 2024. However, due to ongoing advisory board appointments tied to state-backed logistics infrastructure in contiguous CIS jurisdictions, the Frankfurt Compliance Committee has designated the relationship as "High Risk - Indefinite PEP Oversight."

| Entity / Individual | Role / Connection | Jurisdiction | Risk Classification | Verification Source |
| :--- | :--- | :--- | :--- | :--- |
| *Vostok Industrial Logistics GmbH* | Direct Account Holder (BTB-2050) | Germany (DE) | High Risk | Handelsregister (HRB 114220) |
| *Caspian Holdings Ltd.* | Intermediate Parent | Cyprus (CY) | High Risk | Corporate Registry Extract, apostilled |
| Alexei Volkov | Ultimate Beneficial Owner (51%) | Non-EU | Severe Risk (PEP) | Diplomatic source check, World-Check ID 99421 |
| Elena Volkova | Managing Director (No ownership) | Germany (DE) | Medium Risk | Passport verification, Residence permit DE |

Source of wealth verification rests on documented privatization proceeds from industrial assets divested in 2016, supported by audited tax returns and Tier-1 banking reference letters. No direct nexus to active sanctioned entities has been identified; however, secondary exposure vectors remain elevated.

---

## 3. Transaction Profile and Clearing Desk Risk Vectors

The Frankfurt EUR Clearing Desk processes an average of EUR 42 million monthly across account `BTB-2050`. The operational profile is characterized by frequent inbound commercial payments from jurisdictions adjacent to high-risk sanctions zones, followed by rapid outbound multi-leg TARGET2 transfers to industrial equipment manufacturers in Western Europe.

Specific operational vulnerabilities identified by the Transaction Monitoring Unit include:
*   **Layering via Intermediary Accounts:** Inbound flows frequently originate from non-transparent corporate vehicles domiciled in low-tax jurisdictions, obscuring the original source of commercial payment.
*   **High-Velocity Settlement:** Average dwell time of funds within account `BTB-2050` is under 18 hours, reducing the operational window for manual intervention by clearing analysts during business hours.
*   **Dual-Use Goods Exposure:** Invoice descriptions reference heavy machinery components that require ongoing dual-use screening against EU Regulation 2021/821 to prevent circumvention of trade restrictions.

---

## 4. Risk Mitigation, Thresholds, and Action Plan

To maintain the clearing relationship within acceptable risk appetite limits, the Frankfurt EUR Clearing Desk must enforce the controls outlined below effective immediately.

| Control Measure | Parameter / Threshold | Operational Owner | Review Frequency |
| :--- | :--- | :--- | :--- |
| Automated Transaction Hold | Inbound/Outbound transfers > EUR 500,000 | EUR Clearing Desk Supervisor | Real-time (Pre-settlement) |
| PEP Screening Refresh | Real-time watchlist monitoring | AML Operations Analyst | Continuous (24/7 automated) |
| Source of Funds Documentation | Required for all cash injections > EUR 250,000 | Senior Relationship Manager | Per transaction occurrence |
| Full-File Compliance Review | Account re-certification and PEP audit | Head of AML Compliance, Frankfurt | Semi-annual |

### Operational Instructions for Desk Staff:
1.  **Manual Holds:** Any TARGET2 message routed through `BTB-2050` involving counterparties in jurisdictions with FATF increased monitoring must be manually suspended and referred to the Compliance Clearing Queue.
2.  **Escalation Protocol:** If beneficial ownership changes or new legal proceedings against Mr. Volkov emerge in open-source intelligence feeds, the Senior Relationship Manager must be notified within two hours, and the account subjected to immediate freeze pending review.
3.  **Documentation Retention:** All commercial invoices, shipping bills of lading, and customs declarations corresponding to outbound clearings exceeding EUR 100,000 must be uploaded to the core compliance repository within 48 hours of settlement.

Failure to adhere to these operational mandates will result in immediate suspension of clearing privileges for account `BTB-2050` and mandatory escalation to the Group Risk Committee.


## 5. Verified Control Annex
Audited control record BTB-2050 for Frankfurt EUR Clearing Desk (DE) mandates a binding operational reserve ceiling of 467 EUR_million effective 2026-11-19.
