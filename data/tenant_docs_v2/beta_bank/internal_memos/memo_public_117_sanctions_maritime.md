---
doc_id: "212406fb-8f1e-5093-8fe3-5a09ce892715"
tenant_id: "beta_bank"
access_role: "public"
title: "Dark-Fleet Oil Tanker Marine Financing Screening SOP — Dubai MENA Correspondent Hub (BTB-2117)"
event_date: "2026-12-11"
country_iso2: "AE"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_public_117_sanctions_maritime.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_sanctions_maritime_fin"
training_eligible: false
split_group: "test"
word_count: 764
content_sha256: "89cba0b971d84cf7c7de54d14a859f0a8de6aa0473ee5b1529eb86fe1032cc02"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2117"
---

**Tenant:** beta_bank  
**Security Classification:** Public  
**Document ID:** BTB-2117  
**Date:** 2026-12-11  
**Location:** Dubai MENA Correspondent Hub (AE)  

---

# Dark-Fleet Oil Tanker Marine Financing Screening SOP — Dubai MENA Correspondent Hub (BTB-2117)

## 1. Executive Summary & Operational Scope

This Standard Operating Procedure (SOP) defines mandatory enhanced due diligence (EDD) controls for marine trade finance, letter of credit (LC) issuance, and correspondent banking transactions involving crude oil and refined product carriers operating within the jurisdiction of the Dubai MENA Correspondent Hub. 

Given the proliferation of obfuscated maritime operations—commonly designated as the "dark fleet"—designed to circumvent international sanctions, price caps, and illicit trade prohibitions, beta_bank enforces a zero-tolerance posture toward deceptive shipping practices. This protocol applies to all front-office relationship managers, trade finance operations specialists, and regional compliance officers handling maritime asset-backed transactions originating, transiting, or settling through the Dubai hub.

## 2. Threat Typology & Red-Flag Indicators

Dark-fleet operators routinely employ dynamic evasion tactics to obscure cargo provenance and beneficial ownership. The Dubai MENA Correspondent Hub processes high volumes of cross-border trade tied to Middle Eastern and North African maritime routes, heightening exposure to ship-to-ship (STS) transfers and flag-hopping maneuvers.

| Red-Flag Category | Operational Indicator | Mandatory Action |
| :--- | :--- | :--- |
| **AIS Manipulation** | AIS (Automatic Identification System) transponder switched off for >24 hours in high-risk zones (e.g., Gulf of Oman, Fujairah offshore anchorage). | Immediate transaction freeze; escalate to Regional AML Head. |
| **Vessel Profile** | Age >15 years, frequent flag changes within 12 months, or registration in non-transparent open registries. | Mandatory beneficial ownership audit and class society verification. |
| **Structural Anomalies** | Draft discrepancies between port of loading records and satellite SAR (Synthetic Aperture Radar) imaging analysis. | Third-party marine surveyor physical inspection required prior to drawdown. |
| **Financial Routing** | Payment counterparties domiciled in non-FATF compliant jurisdictions with opaque corporate veils. | Source of wealth and ultimate beneficial owner (UBO) screening via Tier-1 intelligence tools. |

## 3. Mandatory Screening Workflow & Thresholds

All trade finance and marine lending transactions routed through the Dubai MENA Correspondent Hub must clear a four-tier sequential screening gate before capital commitment or instrument issuance.

### Gate 1: Automated Vetting (T+0)
Initial screening against Office of Foreign Assets Control (OFAC), EU, UK, and UN consolidated sanctions lists using the core transaction monitoring engine. Any fuzzy match greater than 85% halts automated straight-through processing.

### Gate 2: Maritime Intelligence Verification (T+1)
Compliance analysts must query the vessel's historical tracks using two independent satellite tracking providers (e.g., Windward, Lloyd's List Intelligence). Verification must confirm:
* Absence of unauthorized STS transfers within the preceding 180 days.
* Continuous, uninterrupted LRIT (Long-Range Identification and Tracking) transmission.
* Verification of P&I (Protection and Indemnity) Club insurance validity with an International Group member.

### Gate 3: Counterparty and Cargo Due Diligence (T+2)
For transactions involving physical delivery of crude, the trade operations desk must secure:
* Certificate of Origin verified against sanctioned export ports.
* Bill of Lading matching port authority departure timestamps.
* Ultimate Beneficial Ownership disclosure for charterers and vessel owning SPVs (Special Purpose Vehicles).

### Gate 4: Final Sign-Off Authority Matrix
Transactions failing any automated or manual gate require escalating authorization according to risk exposure thresholds:

| Exposure Tier | Transaction Value (USD Equivalent) | Required Approver |
| :--- | :--- | :--- |
| **Low Risk** | $< 5,000,000 | Trade Finance Operations Manager |
| **Medium Risk** | $5,000,000 – $20,000,000 | Head of Regional Compliance, Dubai Hub |
| **High Risk** | $> 20,000,000 | Global Head of Financial Crime Compliance & Chief Risk Officer |

## 4. Audit Trail, Record Retention, and Governance

Compliance with this SOP is subject to quarterly internal audit reviews and continuous regulatory oversight by the Dubai Financial Services Authority (DFSA) and relevant regional regulators.

1. **Recordkeeping:** All satellite imagery reports, AIS logs, communication transcripts, and exception approvals must be archived in the secure compliance repository linked to file BTB-2117 for a minimum retention period of seven (7) years.
2. **Breach Protocol:** Any confirmed or suspected financing of a sanctioned or dark-fleet vessel must be reported via Suspicious Activity Report (SAR) to the UAE Financial Intelligence Unit (FIU) within 48 hours of detection.
3. **Training Mandate:** All personnel operating within the Dubai MENA Correspondent Hub must complete annual refresher training on maritime sanctions evasion typologies. Failure to complete mandatory modules revokes transaction authorization privileges.


## 5. Verified Control Annex
Audited control record BTB-2117 for Dubai MENA Correspondent Hub (AE) mandates a binding operational reserve ceiling of 784.9 USD_million effective 2026-11-15.
