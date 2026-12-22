---
doc_id: "dbf8b467-e9e2-5c53-b465-b62242952489"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Complex Offshore UBO Beneficial Ownership Review — Warsaw CEE Corporate Book (BTB-2065)"
event_date: "2026-12-09"
country_iso2: "PL"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_065_kyc_beneficial_own.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_kyc_beneficial_owner"
training_eligible: false
split_group: "test"
word_count: 861
content_sha256: "31e99b419fa3eff9a4a6133ddfb6d8b63e78a1dc6dec0ed51ab86931e23d31cc"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2065"
---

# Complex Offshore UBO Beneficial Ownership Review — Warsaw CEE Corporate Book (BTB-2065)

**Tenant:** beta_bank  
**Classification:** Internal Risk & Compliance — Analyst Eyes Only  
**Date:** 2026-12-09  
**Author:** CEE Regional AML Operations Lead, Warsaw Hub  
**Target Entity:** Nova Horizon CEE Sp. z o.o. (Internal ID: PL-CORP-8821)  

---

## 1. Executive Summary & Trigger Event

This memorandum documents an urgent Enhanced Due Diligence (EDD) review triggered by a scheduled multi-jurisdictional event within the Warsaw CEE Corporate Book. Nova Horizon CEE Sp. z o.o. (hereafter "Nova CEE"), a primary corporate client holding active credit lines totaling EUR 45M, submitted structural change notifications involving tiered offshore holding entities in the British Virgin Islands (BVI), Cyprus, and Luxembourg. 

The transaction and ownership restructuring masks the ultimate beneficial ownership (UBO) threshold via a complex network of discretionary trusts and non-voting preference shares. Under current Polish AML regulations (Act of 1 March 2002 on Counteracting Money Laundering and Terrorist Financing) and beta_bank internal risk parameters, this structure presents a high residual risk profile requiring immediate containment, source of wealth verification, and legal validation before debt rollover scheduled for Q1 2027.

---

## 2. Ownership Chain & Structural Complexity Analysis

The historical ownership of Nova CEE was a direct 100% subsidiary of a Luxembourg S.a.r.l., which was easily verifiable against local commercial registries. The newly notified structure introduces opacity through a multi-layered offshore cascade designed to dilute direct voting control while preserving economic entitlement.

| Tier | Entity Name | Jurisdiction | Legal Form | Declared UBO / Control Mechanism | Risk Rating |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Tier 1 | Nova Horizon CEE Sp. z o.o. | Poland | Sp. z o.o. (LLC) | Operating Entity (Direct borrower) | Medium |
| Tier 2 | Horizon Holdings S.a.r.l. | Luxembourg | S.a.r.l. | Intermediate Holding; 100% voting shares | Medium |
| Tier 3 | Levant Investments Ltd. | Limassol, Cyprus | Private Ltd. | Intermediate Holding; Management contract holder | High |
| Tier 4 | Meridian Apex Trust | Tortola, BVI | Discretionary Trust | Ultimate Holder; 78% economic interest via Trustee | **Critical** |

The introduction of Meridian Apex Trust at Tier 4 severs the clear line of sight required under beta_bank’s Global PEP and Sanctions Screening standards. The trust deed indicates that the settlor is a politically exposed person (PEP) from a non-FATF compliant jurisdiction, though direct legal title rests with a professional corporate trustee based in Tortola.

---

## 3. Identified Risk Vectors & Compliance Gaps

Three primary risk vectors have been isolated by the Warsaw Hub financial crime compliance team:

1. **UBO Obfuscation & Threshold Evasion:** While direct statutory ownership at the Polish operating level appears compliant, the issuance of non-voting Class B preference shares at the Cyprus Tier 3 level transfers 78% of dividend rights away from the registered holding company to an unverified foundation in the UAE. This evades the 25% ownership threshold reporting mandated by the Polish Central Register of Beneficial Owners (CRBR).
2. **Unverified Source of Wealth (SoW):** The capital injections totaling EUR 18M slated for the Warsaw entity's Q1 expansion originate from a Swiss subsidiary of the BVI trust, with no clear audit trail linking the funds to legitimate commercial operations or audited accounts.
3. **Regulatory Discrepancy:** The beneficial ownership filing submitted to the Polish Ministry of Finance via the CRBR portal lists the Cyprus resident director as the UBO due to nominal voting control, omitting the BVI discretionary trust beneficiaries entirely. This constitutes a direct regulatory reporting breach under Polish AML enforcement guidelines.

---

## 4. Required Action Plan & Remediation Deadlines

To mitigate regulatory exposure and prevent breach of internal credit covenants, the following actions are mandated. Operational owners must execute these tasks strictly within the stipulated timeframes.

| Milestone ID | Action Item | Required Evidence / Deliverable | Owner Role | Target Date |
| :--- | :--- | :--- | :--- | :--- |
| ACT-01 | Issue formal Information Request (RFI) to client for certified Trust Deed and Letter of Wishes. | Executed RFI logged in core compliance tracking tool. | Senior AML KYC Analyst | 2026-12-16 |
| ACT-02 | Conduct independent forensic accounting review of Tier 3 and Tier 4 capital flows. | Forensic SoW Report approved by Regional Risk Head. | Financial Crime Investigations Lead | 2026-12-23 |
| ACT-03 | Escalate PEP settlor findings to Group Sanctions & Reputational Risk Committee. | Committee minutes and risk acceptance sign-off. | Head of CEE Compliance | 2027-01-08 |
| ACT-04 | Freeze credit facility disbursements pending mandatory CRBR registry amendment by client. | Updated CRBR registry extract showing accurate UBO disclosure. | Corporate Relationship Manager | 2027-01-15 |

Failure to complete ACT-01 through ACT-04 within the designated windows will result in the immediate initiation of client offboarding procedures and mandatory suspicious transaction reporting (STR) to the General Inspector of Financial Information (GIIF) in Warsaw.

---
*End of Memorandum — beta_bank CEE Compliance Operations*


## 5. Verified Control Annex
Audited control record BTB-2065 for Warsaw CEE Corporate Book (PL) mandates a binding operational reserve ceiling of 572.8 EUR_million effective 2026-11-30.
