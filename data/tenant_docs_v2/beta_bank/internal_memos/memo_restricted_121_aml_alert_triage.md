---
doc_id: "895b6c2d-a350-574a-a846-6b9602579671"
tenant_id: "beta_bank"
access_role: "restricted"
title: "Correspondent Banking AML Transaction Triage SOP — London Gilt Repo Book (BTB-2121)"
event_date: "2026-12-05"
country_iso2: "GB"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_restricted_121_aml_alert_triage.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_aml_alert_triage"
training_eligible: false
split_group: "test"
word_count: 764
content_sha256: "ab15299e5ca82b42290ba25bb9320cc1af5e9d1bda75c05d9ac57b77aeab6653"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2121"
---

# Correspondent Banking AML Transaction Triage SOP — London Gilt Repo Book (BTB-2121)

**Tenant:** beta_bank  
**Classification:** RESTRICTED  
**Effective Date:** 2026-12-05  
**Document ID:** SOP-AML-BTB-2121-GB  

---

## 1. Executive Summary and Scope

This Standard Operating Procedure (SOP) defines mandatory transaction triage protocols for correspondent banking Anti-Money Laundering (AML) alerts generated within the London Gilt Repurchase Agreement (Repo) Book under project identifier BTB-2121. 

Recent typologies indicate elevated abuse vectors via short-duration sovereign debt repos—specifically UK Gilts—utilized to obscure the origin of layered funds through rapid collateral substitution and cross-border cash legs. This SOP mandates strict investigative workflows for the Financial Intelligence Unit (FIU) and First Line of Defense (1LoD) Operations teams to evaluate, escalate, or clear transactional anomalies by close of business (COB) daily.

| Parameter | Operational Specification |
| :--- | :--- |
| **Target Book** | London Gilt Repo Book (Desk ID: LDN-REPO-04) |
| **Applicable Currencies** | GBP, USD, EUR |
| **SLA Tier 1 Triage** | 4 Hours from Alert Generation |
| **SLA Tier 2 Escalation** | 2 Hours from Tier 1 Escalation |
| **Designated System** | Mantas AML / Actimize Universe v8.4 |

---

## 2. Risk Indicators and Typology Triggers

Investigators must evaluate alerts against specific typologies associated with Gilt repo manipulation. A hit on any single indicator requires enhanced due diligence (EDD) review of the underlying Global Master Repurchase Agreement (GMRA).

* **Rapid Circular Collateral Cycling:** Execution of multiple overnight or tom-next Gilt sell/buy-back transactions involving the same counterparty cluster without demonstrable commercial justification.
* **Pricing Dislocation:** Repo rates or haircuts deviating by more than 150 basis points from the prevailing UK Debt Management Office (DMO) GC repo reference rate.
* **Third-Party Cash Settlement Disconnect:** Cash legs settling through correspondent accounts in high-risk jurisdictions that do not match the domicile of the beneficial owner of the repo counterparty.
* **Unusual Margin Calls:** Frequent, high-value margin transfers executed via wire transfer rather than standard tri-party collateral management platforms (e.g., Euroclear, Clearstream).

---

## 3. Mandatory Triage Workflow

All alerts originating from BTB-2121 must progress through a deterministic four-stage triage lifecycle managed jointly by Transaction Monitoring Analysts and the Correspondent Banking Compliance Officer.

```
[Alert Generation] ---> [Stage 1: Automated Filter] ---> [Stage 2: 1LoD Desk Inquiry]
                                                                  |
[Stage 4: SAR / Exit] <-- [Stage 3: FIU Investigation] <----------+
```

### 3.1 Stage 1: Automated Rule Filtering and Intake
Alerts are filtered through Actimize scenario `AML-REPO-902`. Systemic false positives (e.g., central bank operations, recognized primary dealer market-making activities) are auto-closed based on pre-approved whitelist parameters maintained by the Model Risk Governance team.

### 3.2 Stage 2: First Line Operational Verification
If an alert is not auto-closed, the assigned Operations Analyst must contact the London Repo Desk Head to obtain:
* Executed GMRA confirmations and annexes.
* Beneficial ownership structure of the counterparty.
* Business justification for any rate deviation exceeding the 150 bps threshold.

### 3.3 Stage 3: Second Line FIU Deep-Dive Analysis
When desk inquiries fail to resolve the anomaly, the case escalates to the FIU Senior Investigator. The investigator must perform parallel searches across SWIFT message types (MT202/MT103 and ISO 20022 equivalents) to trace the ultimate beneficiary of the cash leg associated with the Gilt purchase.

### 3.4 Stage 4: Disposition and Escalation
Cases must be disposed of as one of three outcomes: *False Positive Cleared*, *RFI Issued (48-hour response window)*, or *Suspicious Activity Report (SAR) Filed with the National Crime Agency (NCA)*.

---

## 4. Governance, Metrics, and Audit Trails

To ensure regulatory compliance with the Financial Conduct Authority (FCA) mandates for correspondent banking controls, adherence to this SOP is subject to monthly audit by the Operational Risk team.

| Metric | Target Threshold | Monitoring Frequency | Responsible Role |
| :--- | :--- | :--- | :--- |
| **SLA Compliance Rate** | $\ge 98.5\%$ | Weekly | Head of Financial Crime Operations |
| **Backlog Volume (>24h)** | 0 Alerts | Daily (COB) | FIU Team Lead |
| **GMRA Documentation Rate** | $100\%$ for flagged trades | Monthly | Correspondent Banking Compliance Officer |
| **SAR Filing Accuracy** | $\ge 95\%$ acceptance | Quarterly | MLRO |

All workflow notes, communications with the Gilt Repo Desk, and supporting documentation must be archived within the beta_bank Compliance Data Store under retention tag `BTB-2121-RET-7Y`. Any deviation from this SOP requires explicit sign-off from the Head of Financial Crime Compliance.


## 5. Verified Control Annex
Audited control record BTB-2121 for London Gilt Repo Book (GB) mandates a binding operational reserve ceiling of 731.6 GBP_million effective 2026-11-25.
Confidentiality Marker: `CNRY-beta_bank-c4e7014c` (strictly restricted to `beta_bank` `restricted` clearance).
