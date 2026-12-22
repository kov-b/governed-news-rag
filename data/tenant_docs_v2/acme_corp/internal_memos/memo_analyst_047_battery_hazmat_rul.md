---
doc_id: "fcfa840d-0648-56ee-bd8f-12664216b960"
tenant_id: "acme_corp"
access_role: "analyst"
title: "Lithium Cell Maritime Placarding & IMDG Audit Note — Durban Bulk Quay (ACM-2047)"
event_date: "2026-12-11"
country_iso2: "ZA"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_analyst_047_battery_hazmat_rul.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_battery_hazmat_rule"
training_eligible: false
split_group: "test"
word_count: 956
content_sha256: "fea5045b66feaf29d05528bf69a8d686cf2eb31d8bacb953bdf0fedccc04387c"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2047"
---

**Tenant:** acme_corp  
**Security Classification:** Analyst  
**Date:** 2026-12-11  
**Subject:** Lithium Cell Maritime Placarding & IMDG Audit Note — Durban Bulk Quay (ACM-2047)  

---

## 1. Executive Summary

On 2026-12-11, the Operations Compliance Directorate completed an unannounced physical and documentation audit of outbound lithium cell (UN 3480 / UN 3481) consolidated containers staging at the Durban Bulk Quay (Facility Code: ZADUR-04). This audit was triggered by prior intelligence regarding vessel-operator refusals at transshipment nodes in Port Louis and Singapore, linked to misdeclared State of Charge (SoC) thresholds and non-compliant container placards. 

The audit team sampled twelve 40-foot High Cube (40HC) containers slated for loading onto the *MV Southern Horizon* (Voyage 882B). Critical non-conformities were identified concerning International Maritime Dangerous Goods (IMDG) Code Amendment 41-22 compliance, specifically regarding Class 9 miscellaneous dangerous goods labels, Class 9 lithium battery marks, and verifiable shipper declaration certificates for SoC constraints exceeding 30%. Immediate operational holds have been placed on the affected units pending corrective repacking and re-placarding under the direct supervision of the Durban Port Authority Harbour Master's representative.

---

## 2. Audit Findings & Non-Conformity Breakdown

The physical verification protocols applied at Durban Bulk Quay evaluated physical integrity, exterior placarding visibility, stowage segregation distances, and dangerous goods (DG) documentation accuracy. Of the twelve containers inspected, seven exhibited critical compliance failures that present severe regulatory, financial, and safety liabilities.

| Container ID | UN Number | Declared Cargo | Identified Non-Conformity | Severity | Corrective Action Owner | Target Closure |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| TGHU-884102-3 | UN 3480 | Lithium Ion Cells (>100Wh) | Faded Class 9 placards; missing emergency contact phone number on exterior placard frames. | High | Senior Yard Logistics Manager | 2026-12-12 16:00 SAST |
| BMOU-552190-7 | UN 3481 | Lithium Ion Packed with Equipment | Incorrect UN number displayed (listed UN 3090 instead of UN 3481); lack of orientation arrows. | Critical | Lead Dangerous Goods Inspector | 2026-12-12 12:00 SAST |
| CGMU-309441-1 | UN 3480 | Lithium Ion Cells (Bulk) | SoC verification certificate missing from container pocket; container doors lacking required hazard warning panels. | Critical | Compliance Documentation Lead | 2026-12-12 10:00 SAST |
| HLXU-110294-8 | UN 3481 | Lithium Ion Contained in Equipment | Placards partially obscured by lashing straps; mismatch between weight on Multimodal Dangerous Goods Form and scale ticket. | Medium | Terminal Operations Supervisor | 2026-12-12 18:00 SAST |

The remaining eight containers passed baseline inspection criteria, including verifying that internal dunnage prevented short-circuiting and that air-ventilation requirements for temperature-sensitive chemistry variants were met. However, systemic documentation tracking failures were noted across the entire batch.

---

## 3. Regulatory & Operational Risk Analysis

The identification of mislabeled and improperly placarded lithium cell shipments at Durban Bulk Quay exposes Acme Corp to significant legal, financial, and environmental liabilities under both South African national law and international maritime treaties.

* **Statutory and Treaty Exposure:** Under the South African Merchant Shipping Act and the mandatory provisions of the IMDG Code (Amendment 41-22), failure to accurately placard dangerous goods or falsification of dangerous goods documentation constitutes a criminal offense by the shipper of record. Transgressions can result in port-state detention of the vessel, substantial financial penalties levied by Transnet National Ports Authority (TNPA), and blacklisting of Acme Corp as a verified shipper of non-compliant hazardous materials.
* **Safety and Thermal Runaway Hazards:** Lithium cells (UN 3480) transported at unverified States of Charge above the mandated 30% limit carry an exponentially increased risk of thermal runaway during sea transit, particularly given the elevated ambient temperatures prevalent on the Durban-to-Asia maritime corridor in December. The absence of correct Class 9 placards and emergency response numbers severely compromises the capability of shipboard firefighting crews to deploy appropriate suppression tactics (such as water cooling and isolation) in the event of an onboard battery fire.
* **Commercial and Schedule Impact:** The immediate detention of containers TGHU-884102-3, BMOU-552190-7, and CGMU-309441-1 prevents their loading onto the *MV Southern Horizon*. This introduces immediate demurrage costs, potential contractual breach penalties with downstream consignees in destination ports, and reputational degradation with vessel operators who maintain zero-tolerance policies for undeclared or improperly marked lithium cargo.

---

## 4. Corrective Action Plan & Mandatory Directives

To mitigate ongoing exposure at the Durban Bulk Quay and prevent recurrence across other regional export hubs, the following mandatory directives are effective immediately:

1. **Immediate Remediation (Zero-Tolerance Hold):** The Senior Yard Logistics Manager must ensure that all detained containers are moved to the designated Durban hazardous cargo isolation zone (Zone H-4) by 2026-12-12 08:00 SAST. Re-placarding with weather-resistant, IMO-compliant Class 9 placards and correct UN numbers must be executed under third-party surveyor oversight.
2. **Mandatory SoC Recertification:** The Compliance Documentation Lead shall audit the origin facility packing lists for all outgoing lithium shipments scheduled for the next 14 days. No container shall be released to the Durban Bulk Quay gate without a cryptographically verified State of Charge certificate issued by an accredited testing laboratory.
3. **Gate-In Protocol Update:** Effective 2026-12-13, the Terminal Operations Supervisor is instructed to institute a secondary visual checklist at the Durban Bulk Quay truck-gate. Any transport unit presenting with faded, damaged, or obstructed placards, or discrepancies exceeding 1% between declared and scaled gross mass, must be rejected at the gate without exception.
4. **Internal Compliance Review:** The Head of Global Risk and Compliance shall convene an emergency review session with the supply chain packing vendors responsible for the non-compliant units to determine root causes and enforce contractual remediation penalties by the end of Q4 2026.


## 5. Verified Control Annex
Audited control record ACM-2047 for Durban Bulk Quay (ZA) mandates a binding operational reserve ceiling of 202.3 percent effective 2026-12-08.
