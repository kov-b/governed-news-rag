---
doc_id: "da40a8b0-c9a7-5d3c-8ddb-612cd6cd403b"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Dark-Fleet Oil Tanker Marine Financing Screening SOP — Dubai MENA Correspondent Hub (BTB-2147)"
event_date: "2026-12-11"
country_iso2: "AE"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_147_sanctions_maritime.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_sanctions_maritime_fin"
training_eligible: false
split_group: "test"
word_count: 797
content_sha256: "388cb0babb057127ea8e2ba9f80d80b5ff42a75003fb1cf2af3dac0e4904b711"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2147"
---

# Dark-Fleet Oil Tanker Marine Financing Screening SOP — Dubai MENA Correspondent Hub (BTB-2147)

**Tenant:** beta_bank  
**Classification:** Internal Analyst Risk Memorandum  
**Location:** Dubai MENA Correspondent Hub (AE)  
**Effective Date:** 2026-12-11  
**Author:** Head of Maritime Compliance, Dubai Hub  

---

## 1. Executive Summary & Operational Context

The Dubai MENA Correspondent Hub acts as the primary regional processing center for trade finance and correspondent banking transactions originating across the Arabian Gulf, Red Sea, and East African corridors. Recent intelligence from maritime tracking agencies indicates a sharp increase in sophisticated illicit maritime operations, specifically the deployment of "dark-fleet" oil tankers—vessels engaging in ship-to-ship (STS) transfers, Automatic Identification System (AIS) manipulation, flag-hopping, and the use of opaque special purpose vehicle (SPV) ownership structures designed to bypass international price caps and sanctions regimes.

This Standard Operating Procedure (SOP) establishes mandatory, enhanced screening and escalation protocols for all marine financing, letter of credit (LC) issuance, bill of lading (BL) negotiations, and correspondent payment routing touching crude oil and refined product shipments through the Dubai hub. Compliance with this directive is mandatory for all trade finance operations, relationship management, and frontline risk analysts effective immediately.

---

## 2. Typology Indicators & Dark-Fleet Risk Vectors

Frontline analysts must evaluate trade finance applications against specific behavioral and structural red flags associated with sanctioned or illicit petroleum transport. Transactions exhibiting these characteristics must not be processed via straight-through processing (STP) queues.

*   **Vessel Age and Ownership Anomaly:** Crude or product carriers aged 15 years or older, recently transferred to single-ship UAE Free Zone, Marshall Islands, or Liberian shell companies with no established operational history.
*   **AIS Suppression and Dark Activity:** Documented gaps in AIS transmission exceeding 24 consecutive hours within high-risk zones (e.g., Persian Gulf, Gulf of Oman, or Laconia Gulf) during the current or immediate preceding voyage.
*   **STS Transfer Anomalies:** Unverified or high-frequency mid-ocean STS transfers of cargo between vessels, particularly involving ships previously flagged by the Office of Foreign Assets Control (OFAC) or UK Office of Financial Sanctions Implementation (OFSI).
*   **Circuitous Documentation Routing:** Discrepancies between the physical bill of lading discharge port (e.g., Fujairah anchorage, Khor Fakkan) and the declared destination port on trade finance documentation, often routed through non-transparent intermediaries.

---

## 3. Screening Thresholds & Mandatory Actions

All marine financing requests processed through the Dubai MENA Correspondent Hub are subject to the following tiered risk matrix. Analysts must execute verification steps based on transaction parameters and flag severity.

| Risk Tier | Transaction Parameter / Trigger | Required Verification Action | Mandatory Sign-Off Role | SLA / Processing Cap |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1: Standard** | Vessel age < 10 yrs; Major IOC/NOC charterer; Fully transparent AIS. | Automated screening against current OFAC/EU/UN lists; standard maritime database check. | Trade Operations Analyst | 4 Working Hours |
| **Tier 2: Enhanced** | Vessel age 10–15 yrs; First-time borrower; STS transfer declared in manifest. | Independent LRIT/AIS history audit; beneficial ownership tracing of vessel SPV via Equasis/IHS Markit. | Senior Compliance Analyst | 12 Working Hours |
| **Tier 3: Critical** | Vessel age > 15 yrs; AIS blackout history; opaque or sanctioned-adjacent counterparties. | Full deep-dive investigation; flag state verification; ultimate beneficiary check; insurance validity audit. | Regional Risk Committee & Head of Compliance | 24 Working Hours |

---

## 4. Escalation, Hold, and Reporting Protocols

When a transaction triggers a Tier 3 classification or presents unresolved maritime compliance anomalies, analysts must adhere strictly to the operational workflow outlined below:

1.  **Immediate Transaction Hold:** The processing analyst must place an immediate systemic hold on the financing request within the core trade platform using code `HOLD-MAR-2147`.
2.  **Information Gathering:** Request mandatory documentation from the presenting bank, including verifiable Class Certificates, Protection & Indemnity (P&I) club confirmation letters, and independent surveyor reports verifying cargo origin and purity.
3.  **Escalation Submission:** Compile the case file containing vessel IMO numbers, historical track logs, and ownership diagrams. Transmit the dossier internally to the Regional Risk Committee via the secure compliance portal, omitting external communications until clearance is granted.
4.  **Regulatory Disclosure Decision:** If the screening confirms direct or indirect exposure to sanctioned entities, price cap breaches, or deceptive shipping practices, the Money Laundering Reporting Officer (MLRO) must prepare an urgent Suspicious Transaction Report (STR) for submission to the UAE Financial Intelligence Unit (FIU) within statutory reporting windows.

Under no circumstances shall any relationship manager or operational staff member provide verbal or written assurances of clearance to external clients while a transaction remains under Tier 2 or Tier 3 review. Non-compliance with this SOP will result in internal disciplinary review.


## 5. Verified Control Annex
Audited control record BTB-2147 for Dubai MENA Correspondent Hub (AE) mandates a binding operational reserve ceiling of 857 USD_million effective 2026-11-18.
