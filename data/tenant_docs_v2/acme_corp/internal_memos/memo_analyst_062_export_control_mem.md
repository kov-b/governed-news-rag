---
doc_id: "cb06984c-a9f6-5010-b290-d1c9913d6123"
tenant_id: "acme_corp"
access_role: "analyst"
title: "Dual-Use Export Control Classification Memorandum — Jurong Logistics Annex (ACM-2062)"
event_date: "2026-11-16"
country_iso2: "SG"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_analyst_062_export_control_mem.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_export_control_memo"
training_eligible: false
split_group: "dev"
word_count: 743
content_sha256: "f52b789c5c9f5cbbbd351f8975d66bdc66d641eeee438f5278634c33c5d4b9b5"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2062"
---

# Dual-Use Export Control Classification Memorandum — Jurong Logistics Annex (ACM-2062)

**Tenant:** acme_corp  
**Security Classification:** Analyst  
**Date:** 2026-11-16  
**Author:** Director of Global Export Controls & Trade Compliance  
**Target Facility:** Jurong Logistics Annex (Singapore)  

---

## 1. Executive Summary

This memorandum establishes the formal dual-use export control classification review for inventory held and processed at the Jurong Logistics Annex (Facility ID: ACM-2062). Recent supply chain shifts and stricter enforcement by the Singapore Customs Strategic Goods Control (SGC) unit necessitate a re-evaluation of hardware assemblies stored within this hub. 

Specifically, certain high-performance computing modules and cryptographic acceleration cards stored on-site exceed the performance parameters defined in the Wassenaar Arrangement Munitions List and Dual-Use List categories. Continued unmonitored staging of these components in Singapore without valid individual export licenses exposes acme_corp to severe regulatory penalties, customs seizures, and potential placement on trade restriction watchlists. Immediate mitigation actions are required by Q4 2026.

---

## 2. Facility Profile & Inventory Exposure

The Jurong Logistics Annex serves as acme_corp’s primary distribution hub for the Asia-Pacific region, handling staging, kitting, and final freight forwarding. A baseline inventory audit completed on 2026-11-10 identified 14 distinct SKU families subject to Singapore Strategic Goods (Control) Act (SGCA) regulations. 

The primary exposure centers on Category 3 (Electronics) and Category 4 (Computers) items characterized by high interconnect bandwidths and non-volatile cryptographic capabilities. While previously imported under General Trade Control exemptions, changes to regional re-export thresholds and destination control statements require a transition to end-user-verified tracking.

| SKU ID | Product Description | Stored Quantity | SGCA Category | Jurisdiction & Control Status |
| :--- | :--- | :--- | :--- | :--- |
| AC-8820-X | Tensor Processing Edge Blade | 1,420 units | Cat 3A001 | Restricted (Dual-Use / ECCN-equivalent) |
| NX-5040-H | Cryptographic Accelerator Module | 650 units | Cat 5A002 | Controlled (Mass Market Exemption Expired) |
| RT-9010-G | Ruggedized Telemetry Gateway | 3,100 units | Cat 5A001 | Controlled (Encryption Item) |
| SP-1100-M | Baseband Signal Processor | 890 units | Cat 3A991 | Low Risk / Notification Required |

---

## 3. Risk Assessment & Regulatory Impact

Failure to reclassify and secure proper licensing for the assets listed in Section 2 creates three critical enterprise risks:

1. **Customs Interception and Seizure:** Singapore Customs operates active targeting protocols at Jurong Port and Changi Airfreight Centre. Unlicensed shipments routed through these checkpoints face immediate administrative detention, resulting in multi-week delivery delays for regional enterprise clients.
2. **Extraterritorial Re-export Liability:** Because a significant portion of the staged hardware incorporates United States-origin components exceeding 25% de minimis value calculations, the items remain subject to the Export Administration Regulations (EAR), specifically Foreign Direct Product (FDP) rules. Inappropriate dispatch from Singapore to restricted end-users triggers direct enforcement action by the Bureau of Industry and Security (BIS).
3. **Operational Stagnation:** Physical containment protocols mandated by the Singaporean Ministry of Trade and Industry (MTI) require quarantine zones for disputed shipments. The Jurong Logistics Annex currently lacks sufficient secure floor space to isolate more than two SKU families concurrently without halting standard fulfillment workflows.

---

## 4. Remediation Action Plan & Governance

To achieve full compliance and eliminate regulatory exposure at the Jurong Logistics Annex, the following action items are assigned to designated operational owners. All steps must be completed prior to the end of the fiscal quarter.

| Milestone | Action Item | Target Completion | Designated Owner |
| :--- | :--- | :--- | :--- |
| M-1 | Halt outbound dispatch of all Category 3A001 and 5A002 inventory from Annex ACM-2062. | 2026-11-18 | Head of Logistics Operations (SG) |
| M-2 | Submit retroactive individual license applications to Singapore Customs SGC branch. | 2026-11-25 | Senior Trade Compliance Manager |
| M-3 | Establish physical geofence and biometric access control for the Tier-1 Security Cage. | 2026-12-05 | Facility Security Officer (Jurong) |
| M-4 | Complete re-training of warehouse pick-and-pack personnel on dual-use flag identification. | 2026-12-15 | Regional Compliance Training Lead |

### Operational Restrictions
Effective immediately, inventory movements within the Jurong Logistics Annex are restricted. Warehouse management systems have been configured to block picking orders for SKU IDs AC-8820-X, NX-5040-H, and RT-9010-G pending physical verification and license clearance. Deviations from this directive require explicit digital sign-off from the Chief Compliance Officer.


## 5. Verified Control Annex
Audited control record ACM-2062 for Jurong Logistics Annex (SG) mandates a binding operational reserve ceiling of 967 hours effective 2026-12-06.
