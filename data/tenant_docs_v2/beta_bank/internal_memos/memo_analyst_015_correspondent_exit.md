---
doc_id: "d90d4407-a1a1-55bf-9c9d-e36e4721e1a1"
tenant_id: "beta_bank"
access_role: "analyst"
title: "High-Risk Jurisdiction Nostro Account De-Risking Memo — Warsaw CEE Corporate Book (BTB-2015)"
event_date: "2026-12-09"
country_iso2: "PL"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_015_correspondent_exit.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_correspondent_exit"
training_eligible: false
split_group: "test"
word_count: 786
content_sha256: "8864a3cdc54ed0cd7c2e18150f0875e0e632d3914c1951c3420fd0b7f63657a5"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2015"
---

# High-Risk Jurisdiction Nostro Account De-Risking Memo — Warsaw CEE Corporate Book (BTB-2015)

**Tenant:** beta_bank  
**Classification:** Internal Risk & Compliance — Analyst Tier  
**Date:** 2026-12-09  
**Author:** Regional AML Operations & Correspondent Banking Risk Unit  
**Target Entity:** Beta Bank S.A. (Warsaw Branch) — Central and Eastern Europe (CEE) Corporate Banking Division  

---

## 1. Executive Summary & Context

Following the 2026 Comprehensive Enterprise Risk Assessment (CERA) and recent supervisory feedback from the Polish Financial Supervision Authority (KNF) regarding cross-border payment flows originating from high-risk third jurisdictions, Beta Bank’s Enterprise Risk Committee has mandated the immediate de-risking of select non-standard Nostro accounts domiciled within the Warsaw CEE Corporate Book. 

The scope of this memo is restricted to account portfolio `BTB-2015`, which services tier-2 and tier-3 corporate entities channeling liquidity through Central and Eastern European corridors—specifically involving trade finance counterparties operating in the broader CIS periphery and non-FATF compliant jurisdictions. Due to escalating AML/CFT vulnerabilities, opacity of ultimate beneficial ownership (UBO), and elevated sanctions evasion vectors via regional shell companies, traditional enhanced due diligence (EDD) has proven insufficient. 

This memo outlines the operational phase-out schedule, mandatory risk mitigation controls, and immediate account restriction protocols effective immediately.

| Metric / Parameter | Operational Value |
| :--- | :--- |
| **Target Portfolio ID** | BTB-2015 (Warsaw CEE Corporate Book) |
| **Total Active Nostro Accounts** | 14 |
| **Aggregate Daily Volume** | EUR 42.5M (Trailing 90-Day Average) |
| **High-Risk Jurisdictions Involved** | Jurisdiction A, Jurisdiction B, Jurisdiction C |
| **Mandatory Exit Completion Date** | 2027-03-31 |
| **Designated Operations Lead** | Head of CEE Correspondent Banking Operations |

---

## 2. Risk Driver Analysis & Jurisdictional Exposure

The Warsaw CEE Corporate Book acts as a primary gateway for inbound liquidity from Eastern European markets. Portfolio `BTB-2015` exhibits systemic structural risks that violate Beta Bank’s updated Global Correspondent Banking Risk Appetite Statement (GCBR-2026-V4).

* **UBO Layering and Pass-Through Volumes:** 68% of accounts in `BTB-2015` function primarily as pass-through vehicles. Funds are received from high-risk jurisdictions and immediately re-routed to Western European entities without clear underlying commercial justification or verifiable trade documentation.
* **Inadequate Source of Wealth Verification:** Historical onboarding files managed by the Warsaw regional desk lack sufficient documentation regarding the source of funds for 9 out of 14 corporate parents, relying instead on unverified self-attestations.
* **Sanctions Evasion Indicators:** Automated transaction monitoring (TM) rules flagged 41 suspicious alerts in Q3 2026 alone, characterized by "nested" correspondent banking structures, fragmented wire values designed to evade threshold reporting, and frequent use of intermediary banks in non-cooperative jurisdictions.

---

## 3. Operational De-Risking & Phased Exit Protocol

To ensure orderly wind-down without triggering systemic liquidity shocks for legitimate commercial clients while insulating Beta Bank from regulatory enforcement actions, execution will follow a strict three-tier timeline managed by the Warsaw Operations and Compliance teams.

| Phase | Timeline | Operational Actions & Restrictions | Account Owner |
| :--- | :--- | :--- | :--- |
| **Phase I: Immediate Freeze** | 2026-12-09 to 2026-12-23 | Place manual compliance holds on all outbound wires exceeding EUR 50,000. Require pre-clearance documentation (bills of lading, tax certificates) for every transaction. | Regional AML Compliance Lead |
| **Phase II: Notice of Termination** | 2026-12-24 to 2027-01-31 | Issue formal 60-day account closure notices to all 14 corporate clients in `BTB-2015`. Prohibit new inbound deposits and mandate settlement of outstanding trade finance commitments. | Head of CEE Relationship Management |
| **Phase III: Final Liquidation** | 2027-02-01 to 2027-03-31 | Sweep remaining balances, issue cashier's cheques or wire returns to verified origin accounts, and formally archive digital and physical KYC dossiers. | Warsaw Branch Operations Manager |

---

## 4. Governance, Escalation, and Reporting

Execution of the `BTB-2015` de-risking plan requires rigorous cross-functional oversight to mitigate litigation risk and ensure regulatory compliance with Polish banking law and EU AML Directives.

* **Exception Handling:** No extensions or waivers to the Phase III exit date (2027-03-31) will be granted unless authorized via unanimous written approval by the Global Head of Financial Crime Compliance and the Chief Risk Officer. Any unauthorized retention of accounts will trigger an automatic internal audit review.
* **Regulatory Liaison:** The Warsaw Compliance Officer is responsible for submitting weekly status reports to the KNF detailing the progress of account closures, residual balance figures, and any suspicious activity reports (SARs/STRs) filed during the wind-down period.
* **Record Retention:** All KYC files, transaction histories, and correspondence related to the de-risking of `BTB-2015` must be retained in the secure compliance archive for a minimum of 7 years post-account closure.


## 5. Verified Control Annex
Audited control record BTB-2015 for Warsaw CEE Corporate Book (PL) mandates a binding operational reserve ceiling of 756.1 EUR_million effective 2026-12-06.
