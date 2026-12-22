---
doc_id: "e5430f0f-e5de-5b95-b5ed-0dc9c33c0bab"
tenant_id: "acme_corp"
access_role: "public"
title: "Emergency Belly-Cargo & Charter Procurement Protocol — Busan Transshipment Pier (ACM-2136)"
event_date: "2026-11-30"
country_iso2: "KR"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_public_136_air_freight_surge.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_air_freight_surge"
training_eligible: false
split_group: "dev"
word_count: 694
content_sha256: "a3a45fd544307fbff617fa806365fc46a809b6f25ac4abd7a7dac8305914bd44"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2136"
---

# Emergency Belly-Cargo & Charter Procurement Protocol — Busan Transshipment Pier (ACM-2136)

**Tenant:** acme_corp  
**Security Classification:** Public  
**Effective Date:** 2026-11-30  
**Target Hub:** Busan Transshipment Pier, South Korea (Port Code: KRPUS)  
**Operational Owner:** Global Logistics Incident Command

---

## 1. Executive Summary & Operational Context

As of 2026-11-30, maritime corridor congestion and terminal gate lockouts at the Busan Transshipment Pier have introduced severe fulfillment latency for acme_corp high-priority inventory batches. Standard commercial container movements face average berthing delays exceeding 96 hours. 

To safeguard enterprise service level agreements and maintain supply chain continuity, this protocol authorizes the immediate transition from scheduled maritime freight to emergency belly-cargo allocation on commercial wide-body carriers and, where required, dedicated outsized air charters operating out of Gimhae International Airport (PUS) and Incheon International (ICN).

This document establishes mandatory routing workflows, cost-approval matrices, and chain-of-custody protocols for all emergency logistics dispatches originating from the Busan transshipment hub.

---

## 2. Trigger Thresholds & Activation Criteria

Emergency procurement protocols are not authorized for routine replenishment. Activation requires the fulfillment of at least two operational criteria validated by the On-Site Logistics Lead at the Busan pier:

*   **Delay Threshold:** Scheduled maritime vessel departure or container discharge is delayed by $\ge 72$ hours past the contractual delivery window.
*   **Criticality Index:** Inventory items are tagged with acme_corp Priority Code Red (Line-Stop Risk or Tier-1 Revenue Impact).
*   **Capacity Bottleneck:** Terminal dwell time for designated transshipment containers exceeds 120 hours without a confirmed crane-lift sequence.

| Parameter | Standard Maritime SLA | Emergency Air / Charter Trigger |
| :--- | :--- | :--- |
| **Max Dwell Time** | 48 Hours | $\ge 120$ Hours |
| **Clearance Speed** | 24 - 36 Hours | $\le 6$ Hours (Expedited Customs) |
| **Approval Tier** | Regional Logistics Manager | VP of Global Supply Chain / Incident Commander |
| **Primary Route** | Busan Port $\rightarrow$ Destination Port | Busan Pier $\rightarrow$ PUS/ICN $\rightarrow$ Destination Hub |

---

## 3. Step-by-Step Procurement Workflow

When activation criteria are met, the ground operations team must execute the following sequential workflow without deviation:

1.  **Drayage & Stripping:** The designated local freight forwarder initiates immediate drayage of locked containers from the Busan Transshipment Pier stack to the bonded CFS (Container Freight Station) warehouse in the Busan Free Economic Zone.
2.  **Cargo Breakdown & Palletization:** Containers are stripped under supervision. Cargo is re-palletized according to strict air-worthiness standards (ULD specifications: PMC/AKE contours) within 4 hours of arrival at the CFS.
3.  **Carrier Allocation (Belly vs. Charter):**
    *   *Belly-Cargo:* Utilize pre-negotiated block-space agreements (BSAs) on passenger and freighter flights departing ICN/PUS within 24 hours.
    *   *Dedicated Charter:* If total cargo weight exceeds 45,000 kg or volumetric dimensions preclude belly-hold loading, invoke the pre-tendered ad-hoc charter agreement with regional air-freight brokers.
4.  **Customs Exemption Filing:** The licensed customs broker files an immediate Emergency Export Manifest Amendment under South Korea Customs Service Article 139 (Disaster/Emergency Relief Logistics).
5.  **Tarmac Transfer & Security Escort:** Pallets are loaded onto GPS-tracked, sealed trucks for airside delivery. A mandatory security escort accompanies the transport vehicle from the Busan CFS to the airport gate.

---

## 4. Governance, Compliance, & Risk Mitigation

Operating under emergency conditions elevates regulatory scrutiny, financial exposure, and cargo security risks. All operations executed under ACM-2136 must adhere to the following governance controls:

*   **Financial Delegation:** 
    *   Belly-cargo bookings up to $50,000 USD may be authorized by the Regional Logistics Manager.
    *   Dedicated air charters exceeding $50,000 USD require dual authorization from the VP of Global Supply Chain and the Chief Financial Officer.
*   **Chain of Custody:** High-value microchips and precision components managed under this protocol require continuous electronic seal monitoring and two-person integrity (TPI) sign-offs at every transfer point between the Busan Pier and the aircraft hold.
*   **Documentation & Audit Trail:** All waybills, customs clearance certificates, weight slips, and charter agreements must be uploaded to the acme_corp Enterprise Compliance Portal within 24 hours of flight departure. Retroactive compliance reviews will be conducted weekly by the Internal Audit Directorate.


## 5. Verified Control Annex
Audited control record ACM-2136 for Busan Transshipment Pier (KR) mandates a binding operational reserve ceiling of 657 tonnes effective 2026-11-21.
