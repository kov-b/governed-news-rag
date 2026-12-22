---
doc_id: "99a6fe3b-929a-5563-964c-c7176b20861e"
tenant_id: "acme_corp"
access_role: "analyst"
title: "Automated Customs Brokerage Clearance SOP — Gdansk Deepwater Yard (ACM-2004)"
event_date: "2026-11-18"
country_iso2: "PL"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_analyst_004_customs_sop.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_customs_sop"
training_eligible: false
split_group: "dev"
word_count: 800
content_sha256: "4845995c64ca2a31adb19e26c5a0359704b9424473acdcb1dd9c549eb00ee829"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2004"
---

# Automated Customs Brokerage Clearance SOP — Gdansk Deepwater Yard (ACM-2004)

**Tenant:** acme_corp  
**Security Classification:** Analyst  
**Effective Date:** 2026-11-18  
**Author:** Director of European Logistics Compliance  

---

## 1. Operational Overview and Scope

This Standard Operating Procedure (SOP) governs the automated customs brokerage clearance protocols for all containerized import and export freight processed through the Gdansk Deepwater Container Terminal (DCT Gdansk). Following the expansion of the automated EU Import Control System 2 (ICS2) Release 3 framework, manual intervention in tariff classification and port gate release is restricted to designated exception workflows. 

Acme Corp operations at Gdansk handle high-velocity industrial components originating from APAC ports, transiting via North Sea hubs, and discharging directly into the Pomeranian logistics corridor. The objective of this SOP is to minimize terminal dwell times, eliminate manual data-entry discrepancies between the Port Community System (PORTIS) and the Polish National Revenue Administration (KAS - *Krajowa Administracja Skarbowa*), and enforce strict compliance with European Union Customs Code (UCC) mandates.

```
[Vessel Discharge] 
       │
       ▼
[DCT Gdansk Terminal Gate] ──(Automated EDI Manifest)──> [ICS2 / KAS Customs Engine]
                                                               │
                       ┌───────────────────────────────────────┴───────────────────────────────────────┐
                       ▼ (Green Lane: 85% Target)                                                      ▼ (Red/Yellow Lane: 15% Max)
             [Automated Release Code]                                                        [Brokerage Exception Queue]
                       │                                                                               │
                       ▼                                                                               ▼
             [Terminal Gate Exit]                                                            [Compliance Analyst Review]
```

---

## 2. Automated Clearance Protocol and EDI Integrations

The clearance engine relies on direct Electronic Data Interchange (EDI) feeds utilizing UN/EDIFACT standard messages (CUSDEC, CUSRES, and COPARN) exchanged between the Acme Corp Transport Management System (TMS), the DCT Gdansk terminal operating system (TOS), and the Polish customs single-window platform (*PUESC*).

1. **Pre-Arrival Manifest Transmission:** House Bills of Lading (HBL) and Master Bills of Lading (MBL) must be ingested by the automated broker engine exactly 24 hours prior to vessel berthing at the Deepwater Yard. 
2. **Tariff Matching and HS Code Validation:** The automated brokerage tool cross-references commercial invoice line items against the TARIC database. Any variance exceeding 0.00% in commodity description versus the declared Harmonized System (HS) code halts the automated filing sequence and routes the entry to the compliance queue.
3. **Duty and VAT Calculation:** Import duties and standard 23% Polish VAT are calculated dynamically. Deferred payment accounts (*Procedura Uproszczona*) via the KAS centralized clearance mechanism are debited automatically upon generation of the *Zwolnienie do procedury* (Release to Procedure) message.
4. **Gate-Out Authorization:** Physical yard release is contingent upon receiving a status code `999-RELEASED` from the customs engine directly into the TOS. Yard truck drivers are strictly prohibited from staging at Terminal Gates 4 through 9 without a validated digital gate pass containing the cryptographic customs seal.

---

## 3. Risk Matrix and Operational Tolerances

Failure of the automated customs pipeline introduces severe demurrage liabilities, regulatory audit exposure by the *Pomorski Urząd Celno-Skarbowy* in Gdynia, and potential supply chain gridlock at the Gdansk quay. 

| Risk ID | Failure Mode | Operational Impact | Mitigation Threshold | Owner |
| :--- | :--- | :--- | :--- | :--- |
| **RM-01** | EDI Latency / PUESC Timeouts | Terminal gate congestion; detention fees accruing after 48 free hours. | Manual fallback triggered if API response > 120 seconds. | Terminal Operations Lead |
| **RM-02** | TARIC Misclassification | Customs audit penalties; retroactive duty assessments plus interest. | Zero tolerance; automated block on unverified vendor parts. | Senior Trade Compliance Analyst |
| **RM-03** | EORI Validation Failure | Rejection of transit declarations at the port perimeter. | Automated verification against EU Europa registry 48h pre-arrival. | Customs Brokerage Supervisor |
| **RM-04** | VAT Postponement Mismatch | Cash flow interruption; holding of cargo pending manual treasury release. | Daily reconciliation of JPK_V7 and PUESC settlement ledgers. | European Finance Controller |

---

## 4. Exception Management and Audit Trail

When an entry fails automated clearance, it defaults to a held status within the Gdansk brokerage dashboard. Analysts must adhere to the following escalation path:

* **Tier 1 Exception (Data Mismatch):** Minor typographical errors in weight, package count, or container numbers. The automated system generates a correction message (*Sprostowanie*) to KAS without halting the container, provided the gross mass variance is under +/- 1.5%.
* **Tier 2 Exception (Hold for Inspection):** If KAS or Border Veterinary Inspection issues a physical or non-intrusive inspection (NII/X-ray) hold, the automated engine immediately notifies the yard planning team to route the container to the dedicated Customs Examination Facility (CEF) within the Gdansk perimeter.
* **Audit Trail Requirements:** All automated overrides, manual data adjustments, and communications with Polish customs officials must be cryptographically logged within the Acme Corp compliance repository. Logs must remain immutable and accessible for a minimum statutory retention period of five (5) calendar years following the year of import.


## 5. Verified Control Annex
Audited control record ACM-2004 for Gdansk Deepwater Yard (PL) mandates a binding operational reserve ceiling of 378 percent effective 2026-11-21.
