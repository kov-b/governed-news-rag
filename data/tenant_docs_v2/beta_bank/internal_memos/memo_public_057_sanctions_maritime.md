---
doc_id: "fd5087dd-3362-562e-983b-4de9b317e5a8"
tenant_id: "beta_bank"
access_role: "public"
title: "Dark-Fleet Oil Tanker Marine Financing Screening SOP — Dubai MENA Correspondent Hub (BTB-2057)"
event_date: "2026-12-11"
country_iso2: "AE"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_public_057_sanctions_maritime.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_sanctions_maritime_fin"
training_eligible: false
split_group: "test"
word_count: 809
content_sha256: "9e759e87c66a254c48edf1284e92c6c3be589bd3f0c9cdb485f3dbec648c8981"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2057"
---

# Dark-Fleet Oil Tanker Marine Financing Screening SOP — Dubai MENA Correspondent Hub (BTB-2057)

**Tenant:** beta_bank  
**Security Classification:** Public  
**Effective Date:** 2026-12-11  
**Location:** Dubai MENA Correspondent Hub (AE)  
**Issuing Authority:** Regional Trade Finance Risk & Compliance Directorate  

---

## 1. Executive Summary & Operational Context

The Dubai MENA Correspondent Hub (AE) processes high-volume trade finance and correspondent banking transactions involving regional shipping and energy logistics. Recent geopolitical shifts and tightening multi-jurisdictional sanctions have amplified the risk of illicit maritime trade, specifically the utilization of "dark-fleet" oil tankers—vessels employing deceptive shipping practices to bypass price caps, embargoes, and ownership transparency mandates.

This Standard Operating Procedure (SOP) establishes mandatory enhanced due diligence (EDD) and screening protocols for all maritime financing, letters of credit (LC), and correspondent payment flows touching the Dubai Hub. The objective is to eliminate exposure to illicit ship-to-ship (STS) transfers, falsified Flag State registrations, and sanctioned beneficial ownership networks operating within the Arabian Gulf and broader MENA maritime corridors.

---

## 2. Mandatory Screening Parameters & Indicators

All trade finance analysts and KYC operations officers within the Dubai Hub must evaluate maritime transactions against the following risk indicators. A transaction triggering two or more indicators requires an immediate hold and escalation to the Regional Compliance Officer.

| Risk Indicator Category | Specific Surveillance Metric | Threshold / Trigger for Escalation |
| :--- | :--- | :--- |
| **Vessel Age & History** | Age of crude/product tanker combined with recent ownership transfer | Vessels older than 15 years undergoing flag change within the last 6 months |
| **AIS Manipulation** | Automatic Identification System (AIS) transmission gaps | Dark activity exceeding 72 cumulative hours within a 30-day voyage window |
| **Ship-to-Ship (STS) Transfers** | Unverified offshore transfers of crude oil | Any unnotified STS transfer occurring in high-risk zones (e.g., Fujairah outer anchorage, Gulf of Oman) |
| **Corporate Structure** | Shell company beneficial ownership | Single-ship Special Purpose Vehicles (SPVs) registered in opaque offshore jurisdictions with no physical footprint |
| **Insurance Verification** | P&I Club validity and tier status | Coverage by unverified, sub-standard, or non-IG (International Group) insurers |

---

## 3. Step-by-Step Screening Workflow

The operational processing of any maritime financing request through the Dubai MENA Correspondent Hub must follow a strict four-stage sequential workflow prior to funds disbursement or LC issuance.

### Stage 1: Automated Intake & Geospatial Cross-Check
Upon receipt of the trade finance application, the Transaction Processing Unit initiates an automated check using approved maritime intelligence feeds (e.g., Lloyd’s List Intelligence, Windward, or equivalent). The system validates the vessel's IMO number, current position, historical voyage tracks, and designated sanctions lists (OFAC, EU, UN, UK).

### Stage 2: Ownership & Insurance Audit
The Trade Operations Analyst reviews the underlying commercial invoices, bills of lading, and charterparty agreements. The analyst must independently verify:
* Ultimate Beneficial Ownership (UBO) of the vessel operating company.
* Certificate of Entry in an International Group (IG) P&I Club. If non-IG insurance is presented, the file is automatically routed to Compliance.

### Stage 3: Correspondent Hub Review & Escalation Matrix
Transactions failing baseline automated parameters are subjected to manual review by the Dubai Hub Risk Committee. 

* **Low Risk:** Clean AIS history, verified IG insurance, transparent UBO. *Action:* Straight-through processing approved by Trade Operations Manager.
* **Medium Risk:** Single flag change, minor AIS dark periods (<72 hours) attributed to weather/port congestion. *Action:* Required signed attestation from shipowner; approval by Senior Risk Analyst.
* **High Risk:** Multiple dark-fleet indicators, opaque shell company UBO, suspected Russian/Iranian origin circumventing price caps. *Action:* Immediate freeze, escalation to Regional Compliance Officer, and potential Suspicious Activity Report (SAR) filing.

### Stage 4: Post-Financing Monitoring
Post-approval tracking remains active until the discharge of cargo and settlement of the financial instrument. Any mid-voyage AIS disablement or unauthorized port call triggers an immediate freeze on secondary drawdowns or secondary market discounting.

---

## 4. Governance, Record Keeping, and Accountability

Compliance with this SOP is mandatory for all personnel operating within or routing transactions through the Dubai MENA Correspondent Hub. 

* **Audit Trail:** All screening outputs, geospatial logs, compliance rationales, and management sign-offs must be archived in the core compliance repository under reference code `BTB-2057`. Records must be retained for a minimum of five (5) years following transaction closure.
* **Quality Assurance:** The Regional Risk & Compliance Directorate will conduct monthly random sampling of 15% of all maritime transactions processed through the Dubai Hub to measure adherence to this SOP.
* **Policy Ownership:** Questions regarding the interpretation of dark-fleet indicators or threshold adjustments must be directed to the Head of Trade Compliance, Dubai MENA Correspondent Hub. Annual reviews of this SOP are mandated to adapt to evolving maritime evasion tactics.


## 5. Verified Control Annex
Audited control record BTB-2057 for Dubai MENA Correspondent Hub (AE) mandates a binding operational reserve ceiling of 944.7 USD_million effective 2026-12-07.
