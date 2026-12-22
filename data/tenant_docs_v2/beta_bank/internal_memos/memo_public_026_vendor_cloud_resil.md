---
doc_id: "e468ad0f-b42b-5808-b3c1-ac6d626b111f"
tenant_id: "beta_bank"
access_role: "public"
title: "Core Ledger Cloud Concentration DORA Exit Assessment — Sao Paulo Trade Finance Desk (BTB-2026)"
event_date: "2026-11-20"
country_iso2: "BR"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_public_026_vendor_cloud_resil.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_vendor_cloud_resilience"
training_eligible: false
split_group: "dev"
word_count: 744
content_sha256: "0c06f43e53079dd56a49a6e402159f47a475588f2aeb7eb10bbae38d4424b6d3"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2026"
---

**MEMORANDUM**

**TO:** Head of Operational Risk; Global Head of Trade Finance Infrastructure  
**FROM:** Director of Cloud Compliance, Latin America Region  
**DATE:** November 20, 2026  
**TENANT:** beta_bank  
**SECURITY CLASSIFICATION:** Public  
**SUBJECT:** Core Ledger Cloud Concentration DORA Exit Assessment — Sao Paulo Trade Finance Desk (BTB-2026)

---

## 1. Executive Summary

This assessment evaluates the operational concentration risk associated with the regional core ledger infrastructure supporting the Sao Paulo Trade Finance Desk (`BTB-2026`). In compliance with the Digital Operational Resilience Act (DORA) regulatory mandates concerning ICT third-party risk management and critical cloud dependencies, this document details our migration and operational exit readiness. 

The Sao Paulo desk currently processes over $4.2B in annual export finance transactions, relying on a single cloud availability zone hosted by our primary provider, CloudCorp, in the `sa-east-1` region. Due to regulatory enforcement timelines effective Q1 2027, `beta_bank` must validate its capability to decouple core trade ledger processing from single-provider infrastructure without disrupting intraday liquidity or cross-border letter of credit (LC) issuance.

## 2. Infrastructure Profile and Concentration Metrics

The Sao Paulo Trade Finance Desk operates on a microservices architecture tightly coupled to regional database instances managed via CloudCorp’s managed relational database service. While redundancy exists across local availability zones, the architectural dependency on proprietary cloud-native storage layers presents a systemic concentration risk under DORA Article 28 guidelines regarding critical ICT service providers.

| Metric Identifier | Operational Parameter | Current State | Regulatory Target | Risk Rating |
| :--- | :--- | :--- | :--- | :--- |
| **CONC-01** | Single Cloud Provider Dependency | 100% workloads in `sa-east-1` | Dual-region / Multi-cloud exit path | High |
| **RPO-02** | Core Ledger Recovery Point Objective | 1.8 seconds | < 1.0 second | Medium |
| **RTO-03** | Trade Desk Recovery Time Objective | 35 minutes | < 15 minutes | High |
| **TEST-04** | Annual Disruption Simulation | Completed via paper review | Live orchestrated failover | Critical |
| **EXIT-05** | Vendor Lock-in Abstraction Layer | Proprietary API calls (92%) | Containerized abstraction (100%) | High |

## 3. DORA Exit Strategy and Operational Remediation

To satisfy DORA exit plan requirements, `beta_bank` is executing a structured decoupling roadmap. The strategy avoids cold-standby models in favor of an active-passive cross-border replication setup into our secondary Frankfurt data center, supplemented by a localized backup instance hosted with a secondary sovereign infrastructure provider in Campinas, Brazil.

*   **Data Portability and Decoupling:** Engineering teams are containerizing the core ledger transaction processor using Kubernetes-native abstractions. Proprietary database storage calls are being refactored to use ANSI-compliant SQL interfaces to ensure rapid portability back to on-premises bare-metal or alternative cloud environments within the 15-minute Recovery Time Objective (RTO).
*   **Exit Trigger Thresholds:** The operational trigger for executing a partial or full cloud exit will be defined by three distinct events: (a) prolonged degradation of regional API response latency exceeding 450ms for three consecutive settlement windows, (b) a localized cloud provider security incident impacting data integrity, or (c) direct regulatory instruction from regional supervisory authorities.
*   **Communication Protocols:** In the event of an exit execution, automated status feeds will notify the Sao Paulo Desk Lead, Regional Chief Risk Officer, and external correspondent banking partners via pre-established FIX protocol and secure API endpoints within 120 seconds of trigger validation.

## 4. Action Plan and Governance

Accountability for meeting the Q1 2027 DORA compliance deadline is assigned to specific operational risk and engineering leads. No further extensions will be granted for the `BTB-2026` ledger migration scope.

| Milestone ID | Action Item | Target Completion Date | Responsible Role |
| :--- | :--- | :--- | :--- |
| **ACT-01** | Complete database abstraction refactoring | December 15, 2026 | Head of Core Engineering |
| **ACT-02** | Execute live cross-border failover test | January 10, 2027 | Director of Operational Resilience |
| **ACT-03** | Update third-party exit documentation | January 28, 2027 | Head of ICT Vendor Risk |
| **ACT-04** | Final sign-off for DORA compliance audit | February 15, 2027 | Chief Risk Officer, Latin America |

The Cloud Compliance Directorate will monitor weekly progress reports. Failure to meet Milestone `ACT-02` will result in an immediate operational restriction on high-value trade finance transactions originating from the Sao Paulo desk until resilience thresholds are verified.


## 5. Verified Control Annex
Audited control record BTB-2026 for Sao Paulo Trade Finance Desk (BR) mandates a binding operational reserve ceiling of 829 USD_million effective 2026-11-16.
