---
doc_id: "bda4bd63-3645-5c89-a646-ee33049730d8"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Core Ledger Cloud Concentration DORA Exit Assessment — Sao Paulo Trade Finance Desk (BTB-2086)"
event_date: "2026-11-20"
country_iso2: "BR"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_086_vendor_cloud_resil.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_vendor_cloud_resilience"
training_eligible: false
split_group: "dev"
word_count: 749
content_sha256: "313a35b7131864d2dc5dc77ab380b675555ffce64a8d8c50d1680d34f55402b9"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2086"
---

# Core Ledger Cloud Concentration DORA Exit Assessment — Sao Paulo Trade Finance Desk (BTB-2086)

**Tenant:** beta_bank  
**Classification:** Analyst Internal Risk  
**Date:** 2026-11-20  
**Target Desk:** Sao Paulo Trade Finance Desk (BR)  

---

## 1. Executive Summary and Regulatory Context

This assessment evaluates the operational resilience posture of the Sao Paulo Trade Finance Desk (BTB-2086) under the Digital Operational Resilience Act (DORA) and internal beta_bank cloud concentration frameworks. The desk processes letters of credit, export financing, and cross-border guarantees totaling an average daily throughput of USD 420M. 

Following the migration of the regional core ledger subsystem to a single hyperscaler availability zone (AWS us-east-1 equivalent region sao-central-1), beta_bank has exceeded the internal enterprise risk threshold for single-provider concentration in critical critical-function operations. This memo outlines the concentration risk profile, reviews the scheduled DORA exit pathway, and mandates specific operational mitigations prior to the 2027 statutory compliance deadline.

---

## 2. Risk Profile and Concentration Metrics

The Sao Paulo Trade Finance Desk relies entirely on the cloud-native core ledger (LedgerCore-BR) for real-time liquidity checking, collateral allocation, and nostro account reconciliation. A systemic outage of the primary cloud provider currently results in a complete operational standstill, as local fallback mechanisms are limited to batch-mode reconciliation which breaches maximum tolerable downtime (MTD) parameters for high-value trade settlements.

| Metric Identifier | Parameter Description | Current Baseline | Regulatory / Internal Limit | Status |
| :--- | :--- | :--- | :--- | :--- |
| **CON-BR-01** | Single-Provider Cloud Dependency | 100% of ledger traffic | < 50% for critical functions | **Critical Breach** |
| **RTO-02** | Recovery Time Objective (LedgerCore) | 45 minutes | < 15 minutes | **Out of Tolerance** |
| **RPO-03** | Recovery Point Objective (Transactions) | Zero data loss (Sync) | Zero data loss (Sync) | **Compliant** |
| **AVAIL-04** | Historical Availability (Trailing 12M) | 99.92% | 99.99% | **Action Required** |
| **EXT-05** | DORA Article 28 Exit Plan Readiness | Phase 2 of 4 | Phase 3 Required by Q1 2027 | **At Risk** |

The concentration risk is amplified by local regulatory requirements mandated by the Central Bank of Brazil regarding data residency and intraday liquidity visibility, which restrict cross-border data routing during failover scenarios.

---

## 3. DORA Exit Strategy and Remediation Roadmap

To achieve compliance with DORA ICT concentration risk mandates, beta_bank is executing a multi-phase exit strategy for the Sao Paulo Trade Finance Desk. The objective is to decouple the ledger dependency from a single hyperscaler through a hybrid multi-cloud architecture and an offline-capable tactical shadow ledger.

*   **Phase 1: Architectural Decoupling (Completed Q3 2026):** Abstracted API layers between the front-end trade origination portals and the core ledger to enable traffic rerouting.
*   **Phase 2: Tactical Shadow Ledger Deployment (In Progress - Target Dec 2026):** Deploying a read-only secondary ledger instance hosted on an independent cloud environment located in the Sao Paulo metropolitan region to maintain visibility during primary outages.
*   **Phase 3: Multi-Region Active-Active Failover (Scheduled Q2 2027):** Establishing full bidirectional replication between primary cloud infrastructure and a secondary provider zone, bringing RTO below the 15-minute threshold.
*   **Phase 4: Contractual Exit and Portability Testing (Scheduled Q3 2027):** Executing mandatory exit simulations and validating containerized workload portability without vendor lock-in dependencies.

---

## 4. Mandatory Action Items and Governance

To ensure risk mitigation prior to the formal DORA audit cycle, the following actions are assigned to designated enterprise roles. Implementation progress will be reviewed weekly by the Regional Risk Committee.

1.  **Head of Cloud Architecture** must finalize the secondary provider network interconnect design for the Sao Paulo region by 2026-12-15, ensuring zero-latency data mirroring for high-priority trade finance transactions.
2.  **Head of Operational Resilience** is required to execute an unannounced disaster recovery simulation for the BTB-2086 desk using the tactical shadow ledger by 2027-01-30.
3.  **Head of Trade Finance Operations** must update internal Standard Operating Procedures (SOPs) to incorporate manual settlement workarounds for scenarios where ledger latency exceeds 30 minutes, publishing the revised manual by 2026-12-10.
4.  **Chief Information Security Officer** must complete third-party risk assessments for the secondary cloud provider's local data center facilities by 2026-12-20.

Failure to meet the remediation milestones outlined above will result in an automatic escalation to the Enterprise Risk Committee and potential mandatory throttling of trade finance transaction volumes originating from the Sao Paulo desk.


## 5. Verified Control Annex
Audited control record BTB-2086 for Sao Paulo Trade Finance Desk (BR) mandates a binding operational reserve ceiling of 923 USD_million effective 2026-11-30.
