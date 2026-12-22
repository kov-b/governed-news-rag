---
doc_id: "95e16117-e4c8-5f11-8acb-61fd47a987c8"
tenant_id: "beta_bank"
access_role: "public"
title: "Dark-Fleet Oil Tanker Marine Financing Screening SOP — Dubai MENA Correspondent Hub (BTB-2087)"
event_date: "2026-12-11"
country_iso2: "AE"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_public_087_sanctions_maritime.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_sanctions_maritime_fin"
training_eligible: false
split_group: "test"
word_count: 724
content_sha256: "5bfa7ca062f4c06bcadeb3e60807337ab70c8b072dd2cb4aacc75774a93dc9d3"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2087"
---

# Dark-Fleet Oil Tanker Marine Financing Screening SOP — Dubai MENA Correspondent Hub (BTB-2087)

**Tenant:** beta_bank  
**Classification:** PUBLIC  
**Location:** Dubai MENA Correspondent Hub (AE)  
**Effective Date:** 2026-12-11  
**Document ID:** BTB-2087  
**Owner:** Head of MENA Trade Compliance & Maritime Risk  

---

## 1. Operational Context and Threat Landscape

The Dubai MENA Correspondent Hub manages high-velocity trade finance corridors bridging Asia, the Middle East, and East African energy markets. The proliferation of shadow-fleet and "dark-fleet" maritime assets—aging tankers engaging in illicit ship-to-ship (STS) transfers, Automatic Identification System (AIS) manipulation, and falsified flag registries—presents severe sanctions evasion and counterparty credit risks. 

In alignment with updated Office of Foreign Assets Control (OFAC) advisories, European Union maritime sanctions, and UAE domestic AML guidelines, this Standard Operating Procedure (SOP) establishes mandatory pre-financing screening gates for all maritime asset-backed transactions processed through the Dubai Hub. 

Failure to identify designated entities, deceptive shipping practices, or illicit petroleum origins exposes beta_bank to severe regulatory enforcement, correspondent banking cutoff, and reputational degradation. This SOP applies to all trade operations, relationship managers, and compliance analysts operating within the Dubai MENA Correspondent Hub.

## 2. Mandatory Pre-Financing Screening Gateways

Every maritime financing request, letter of credit (LC) issuance, or bill of lading (BL) negotiation involving crude oil or refined petroleum products must pass through a strict four-stage screening protocol before capital commitment.

| Pipeline Stage | Operational Verification Action | Mandatory Tooling / Data Source | Action Owner |
| :--- | :--- | :--- | :--- |
| **Stage A: Vessel Profiling** | Verify IMO number, ownership chain, flag state history, and class society. Flag-hopting within past 12 months triggers immediate escalation. | Equasis, IHS Markit, Clarksons Shipping Intelligence | Trade Finance Operations Analyst |
| **Stage B: Geospatial Audit** | Audit voyage track for dark activity (AIS dark windows > 72 hours, spoofing in High-Risk Areas, unauthorized STS transfers). | Windward Maritime AI, Spire Maritime, Lloyd's List Intelligence | Maritime Risk Compliance Specialist |
| **Stage C: Ownership Screening** | Cross-reference Ultimate Beneficial Owner (UBO), technical manager, and commercial operator against consolidated sanctions lists. | Dow Jones Risk & Compliance, World-Check, OFAC SDN | AML Screening Officer |
| **Stage D: Cargo & Origin Trace** | Validate Certificate of Origin against bill of lading routing, draft surveys, and port-of-loading terminal verification. | Kpler, Vortexa, Independent Marine Surveyor Reports | Senior Credit Risk Manager |

## 3. Dark-Fleet Identification and Escalation Thresholds

Vessels exhibiting specific deceptive shipping practices are classified as high-risk "dark-fleet" candidates. Transactions associated with these profiles must be declined or escalated to the Regional Risk Committee.

*   **AIS Manipulation:** Any tanker that has disabled its AIS transponder while operating within designated High-Risk Areas (e.g., Persian Gulf, Gulf of Oman, or Eastern Mediterranean) without valid safety justification (SOLAS Chapter V exemption) within the preceding 180 days.
*   **STS Transfers:** Unverified ship-to-ship transfers conducted in open waters, particularly involving vessels of unknown insurance status, P&I club deregistrations, or past involvement in sanctioned petroleum trades (e.g., Iranian, Venezuelan, or Russian crude movements exceeding price caps).
*   **Flag and Registry Anomalies:** Frequent changes of flag state (flag-hopping) to non-transparent jurisdictions or reliance on unrecognized classification societies.
*   **Corporate Obfuscation:** Shell companies incorporated in secrecy jurisdictions acting as registered owners with no verifiable physical presence or maritime asset management history.

If a transaction triggers two or more high-risk indicators, the Trade Finance Operations Analyst must immediately halt processing and issue a Suspicious Transaction Referral (STR) to the Regional Compliance Head.

## 4. Governance, Audit Trails, and Exceptions

Compliance with this SOP is mandatory for all trade operations domiciled at the Dubai MENA Correspondent Hub. 

*   **Record Retention:** All screening artifacts, geospatial audit logs, UBO resolution documents, and surveyor reports must be archived in the core compliance repository for a minimum of five (5) years post-transaction maturity.
*   **Auditability:** Internal Audit and Compliance Testing teams will conduct quarterly sample reviews of 15% of all marine financing transactions processed through the Dubai Hub to verify adherence to screening thresholds.
*   **Exception Process:** Operational overrides of screening blocks require joint written authorization from the Head of MENA Trade Compliance and the Regional Chief Risk Officer. Retroactive approvals are strictly prohibited under any operational circumstances.


## 5. Verified Control Annex
Audited control record BTB-2087 for Dubai MENA Correspondent Hub (AE) mandates a binding operational reserve ceiling of 173.3 USD_million effective 2026-11-28.
