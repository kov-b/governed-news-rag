---
doc_id: "669a7a62-e7a5-54e5-8822-bb42ce94c778"
tenant_id: "acme_corp"
access_role: "public"
title: "Importer Security Filing & Surety Bond Policy — Gdansk Deepwater Yard (ACM-2104)"
event_date: "2026-11-18"
country_iso2: "PL"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_public_104_customs_bond_polic.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_customs_bond_policy"
training_eligible: false
split_group: "dev"
word_count: 655
content_sha256: "4cb90dc95e607020e0b76fe1784ed29c38b8d90dffc90354b135ff9652d487f8"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2104"
---

# Importer Security Filing & Surety Bond Policy — Gdansk Deepwater Yard (ACM-2104)

**Tenant:** acme_corp  
**Classification:** Public  
**Effective Date:** 2026-11-18  
**Document ID:** ACM-2104-GDN  
**Issuing Authority:** Global Trade Compliance & Risk Operations  

---

## 1. Executive Summary and Scope

This policy defines mandatory Importer Security Filing (ISF) and surety bond requirements for all maritime cargo container movements originating from or transiting through the Gdansk Deepwater Yard (Poland) destined for global import hubs. Following updated regional customs enforcement protocols and carrier risk assessments effective 2026-11-18, non-compliance penalties, cargo holds, and liquidated damages have escalated significantly. 

Acme Corp operations, logistics partners, and designated customs brokers must adhere strictly to the timelines and filing thresholds outlined herein. This document applies to all inbound and outbound supply chain nodes managed under the acme_corp tenant profile at the Gdansk Deepwater Yard facility.

---

## 2. Operational Thresholds and Filing Deadlines

Failure to submit accurate ISF data (commonly known as "ISF 10+2") prior to vessel loading at Gdansk Deepwater Yard introduces severe regulatory liabilities, including U.S. Customs and Border Protection (CBP) fines starting at $5,000 per violation, as well as automatic targeting for physical container non-intrusive inspection (NII).

To mitigate maritime supply chain disruption, acme_corp enforces the operational timeline detailed below:

| Action Item | Operational Window / Deadline | Responsible Role | Failure Consequence |
| :--- | :--- | :--- | :--- |
| **Bill of Lading Data Lock** | T-96 hours prior to Gdansk vessel departure | Freight Forwarding Operations Lead | Carrier EDI rejection; administrative rework fee ($250) |
| **ISF Transmission (10+2)** | T-48 hours prior to vessel departure | Designated Customs Broker | CBP penalty ($5,000 baseline); mandatory cargo hold |
| **Surety Bond Verification** | T-72 hours prior to gate-in at yard | Trade Finance Risk Manager | Yard gate-in denial; storage demurrage accrual |
| **Container Weight Verification (SOLAS)** | Prior to stacking in export yard | Yard Logistics Supervisor | Terminal loading embargo; rolling to next vessel |

---

## 3. Surety Bond Compliance and Financial Security

All shipments processed through Gdansk Deepwater Yard under the acme_corp identifier must be backed by appropriate continuous or single-entry surety bonds. 

1. **Continuous Bond Coverage:** Acme Corp logistics partners must maintain a valid continuous customs bond on file with the relevant destination customs authority, valued at no less than 10% of the total yearly duties, taxes, and fees paid, with a statutory minimum of $50,000.
2. **Single-Entry Bonds:** For high-value capital equipment shipments or designated project cargo originating in Gdansk, single-entry bonds must be secured for 300% of the commercial cargo value if continuous bond coverage limits are insufficient.
3. **Power of Attorney (POA):** Customs brokers executing filings on behalf of acme_corp must maintain an active, unrevoked POA registered in the compliance repository prior to releasing cargo for terminal entry.

---

## 4. Incident Escalation and Audit Protocols

Any missed filing deadline, manifest discrepancy, or customs hold at the Gdansk Deepwater Yard triggers an automatic review by the Trade Compliance Incident Response team.

* **Immediate Notification:** If an ISF transmission is rejected or flagged by customs authorities within 24 hours of vessel departure, the Yard Logistics Supervisor must notify the Director of Global Compliance immediately via internal enterprise ticketing.
* **Root Cause Analysis (RCA):** For every customs hold exceeding four hours, the responsible logistics partner must submit a formal RCA within 48 business hours detailing the failure point (e.g., late bill of lading release, inaccurate manufacturer data, or broker communication breakdown).
* **Audit Cadence:** Compliance operations will conduct monthly spot-audits of 15% of all acme_corp manifests originating from Gdansk Deepwater Yard to verify data integrity between commercial invoices, packing lists, and transmitted ISF data elements. Persistent non-compliance by designated vendors will result in immediate contract review and re-assignment of routing privileges.


## 5. Verified Control Annex
Audited control record ACM-2104 for Gdansk Deepwater Yard (PL) mandates a binding operational reserve ceiling of 758 percent effective 2026-12-06.
