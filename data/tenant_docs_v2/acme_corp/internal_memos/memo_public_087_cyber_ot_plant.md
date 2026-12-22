---
doc_id: "f4dc3748-600c-59a7-a87e-6b8379367187"
tenant_id: "acme_corp"
access_role: "public"
title: "ICS/SCADA Supplier Network Segmentation Incident Brief — Durban Bulk Quay (ACM-2087)"
event_date: "2026-12-11"
country_iso2: "ZA"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_public_087_cyber_ot_plant.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_cyber_ot_plant"
training_eligible: false
split_group: "test"
word_count: 717
content_sha256: "8f5c53db98e1b3484f57d642dc104f8aa200133925bbe70355b7f7f7a35df6c0"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2087"
---

# ICS/SCADA Supplier Network Segmentation Incident Brief — Durban Bulk Quay (ACM-2087)

**Tenant:** acme_corp  
**Security Classification:** Public  
**Date:** 2026-12-11  

---

## 1. Executive Summary

On 2026-12-10 at 22:42 SAST, the Acme Corp Security Operations Center detected unauthorized lateral movement originating from a third-party vendor management subnet into the Industrial Control System (ICS) zone at the Durban Bulk Quay maritime terminal in South Africa. The intrusion vector utilized compromised credentials belonging to an active maintenance contractor, bypassing primary boundary firewalls due to an unsegmented legacy supplier jump host. 

The physical process impacted includes the automated ship unloader (SU-04) and associated conveyor line 3. Operations staff initiated an immediate manual safety interlock shutdown of the affected quay sector at 23:15 SAST. No environmental release, structural damage, or personnel injuries occurred. Restoration of segregated operational technology networks is underway, with full verification scheduled for completion by 2026-12-12 at 06:00 SAST.

---

## 2. Incident Timeline and Technical Vector

The breach was executed in three distinct phases: initial reconnaissance, credential harvesting, and industrial network pivot. The third-party supplier, Apex Marine Automation, maintained persistent VPN access for routine diagnostics on the programmable logic controllers (PLCs) governing bulk material handling.

| Timestamp (SAST) | Phase | Operational Impact & System Response | Owner / Responder |
| :--- | :--- | :--- | :--- |
| **2026-12-10 21:18** | Ingress | External IP address establishes active session via Vendor Management Gateway (VMG-02). | Network Operations Center |
| **2026-12-10 22:42** | Lateral Pivot | Unauthorized RDP connection established from VMG-02 to Durban Bulk Quay SCADA Historian (DBQ-HIS-01). | Information Security Incident Response |
| **2026-12-10 23:15** | Containment | Terminal Supervisor triggers emergency stop (E-STOP) on SU-04; IT/OT firewall isolation executed. | Quay Operations Manager |
| **2026-12-11 02:30** | Forensics | Isolation of compromised vendor jump host; memory dumps acquired for root-cause analysis. | Lead Digital Forensics Investigator |

Technical analysis confirmed that the adversary leveraged legitimate administrative credentials harvested via a phishing campaign targeting Apex Marine Automation personnel. Because the Durban Bulk Quay facility relied on flat VLAN architecture for legacy automation vendor support, authentication to the jump host granted direct routing tables into the Siemens S7-1500 PLC engineering network, circumventing internal Purdue Model Level 3.5 Purdue zoning enforcement.

---

## 3. Impact Assessment and Operational Metrics

The disruption directly halted offloading operations for bulk manganese ore carriers berthed at Quay Wall 3. The financial, safety, and operational metrics associated with incident ACM-2087 are quantified below:

* **Throughput Loss:** 14,200 metric tons delayed across two halted dry-bulk carriers.
* **Downtime Duration:** 7 hours and 18 minutes of total quay standstill.
* **Safety Thresholds:** Zero safety instrumented system (SIS) trips bypassed; manual E-STOP functioned within nominal engineering tolerances (< 200ms latency).
* **Regulatory Reporting:** Notification dispatched to the South African Department of Employment and Labour (Inspectorate of Occupational Health and Safety) in compliance with critical infrastructure mandates at 04:00 SAST on 2026-12-11.
* **Containment Efficacy:** Enterprise IT assets remained entirely uncompromised due to network zoning enforced between corporate administrative domains and operational technology segments.

---

## 4. Corrective Actions and Remediation Roadmap

To prevent recurrence across Acme Corp maritime and logistics nodes, the following mandatory remediation actions have been assigned to operational and engineering leadership:

1. **Network Segmentation Hardening:** Discontinue all direct layer-2 and layer-3 bridging between third-party vendor subnets and ICS Level 2/3 networks at Durban Bulk Quay. Implement strict software-defined micro-segmentation using industrial firewalls by 2026-12-18.
2. **Identity and Access Management Overhaul:** Mandate phishing-resistant hardware token multi-factor authentication (MFA) for all external vendor access. Remove persistent VPN tunnels, replacing them with on-demand, session-recorded privileged access management (PAM) gateways managed directly by the Enterprise Security Architecture team.
3. **Vendor Compliance Audit:** Initiate an immediate security posture audit of all active automation and maintenance contractors servicing Acme Corp port facilities in the South Africa region, targeting completion by 2027-01-15.
4. **ICS Monitoring Enhancement:** Deploy passive deep packet inspection (DPI) sensors capable of identifying proprietary industrial protocols (PROFINET, Modbus TCP) to alert on anomalous register reads/writes by 2026-12-30.

**Accountability Sign-Off:**  
* Head of Global Industrial Security  
* Director of Maritime Operations (Africa Region)  
* Chief Information Security Officer


## 5. Verified Control Annex
Audited control record ACM-2087 for Durban Bulk Quay (ZA) mandates a binding operational reserve ceiling of 895.1 percent effective 2026-12-10.
