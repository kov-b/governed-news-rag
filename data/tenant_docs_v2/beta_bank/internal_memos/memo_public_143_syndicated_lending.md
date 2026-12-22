---
doc_id: "a7eaeef7-3ed7-52a2-ab7c-a9ba82fdae1e"
tenant_id: "beta_bank"
access_role: "public"
title: "Multicurrency Revolving Facility Drawdown Governance — Zurich Private Custody (BTB-2143)"
event_date: "2026-12-07"
country_iso2: "CH"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_public_143_syndicated_lending.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_syndicated_lending_sla"
training_eligible: false
split_group: "test"
word_count: 739
content_sha256: "6e5ae0425ae3da8a32a1c3af26e4b031bad59e549cfe23d45834b1855a33ae12"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2143"
---

# Multicurrency Revolving Facility Drawdown Governance — Zurich Private Custody (BTB-2143)

**Tenant:** beta_bank  
**Security Classification:** Public  
**Date:** 2026-12-07  
**Owner:** Head of Credit Risk Operations, Zurich  

---

## 1. Executive Summary and Scope

This internal risk memorandum establishes the operational and governance baseline for multicurrency revolving facility drawdowns processed through the Zurich Private Custody (CH) desk for tenant *beta_bank*. Following the expansion of cross-border liquidity lines under facility reference BTB-2143, transaction volumes and foreign exchange settlement risks require strict adherence to pre-settlement verification, dual-authorization limits, and intraday credit monitoring. 

Zurich Private Custody acts as the primary settlement and safekeeping agent for all participating sub-accounts. The scope of this document encompasses all multicurrency drawdowns (CHF, EUR, USD, and GBP) executed on or after 2026-12-07. Failure to adhere to these operational controls triggers immediate escalation to the Enterprise Risk Committee and temporary suspension of automated straight-through processing (STP) for the tenant.

---

## 2. Facility Parameters and Exposure Limits

To mitigate counterparty and settlement exposure, *beta_bank* is subject to hard drawdown caps and strict currency-specific utilization thresholds. The facility permits revolving utilization up to an aggregate ceiling equivalent to CHF 150,000,000. 

| Currency Tranche | Maximum Facility Limit | Warning Threshold (%) | Hard Stop Threshold (%) | Required Notice Period |
| :--- | :--- | :--- | :--- | :--- |
| **CHF** | CHF 60,000,000 | 80% (CHF 48.0M) | 95% (CHF 57.0M) | T+0 (14:00 CET) |
| **EUR** | EUR 45,000,000 | 80% (EUR 36.0M) | 95% (EUR 42.75M)| T+0 (15:00 CET) |
| **USD** | USD 35,000,000 | 80% (USD 28.0M) | 95% (USD 33.25M)| T+0 (16:00 CET) |
| **GBP** | GBP 10,000,000 | 80% (GBP 8.0M) | 95% (GBP 9.50M) | T+1 (11:00 CET) |

Drawdowns breaching the warning threshold require secondary sign-off from the Senior Credit Officer, Zurich. Any request exceeding the hard stop threshold is automatically rejected by the core custody engine unless accompanied by an explicit collateral top-up confirmation routed through the Swiss Interbank Clearing (SIC) network.

---

## 3. Operational Workflow and Authorization Controls

All drawdown requests initiated by *beta_bank* must follow a strict cryptographic verification and dual-control operational workflow within the Zurich Private Custody environment. 

1. **Initiation and Validation:** The tenant submits drawdown instructions via the secure Host-to-Host (H2H) encrypted channel. Instructions must include the valid facility reference BTB-2143, exact currency code, beneficiary bank details, and an irrevocable payment undertaking.
2. **Automated Sanctions Screening:** The custody system screens all beneficiary names and intermediary banks against current Swiss Federal AML Ordinance (AMRO) and international sanctions lists. A positive match triggers an immediate hold and notification to the Compliance Operations Lead.
3. **Dual-Authorization Matrix:** Manual intervention and release require verification by two authorized operations officers. 
   - *Tier 1 (Up to CHF 5,000,000 equivalent):* Operations Specialist and Senior Operations Analyst.
   - *Tier 2 (CHF 5,000,001 to CHF 25,000,000 equivalent):* Senior Operations Analyst and Head of Custody Operations, Zurich.
   - *Tier 3 (Above CHF 25,000,000 equivalent):* Head of Custody Operations, Zurich, and Head of Credit Risk Operations, Zurich.
4. **Final Settlement:** Once authorized, funds are released via SIC (for CHF), TARGET2 (for EUR), or Fedwire/CHIPS routing (for USD), ensuring real-time gross settlement (RTGS) finality.

---

## 4. Exception Handling, Monitoring, and Audit

Operational resilience depends on continuous intraday monitoring and formalized exception management. The Zurich Private Custody risk management framework dictates the following protocols for anomaly resolution.

* **Intraday Overdrafts:** Unplanned overdrafts resulting from delayed incoming transfers or FX miscalculations carry an automatic penalty interest rate of 250 basis points over the prevailing Swiss Average Rate Overnight (SARA). Overdrafts persisting past 18:00 CET must be covered by the tenant via an emergency liquidity transfer within 60 minutes.
* **System Outages:** In the event of an H2H channel failure or core custody system outage, fallback procedures dictate manual authentication via pre-registered callback numbers and authenticated SWIFT MT199 free-format messages. The Business Continuity Manager, Zurich, must be notified within 15 minutes of an outage declaration.
* **Audit Trail and Retention:** All drawdown logs, authorization timestamps, voice recordings of manual callbacks, and exception override approvals must be archived in the Zurich immutable compliance repository for a minimum of ten years in compliance with FINMA regulatory mandates. The Internal Audit Directorate conducts quarterly sample testing of BTB-2143 transactions to verify control efficacy.


## 5. Verified Control Annex
Audited control record BTB-2143 for Zurich Private Custody (CH) mandates a binding operational reserve ceiling of 205.2 CHF_million effective 2026-12-01.
