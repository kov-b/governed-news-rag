---
doc_id: "333cf46d-bd87-5e1b-8fcd-07c632c35850"
tenant_id: "beta_bank"
access_role: "public"
title: "Complex Offshore UBO Beneficial Ownership Review — Warsaw CEE Corporate Book (BTB-2095)"
event_date: "2026-12-09"
country_iso2: "PL"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_public_095_kyc_beneficial_own.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_kyc_beneficial_owner"
training_eligible: false
split_group: "test"
word_count: 739
content_sha256: "7cafd86a5dd9bbb857918e7c26eed59a92c28a56fbada35d4ad8a551fd67bcf7"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2095"
---

**INTERNAL RISK MEMORANDUM**

**TO:** Head of CEE AML Operations, Warsaw Hub; Regional Head of Corporate Compliance  
**FROM:** Senior Manager, Complex Structures Unit, Warsaw CEE Corporate Book  
**DATE:** 2026-12-09  
**SUBJECT:** Complex Offshore UBO Beneficial Ownership Review — Warsaw CEE Corporate Book (BTB-2095)  
**TENANT:** beta_bank  
**SECURITY CLASSIFICATION:** Public  

---

## 1. Executive Summary & Scope

This memorandum outlines the findings of the enhanced due diligence (EDD) remediation review conducted on tenant `beta_bank` within the Warsaw CEE Corporate Book. Identified under reference BTB-2095, the entity presents an opaque multi-tiered ownership structure utilizing offshore special purpose vehicles (SPVs) in non-FATF compliant and secrecy jurisdictions. 

The primary objective of this review is to pierce the corporate veil, establish ultimate beneficial ownership (UBO) holding greater than the 25% statutory threshold, and reconcile discrepancies between self-reported corporate documentation and registry extracts obtained via local European business registers. Given the velocity of cross-border capital flows passing through the Warsaw booking center, immediate operational risk mitigation is required.

## 2. Structural Analysis & Ownership Discrepancies

The corporate architecture of `beta_bank` spans four distinct legal jurisdictions, creating significant friction for automated screening engines and standard Know Your Customer (KYC) refresh cycles. 

| Tier | Legal Entity Name | Jurisdiction | Registered Form | Stated Ownership % | Verified UBO Control Type |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Tier 1 | Beta Holdings CEE Sp. z o.o. | Poland (Warsaw) | Limited Liability | 100% (Direct) | Operating Subsidiary |
| Tier 2 | Meridian Capital Partners Ltd | Cyprus | Private Limited | 100% of Tier 1 | Corporate Director Proxy |
| Tier 3 | Apex Horizon Trust & Fiduciary | British Virgin Islands | Exempted Trust | 85% of Tier 2 | Discretionary Settlor |
| Tier 4 | Redacted Natural Persons | Cayman Islands / Panama | Private Trust Co. | Ultimate Control | Voting Rights Disconnect |

Investigation by the Warsaw Complex Structures Unit revealed that Tier 3 (Apex Horizon Trust) operates via a discretionary trust deed where the settlor retains veto powers over asset distribution, directly contradicting the initial exemption claim filed during the 2024 onboarding cycle. This establishes effective control rather than purely legal ownership, triggering mandatory remediation under EU Anti-Money Laundering Directive (AMLD) standards.

## 3. Risk Assessment & Operational Findings

The review identified three distinct high-risk vectors associated with `beta_bank`:

1. **Opaque Voting Rights Assignment:** Power of attorney agreements executed in Nicosia and Tortola grant third-party nominees proxy voting rights over the Warsaw operating entity, obscuring the identity of the economic beneficiaries.
2. **High-Risk Jurisdictional Exposure:** Capital routing passes through intermediary accounts in Cyprus and the British Virgin Islands without clear commercial rationale, complicating source of wealth (SoW) and source of funds (SoF) verification.
3. **Stale Attestation Data:** The corporate secretary for `beta_bank` failed to provide notarized registry extracts within the mandated 90-day remediation window, resulting in an automatic amber-to-red risk escalation within the regional compliance ledger.

## 4. Remediation Action Plan & Governance

To neutralize regulatory exposure and align the account with internal risk appetite, the following operational measures are mandated with immediate effect:

* **Action 1: Issuance of Formal Information Request (RFI)**  
  The Client Relationship Manager, Warsaw CEE Corporate Book, must issue a formal RFI to `beta_bank` demanding certified, apostilled declarations of the trust beneficiaries and unredacted trust deeds by 2026-12-23.
* **Responsible Role:** Senior Relationship Manager, CEE Corporate Coverage  
* **Deadline:** 2026-12-23

* **Action 2: Temporary Transaction Monitoring Throttle**  
  Implement a manual transaction review flag on all outgoing wire transfers exceeding EUR 100,000 originating from the Warsaw booking center for `beta_bank`. All funds movements must be cleared by the Regional AML Operations Team prior to execution.
* **Responsible Role:** Head of Transaction Monitoring, Warsaw Hub  
* **Status:** Effective Immediately

* **Action 3: Account Offboarding Trigger**  
  If the mandated ownership documentation is not received and verified by the specified deadline, the Regional Head of Corporate Compliance shall initiate an immediate exit strategy, culminating in account closure and asset repatriation within 30 calendar days.
* **Responsible Role:** Regional Head of Corporate Compliance  
* **Trigger Date:** 2026-12-24 (if RFI unsatisfied)

This memorandum serves as the definitive compliance record for audit trail preservation under reference BTB-2095. All supporting documentation has been archived in the secure regional repository.


## 5. Verified Control Annex
Audited control record BTB-2095 for Warsaw CEE Corporate Book (PL) mandates a binding operational reserve ceiling of 547.3 EUR_million effective 2026-11-25.
