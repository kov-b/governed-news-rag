---
doc_id: "a819dbe5-cc0e-5afb-aba3-3499e301863d"
tenant_id: "acme_corp"
access_role: "public"
title: "ICS/SCADA Supplier Network Segmentation Incident Brief — Durban Bulk Quay (ACM-2117)"
event_date: "2026-12-11"
country_iso2: "ZA"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/acme_corp/internal_memos/memo_public_117_cyber_ot_plant.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_cyber_ot_plant"
training_eligible: false
split_group: "test"
word_count: 780
content_sha256: "3ede27a55f21338fdd910db8efd0f750f28b0e075de860b1a991c2b5e01bd657"
untrusted_text: false
is_adversarial: false
ref_code: "ACM-2117"
---

# ICS/SCADA Supplier Network Segmentation Incident Brief — Durban Bulk Quay (ACM-2117)

**Tenant:** acme_corp  
**Classification:** Public  
**Incident ID:** ACM-2117  
**Location:** Durban Bulk Quay, South Africa (ZA)  
**Date:** 2026-12-11  
**Author:** Head of Industrial Cybersecurity Operations  

---

## 1. Executive Summary

On 2026-12-11 at 03:14 UTC, the Security Operations Center (SOC) detected unauthorized lateral movement originating from a third-party vendor management subnet into the Industrial Control Systems (ICS) demilitarized zone (DMZ) at the Durban Bulk Quay facility. The intrusion leveraged compromised supplier credentials to bypass perimeter firewalls, exploiting a legacy segmentation rule left active following a terminal automation upgrade. 

Automated containment protocols successfully isolated the affected programmable logic controllers (PLCs) and Supervisory Control and Data Acquisition (SCADA) historical servers within 22 minutes of initial detection. Operational impact was restricted to a controlled, 45-minute pause in ship-to-shore gantry crane operations and bulk conveyor line 4. No physical damage, environmental release, or safety system overrides occurred. This brief details the technical vector, containment actions, regulatory notifications, and remediation milestones required to restore standard supplier access governance.

---

## 2. Incident Timeline and Technical Vector

The breach commenced via an external maintenance jump host managed by an approved automation tier-2 supplier. Threat actors utilized valid, stolen session tokens belonging to a contracted field engineer to authenticate against the Durban facility's remote access gateway. 

Upon successful authentication, the threat actor scanned internal routing tables and identified a misconfigured firewall rule on the boundary gateway separating the Enterprise IT network from the OT/ICS zone. This rule allowed unmonitored SSH and proprietary SCADA protocol tunneling under the assumption of routine vendor maintenance windows.

| Timestamp (UTC) | Event Description | Technical Component | Action Taken |
| :--- | :--- | :--- | :--- |
| **03:14** | Anomaly detected in outbound DNS queries | Enterprise Gateway / Supplier VLAN | SIEM rule triggered high-entropy traffic alert. |
| **03:19** | Unauthorized internal port scan observed | ICS DMZ Firewall | Automated alert dispatched to On-Call ICS Engineer. |
| **03:26** | SCADA HMI heartbeat latency spike | Bulk Quay Control Room Server 02 | Operators initiated manual supervisory override. |
| **03:31** | Full network quarantine executed | Core OT Switches (Durban-Bulk-01) | Security Operations Lead isolated supplier VLAN. |
| **04:12** | System integrity verification completed | Safety Instrumented Systems (SIS) | Zero unauthorized firmware modifications confirmed. |

---

## 3. Impact Assessment and Risk Analysis

The operational impact was contained due to the rigid physical and logical separation of the Safety Instrumented Systems (SIS) from the basic process control system (BPCS). Because the SIS operates on independent, non-networked logic solvers, core emergency shutdown capabilities remained fully functional throughout the incident.

| Risk Category | Severity | Assessed Impact | Mitigation Status |
| :--- | :--- | :--- | :--- |
| **Operational** | Medium | 45-minute cessation of bulk vessel loading operations. | Resolved; queue cleared by 07:00 UTC. |
| **Regulatory** | Low | South African Cybercrimes Act reporting threshold evaluated. | Legal Counsel completed preliminary notification. |
| **Reputational**| Low | Public classification assigned; no customer data compromised. | Corporate Communications brief distributed. |
| **Supply Chain**| High | Third-party vendor credential hygiene compromised. | Vendor access rights globally revoked pending audit. |

The root vulnerability stemmed from a failure in the supplier lifecycle management process. Specifically, the temporary firewall exception granted for the automation upgrade in October 2026 was not decommissioned upon project completion, violating the internal Zero-Trust Network Access (ZTNA) policy for industrial environments.

---

## 4. Remediation Action Plan

To prevent recurrence across all global bulk terminal assets, the Enterprise Risk and Operational Technology Security committees have mandated the following corrective actions, effective immediately.

1. **Immediate Revocation of Vendor Access:** The Head of Vendor Risk Management has globally suspended all third-party remote access credentials for Durban Bulk Quay until mandatory Multi-Factor Authentication (MFA) hardware tokens are deployed.
2. **Firewall Rule Audit:** The Network Engineering team must complete a comprehensive review of all IT/OT boundary gateways across the South African regional portfolio, verifying that no temporary bypass rules remain active past their approved expiration date.
3. **Micro-Segmentation Enforcement:** The Industrial Cybersecurity Operations group will implement software-defined micro-segmentation around all SCADA HMIs and engineering workstations by the end of Q1 2027, ensuring that even compromised supplier hosts cannot traverse directly to operational controllers.
4. **Policy Enforcement and Review:** The Compliance Officer will update the Third-Party Operational Security Standard to enforce automated revocation scripts that terminate vendor network access precisely at the expiration of scheduled work orders.


## 5. Verified Control Annex
Audited control record ACM-2117 for Durban Bulk Quay (ZA) mandates a binding operational reserve ceiling of 221.4 percent effective 2026-12-03.
