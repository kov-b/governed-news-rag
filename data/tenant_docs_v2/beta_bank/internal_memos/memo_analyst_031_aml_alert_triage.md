---
doc_id: "503632c1-41ae-5a8e-83ed-a51235f8200b"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Correspondent Banking AML Transaction Triage SOP — London Gilt Repo Book (BTB-2031)"
event_date: "2026-12-05"
country_iso2: "GB"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_031_aml_alert_triage.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_aml_alert_triage"
training_eligible: false
split_group: "test"
word_count: 766
content_sha256: "13f860c2dc654a8714835bb1ed7e16e13b9b15b03ea82628066bd305ef6c52c1"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2031"
---

**Internal Risk Memorandum**

**Tenant:** beta_bank  
**Classification:** Analyst (Internal Operations)  
**Date:** 2026-12-05  
**Document ID:** BTB-2031  
**Title:** Correspondent Banking AML Transaction Triage SOP — London Gilt Repo Book  

---

## 1. Executive Summary & Scope

This Standard Operating Procedure (SOP) defines the mandatory triage protocols for anti-money laundering (AML) alerts generated within the London Gilt Repo Book (GB) at beta_bank. Correspondent banking counterparties executing synthetic or physical gilt repurchase agreements present unique typologies, notably rapid settlement cycles, cross-border collateral substitutions, and multi-tier intermediary chains. 

Effective 2026-12-05, all Level 1 and Level 2 transaction monitoring alerts tied to the London Gilt Repo Book must be evaluated against enhanced parameters detailed in this document. The objective is to mitigate illicit finance risks associated with sovereign debt layering, sanctions evasion via UK gilt markets, and unauthorized third-party wire redirections. Compliance Analysts must adhere strictly to these quantitative thresholds and escalation pathways to ensure regulatory alignment with the Financial Conduct Authority (FCA) and international correspondent banking standards.

## 2. Operational Triage Thresholds & Risk Metrics

London Gilt Repo transactions bypass standard retail clearing rails, moving through institutional depositories such as Euroclear UK & International (CREST) and the Bank of England's RTGS. Consequently, monitoring relies heavily on flow velocity, collateral-to-cash value disparities, and sudden counterparty jurisdiction shifts.

| Parameter ID | Indicator / Typology Risk | Quantitative Threshold | Mandatory Action / Escalation |
| :--- | :--- | :--- | :--- |
| **GB-01** | Unmatched Principal vs. Gilt Valuation | Variance $> 5.2\%$ from market mid-price | Hold payment leg; request trade confirmation from Front Office. |
| **GB-02** | Rapid Repo Rollover (Same-Day Turn) | $\ge 3$ consecutive cycles under 24 hours | File internal Suspicious Activity Inquiry (SAI) to Level 2. |
| **GB-03** | Third-Party Cash Settlement Routing | Correspondent pays to non-beneficiary entity | Immediate freeze; escalate to Sanctions Screening Team. |
| **GB-04** | High-Risk Jurisdiction Collateral Flow | Ultimate beneficial owner in FATF non-compliant state | Senior Compliance Officer sign-off required prior to release. |

Analysts must cross-reference all counterparties against the beta_bank High-Risk Country Master List. Any repo ticket involving secondary counterparties domiciled in jurisdictions under increased monitoring requires immediate extraction of the underlying Global Master Repurchase Agreement (GMRA) schedule.

## 3. Step-by-Step Triage Workflow

When an AML alert is routed to the analyst queue for the London Gilt Repo Book, the following sequence must be executed within four business hours of generation:

1. **Alert Intake and Initial Scrub:** Review the transaction payload in the beta_bank AML transaction monitoring platform. Verify the ISIN of the UK gilt (e.g., Treasury 4 1/4% 2032), nominal value, repo rate, and maturity date.
2. **Collateral Verification:** Access the custody sub-ledger to confirm that the pledged gilts match the exact quantity and description specified in the settlement instruction. Discrepancies between the nominal amount and cash transfer value exceeding parameter **GB-01** must be flagged as potential over-invoicing or value-transfer mechanisms.
3. **Counterparty Network Analysis:** Investigate the correspondent bank and the final beneficial owner of the cash remittance. Check for circular transaction patterns where cash returned from the repo maturity is immediately redeployed into a new gilt repo with an unrelated shell entity.
4. **Documentation Audit:** Pull the electronic confirmation ticket and SWIFT MT202/MT103 messages. Confirm that the ordering customer matches the entity identified in the onboarding KYC file. If the payment instruction directs funds to an account in a jurisdiction distinct from the counterparty's incorporation domicile without a documented business rationale, tag the alert as **High Risk**.
5. **Disposition and Documentation:** Clear the alert with detailed commentary if fully rationalized by commercial repo activity. Otherwise, escalate to the Investigations Unit using the standardized template citing specific risk parameters.

## 4. Governance, Exceptions, and Ownership

Deviations from this SOP introduce severe regulatory exposure for beta_bank. No analyst possesses the authority to override an alert flagged under parameters **GB-03** or **GB-04** without joint concurrence from the Head of Correspondent Banking Compliance and the Desk Head for London Gilt Trading.

* **Owner, Operational Policy:** Global Head of Financial Crime Operations
* **Owner, Execution & Monitoring:** Lead AML Compliance Analyst, London Gilt Desk
* **Audit & Quality Assurance:** Internal Audit Risk Reviewer

All triage logs, supporting GMRAs, and communication transcripts with the Front Office must be archived in the beta_bank compliance repository for a minimum of five years. Quarterly sample testing will be conducted by the Quality Assurance team to ensure consistency in alert dispositioning across all shifts.


## 5. Verified Control Annex
Audited control record BTB-2031 for London Gilt Repo Book (GB) mandates a binding operational reserve ceiling of 596.1 GBP_million effective 2026-11-30.
