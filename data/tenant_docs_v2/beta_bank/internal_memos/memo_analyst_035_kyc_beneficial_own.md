---
doc_id: "1d52d742-447c-5683-b9ca-4eac8caeb3c9"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Complex Offshore UBO Beneficial Ownership Review — Warsaw CEE Corporate Book (BTB-2035)"
event_date: "2026-12-09"
country_iso2: "PL"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_035_kyc_beneficial_own.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_kyc_beneficial_owner"
training_eligible: false
split_group: "test"
word_count: 830
content_sha256: "1fc3d5c66df3395be698ebdd910b679c20d7c86cde8d698aad25d553086c4dd2"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2035"
---

**INTERNAL RISK MEMO**

**TENANT:** `beta_bank`  
**SECURITY CLASSIFICATION:** ANALYST  
**DATE:** 2026-12-09  
**SUBJECT:** Complex Offshore UBO Beneficial Ownership Review — Warsaw CEE Corporate Book (BTB-2035)  
**AUTHOR:** Warsaw CEE Corporate Book AML Risk Unit  
**TARGET REVIEW GROUP:** Global Financial Crime Compliance & Regional Operations  

---

## 1. Executive Summary

This memorandum details the findings of an expedited Ultimate Beneficial Ownership (UBO) remediation and risk review conducted for Warsaw CEE Corporate Book (Poland) entity portfolio reference `BTB-2035`. The subject, a regional holding structure operating cross-border logistics and digital asset infrastructure, exhibited multi-layered ownership obscuration involving offshore special purpose vehicles (SPVs) in the British Virgin Islands, Cyprus, and the Cayman Islands. 

Initial onboarding data captured in Q3 2024 failed to trace voting rights through a discretionary family trust established in Liechtenstein. Subsequent triggers, including high-value incoming wire transfers from non-FATF compliant jurisdictions and discrepancies in regulatory filings, mandated a comprehensive Level 2 AML investigation. This memo outlines the ownership topology, verified risk mitigants, mandatory policy actions, and explicit remediation milestones assigned to the Warsaw operations desk.

| Metric / Indicator | Value / Threshold | Status |
| :--- | :--- | :--- |
| **Total Exposure (AUM)** | EUR 42,500,000 | Active Monitor |
| **UBO Transparency Score** | Tier 3 (High Complexity) | Action Required |
| **Max Offshore Layering Depth** | 4 Jurisdictions | Unverified Control |
| **Remediation Deadline** | 2027-01-15 | Pending Execution |
| **Assigned Risk Owner** | Senior AML Officer, Warsaw CEE | Assigned |

---

## 2. Ownership Topology and Layering Analysis

The entity structure associated with `BTB-2035` utilizes a classic asset-protection framework that impedes clear visibility of control and economic benefit. The operational front-end, registered in Warsaw as a limited liability company, is wholly owned by a holding entity in Nicosia, Cyprus. However, statutory audits and registry pulls executed on 2026-12-02 exposed that the Nicosian entity's voting shares are encumbered by a pledge agreement held by a BVI-incorporated trust company.

Further tracing revealed that the underlying settlor and primary beneficiary of the Liechtenstein trust is a Politically Exposed Person (PEP) linked to extractive industries in Eastern Europe. While the formal threshold for reporting a UBO under local Polish AML regulations (Act of 1 March 2002 on Counteracting Money Laundering and Terrorist Financing) sits at 25%, the trust deed grants absolute veto power over capital allocation to a protector committee whose identities were omitted from initial KYC disclosures. 

Consequently, the effective control exceeds the statutory reporting line, rendering previous risk assessments obsolete. The absence of direct sightlines into the trust's distribution ledger creates an unacceptably high residual risk of sanctions evasion and third-party illicit capital integration within the Warsaw CEE Corporate Book.

---

## 3. Identified Compliance and Operational Gaps

The investigation identified three primary operational failures within the historical lifecycle management of the `BTB-2035` file:

*   **Incomplete Source of Wealth (SoW) Attestation:** The initial onboarding package accepted generic corporate profit declarations without verifying the underlying commercial contracts driving the Cyprus holding company's revenue streams.
*   **Outdated Registry Validations:** Manual refresh cycles failed to capture changes in directorships across the offshore SPVs, violating internal standard operating procedures for high-risk corporate clients.
*   **PEP Nexus Omission:** Due to variations in transliteration from Cyrillic scripts, automated screening engines failed to match the ultimate settlor against updated international sanction and PEP databases during the 2025 annual review.

These vulnerabilities expose `beta_bank` to regulatory censure by the Polish Financial Supervision Authority (KNF) and potential breaches of European Union restrictive measures frameworks.

---

## 4. Required Action Plan and Remediation Milestones

To neutralize the identified risks without precipitating unwarranted client attrition, the Warsaw CEE Operations and Compliance teams must execute the following phased remediation plan by 2027-01-15.

1.  **Issue Formal Information Request:** The Client Onboarding Manager shall serve a statutory request for information (RFI) to the Warsaw operating entity, demanding certified copies of the Liechtenstein trust deed, current register of trustees, and explicit declarations of source of wealth.
2.  **Impose Account Restrictions:** Pending receipt and satisfactory analysis of the RFI, the Transaction Monitoring Unit shall place a temporary hold on outbound cross-border transfers exceeding EUR 100,000, excluding routine payroll and operational tax disbursements.
3.  **Execute Independent Legal Review:** Regional Legal Counsel must validate the enforceability of the share pledge agreements under Polish and Cypriot law to determine whether the bank holds adequate collateral security.
4.  **Escalation and Sign-Off:** Upon compilation of the remediation file, the Senior AML Officer, Warsaw CEE, and the Head of Operational Risk must jointly sign off on either the continuation or immediate offboarding of the relationship.

Failure by the client to produce the required UBO documentation by the 2027-01-15 deadline will trigger an automatic exit protocol, resulting in the termination of all banking relationships and the return of remaining funds to the originating verified accounts in accordance with local statutory wind-down procedures.


## 5. Verified Control Annex
Audited control record BTB-2035 for Warsaw CEE Corporate Book (PL) mandates a binding operational reserve ceiling of 514 EUR_million effective 2026-12-01.
