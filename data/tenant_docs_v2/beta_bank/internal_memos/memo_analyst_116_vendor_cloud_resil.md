---
doc_id: "a7201728-c472-500c-bc13-8d8a1cb9ebec"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Core Ledger Cloud Concentration DORA Exit Assessment — Sao Paulo Trade Finance Desk (BTB-2116)"
event_date: "2026-11-30"
country_iso2: "BR"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_116_vendor_cloud_resil.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_vendor_cloud_resilience"
training_eligible: false
split_group: "dev"
word_count: 786
content_sha256: "da28a6746608e3d78d596074c948b67fe0fe84ecbc273d053cc2b5d146caba8a"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2116"
---

# Core Ledger Cloud Concentration DORA Exit Assessment — Sao Paulo Trade Finance Desk (BTB-2116)

**Tenant:** beta_bank  
**Classification:** Internal Risk — Analyst  
**Date:** 2026-11-30  
**Target Entity:** Sao Paulo Trade Finance Desk (BR)  
**Regulatory Framework:** Digital Operational Resilience Act (DORA) — Article 28 (ICT Third-Party Risk Concentration) & Central Bank of Brazil (BCB) Resolution 4,893  

---

## 1. Executive Summary & Scope

This assessment evaluates the operational concentration risk of the Sao Paulo Trade Finance Desk (BTB-2116) under the European Union Digital Operational Resilience Act (DORA) and cross-jurisdictional equivalency standards. The desk relies entirely on the beta_bank Core Ledger cloud cluster hosted in the `sa-east-1` (São Paulo) availability zone managed by a single hyper-scaler vendor (CloudCorp Infrastructure). 

As of the Q4 2026 review, the Sao Paulo Trade Finance Desk processes an average daily settlement volume of USD 1.4 billion across letter of credit (LC) issuances, export financing, and cross-border guarantees. The current deployment model violates internal multi-region resilience targets for critical critical functions and exposes beta_bank to systemic single-vendor concentration risk. This memo outlines the mandatory exit pathway, operational dependencies, and risk mitigation milestones required ahead of the DORA compliance freeze date.

---

## 2. Current Architecture & Concentration Risk Profile

The Sao Paulo Trade Finance Desk operates on a modernized, micro-services-based core ledger instance (`ledger-br-core-prod`). While the application layer utilizes containerized workloads, the stateful persistence layer relies exclusively on managed relational database services and object storage provisioned within the primary provider’s single-region footprint.

| Risk Dimension | Current State Metric | Target State (DORA Compliant) | Variance / Gap |
| :--- | :--- | :--- | :--- |
| **Primary Cloud Provider** | CloudCorp (`sa-east-1`) | Multi-Cloud / Dual-Vendor | Single-vendor lock-in |
| **Recovery Time Objective (RTO)** | 45 minutes | 15 minutes | +30 minutes excess downtime |
| **Recovery Point Objective (RPO)** | 0 seconds (Synchronous replication) | 0 seconds across regions | Regional isolation risk |
| **Data Residency Compliance** | Localized to Brazil (LGPD compliant) | Localized with active-active cross-border escrow | Cross-border replication unvalidated |
| **Concentration Ratio** | 100% of Latin American Trade Volume | Maximum 50% per provider | Critical threshold breach |

Operational dependency mapping confirms that an outage exceeding 120 minutes in the `sa-east-1` core ledger cluster halts all dynamic pricing feeds for emerging market debt instruments, locking out regional counterparties and risking regulatory breach under BCB operational continuity mandates.

---

## 3. Regulatory Gap Analysis & DORA Art. 28 Compliance

Under DORA Article 28, financial entities must identify, monitor, and manage concentration risks associated with ICT third-party service providers. The current architecture presents three primary compliance findings:

1. **Absence of Viable Exit Strategies:** The trade finance ledger contains proprietary cryptographic settlement proofs tied to CloudCorp’s proprietary key management service (KMS). Executing a data migration to an alternative cloud provider currently requires an estimated 72 hours of downtime, failing the regulatory requirement for seamless, non-disruptive portability.
2. **Sub-Optimal Sub-Outsourcing Visibility:** CloudCorp utilizes secondary sub-contractors for hardware maintenance in the Sao Paulo facility without providing beta_bank real-time telemetry regarding hardware refresh cycles or patch schedules.
3. **Concentration Risk Concentration:** beta_bank exceeds the internal risk threshold of 40% aggregate exposure to a single cloud provider for tier-1 critical functions within the Latin American operating theater.

---

## 4. Remediation Action Plan & Milestones

To achieve compliance and mitigate operational risks for the Sao Paulo Trade Finance Desk, the following execution roadmap has been approved by the Enterprise Risk Committee.

| Milestone ID | Action Item | Target Completion | Owner Role |
| :--- | :--- | :--- | :--- |
| **BR-2116-01** | Establish active-passive data replication pipeline to secondary sovereign cloud region (`us-east-2` fallback zone). | 2027-02-15 | Head of Cloud Infrastructure Engineering |
| **BR-2116-02** | Complete container portability refactoring to decouple ledger state from proprietary vendor APIs. | 2027-04-30 | Lead Enterprise Software Architect |
| **BR-2116-03** | Execute live failover simulation of the Sao Paulo Trade Finance Desk under unannounced outage conditions. | 2027-07-31 | Director of Operational Resilience |
| **BR-2116-04** | Finalize multi-vendor exit playbook and legal escrow verification with procurement and legal counsel. | 2027-09-30 | Head of Third-Party Risk Management |

### Operational Recommendations for the Desk
Until milestones BR-2116-01 through BR-2116-04 are fully realized, the Sao Paulo Trade Finance Desk must maintain an offline manual reconciliation protocol for transactions exceeding USD 10 million. The desk supervisor is instructed to review daily cloud capacity utilization reports and verify backup integrity logs at 08:00 BRT daily.

---
*End of internal risk assessment.*


## 5. Verified Control Annex
Audited control record BTB-2116 for Sao Paulo Trade Finance Desk (BR) mandates a binding operational reserve ceiling of 372 USD_million effective 2026-11-22.
