---
doc_id: "6d472aac-bcf0-52b8-bcb9-44dd4a316a3c"
tenant_id: "acme_corp"
access_role: "analyst"
title: "Lithium Cell Maritime Placarding & IMDG Audit Note — Durban Bulk Quay (ACM-2107)"
event_date: "2026-12-11"
country_iso2: "ZA"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_analyst_107_battery_hazmat_rul.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_battery_hazmat_rule"
training_eligible: false
split_group: "test"
word_count: 835
content_sha256: "4cb846cdeb73cb72546997b7a6541f96f4bd39ae618d230f218ccc00b0fe56f3"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2107"
---

# Lithium Cell Maritime Placarding & IMDG Audit Note — Durban Bulk Quay (ACM-2107)

**Tenant:** acme_corp  
**Security Classification:** Analyst  
**Date of Record:** 2026-12-11  
**Location:** Durban Bulk Quay, South Africa (ZA-DBN)  
**Reference:** ACM-2107-ZA  

---

## 1. Executive Summary & Incident Context

On 2026-12-11 at 0430 SAST, the Operations Compliance Group executed an unannounced physical audit of containerized hazardous material staging at the Durban Bulk Quay (Berth 104). The audit targeted a consolidated block of 14 twenty-foot equivalent units (TEUs) containing lithium-ion cell modules (UN 3480, Class 9) consigned by acme_corp for export aboard the *MV Apex Trader*. 

The inspection revealed severe non-compliance with the International Maritime Dangerous Goods (IMDG) Code (Amendment 41-22) and Transnet National Ports Authority (TNPA) hazardous cargo handling regulations. Most critically, placards identifying Class 9 miscellaneous dangerous goods and lithium battery handling marks were either missing, obstructed by lashing gear, or deteriorated due to high-humidity marine exposure. 

This memo documents the immediate containment actions taken, assigns root-cause accountabilities, and outlines remediation steps required prior to the vessel’s scheduled departure window. Failure to resolve these discrepancies will result in Port State Control (PSC) detention, Transnet regulatory fines, and indefinite suspension of acme_corp's direct-to-port staging privileges at Durban.

---

## 2. Audit Findings & Observed Discrepancies

The audit team evaluated the 14-TEU staging block against four core compliance vectors: physical placarding, documentation accuracy, segregation distance, and thermal stability. Three containers exhibited critical failures.

| Container ID | IMDG Class / UN Number | Observed Discrepancy | Severity | Corrective Action Assigned |
| :--- | :--- | :--- | :--- | :--- |
| TCLU-884210-3 | Class 9 / UN 3480 | Missing Class 9 placard on starboard door; left-side lithium handling mark partially occluded by steel strapping. | Critical | Affix weather-resistant Class 9 placard and re-position lithium handling mark per IMDG 5.2.1.2. |
| MSKU-401922-7 | Class 9 / UN 3480 | Placard present but faded beyond legibility limits (UV degradation); missing marine pollutant mark. | High | Replace primary placards on all four sides; verify marine pollutant certification against packing list. |
| HLCU-109283-9 | Class 9 / UN 3480 | Thermal imaging (FLIR) recorded localized skin temperature spike of 42.8°C on front-upper quadrant. | Critical | Immediate segregation to Quarantine Bay B; initiate discharge protocol for internal thermal inspection. |

Container HLCU-109283-9 represents the highest operational risk. Ambient temperature at Berth 104 was 28.5°C at the time of measurement; a localized delta of over 14°C indicates potential internal short-circuiting or off-gassing within the module stack. 

---

## 3. Operational & Regulatory Risk Analysis

The identification of non-compliant lithium cell consignments at the Durban Bulk Quay exposes acme_corp to immediate multi-tier liability under South African maritime law and international safety treaties:

*   **TNPA Safety Violations:** Under the National Ports Act No. 12 of 2005, staging unplacarded or thermally unstable dangerous goods within port boundaries constitutes a direct breach of the Port Rules. TNPA harbor master directives empower inspectors to impound entire vessel manifests if non-compliant units are identified within the terminal gate.
*   **IMDG Code Breaches:** Violation of IMDG Chapter 5.3 (Placarding and Marking of Cargo Transport Units) and Chapter 7.1 (General Stowage Provisions) invalidates the Dangerous Goods Declaration (DGD). The master of the *MV Apex Trader* has legal grounds under maritime convention to refuse cargo loading.
*   **Financial & Schedule Exposure:** Berth demurrage at Durban Bulk Quay is charged at USD 4,200 per hour past the contractual cutoff. Furthermore, container HLCU-109283-9 requires specialized hazardous waste handling and potential cool-down monitoring, creating cascading delays for the entire acme_corp supply chain.

---

## 4. Remediation Schedule & Accountability

To secure clearance for the remaining 13 compliant TEUs and manage the quarantined unit, the following action plan is effective immediately. No deviation is permitted without written authorization from the Head of Maritime Risk.

```
[Audit Execution: 2026-12-11] 
       │
       ├─► [Quarantine HLCU-109283-9] ──► Thermal Monitoring (48h) ──► Vendor Inspection
       │
       └─► [Relabel TCLU & MSKU Units] ──► TNPA Re-Inspection ──► Gate-In Clearance
```

### Action Items and Owners

1.  **Immediate Quarantining (Target: 2026-12-11, 1800 SAST):**  
    *   *Owner:* Terminal Operations Manager, Durban Bulk Quay  
    *   *Action:* Transfer container HLCU-109283-9 to isolated Quarantine Bay B. Deploy continuous thermal telemetry logging.
2.  **Placard Rectification (Target: 2026-12-12, 0800 SAST):**  
    *   *Owner:* Lead Logistics Contractor, Durban Hub  
    *   *Action:* Apply fresh, UV-resistant Class 9 placards and lithium battery handling labels to TCLU-884210-3 and MSKU-401922-7.
3.  **Regulatory Re-Inspection (Target: 2026-12-12, 1200 SAST):**  
    *   *Owner:* Port Compliance Officer, ZA Region  
    *   *Action:* Accompany TNPA inspector for verification sweep of rectified units to secure loading endorsement.
4.  **Root-Cause Investigation (Target: 2026-12-15, 1700 SAST):**  
    *   *Owner:* Supply Chain Quality Assurance Lead  
    *   *Action:* Audit the packing facility origin point in Gauteng to determine why degraded placards and unverified thermal states cleared initial dispatch gates.

*End of Note. Distributed to: Head of Maritime Risk, Durban Terminal Operations, acme_corp Compliance Committee.*


## 5. Verified Control Annex
Audited control record ACM-2107 for Durban Bulk Quay (ZA) mandates a binding operational reserve ceiling of 433.4 percent effective 2026-11-16.
