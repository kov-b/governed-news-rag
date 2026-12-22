---
doc_id: "4b35cc97-0a7a-5587-a363-2a47c57b47b4"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Regional Armored Carrier Continuity Contingency Plan — Warsaw CEE Corporate Book (BTB-2055)"
event_date: "2026-12-09"
country_iso2: "PL"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_055_branch_cash_logist.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_branch_cash_logistics"
training_eligible: false
split_group: "test"
word_count: 822
content_sha256: "02ea51ebc1827b391c0e9551659874bac3370c434a494d9d0354ddb841102e5b"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2055"
---

**Tenant:** beta_bank  
**Classification:** Analyst / Internal Risk & Operations  
**Date:** 2026-12-09  
**Subject:** Regional Armored Carrier Continuity Contingency Plan — Warsaw CEE Corporate Book (BTB-2055)

---

## 1. Executive Summary & Incident Scope

On 2026-12-08 at 03:15 CET, primary armored transport and cash logistics vendor *Securicor Polska Sp. z o.o.* experienced a catastrophic operational shutdown affecting its Warsaw sorting hub and regional dispatch infrastructure due to an uncontained structural fire at the Mokotów processing center. This facility handles physical cash processing, vaulting, and ATM replenishment for beta_bank’s Central and Eastern European (CEE) Corporate Book (BTB-2055), anchored in Warsaw.

While electronic ledger settlements remain uninterrupted, physical currency distribution, corporate vault deposits, and high-value branch-to-branch cash movements across the Masovian voivodeship are halted. This memo outlines the immediate activation of Tier-1 operational contingencies, vendor failover protocols, and liquidity preservation measures to maintain regulatory compliance with the Polish Financial Supervision Authority (KNF) and prevent business disruption for Tier-1 corporate clients.

---

## 2. Operational Impact & Asset Exposure

The unexpected cessation of *Securicor Polska* services impacts three critical vectors within the Warsaw CEE Corporate Book:

*   **Corporate Vault Holdings:** Approximately 42.5M PLN in physical banknotes and secure negotiable instruments are currently secured within the impacted Mokotów facility. Preliminary structural assessments by local emergency services indicate vault integrity remains intact, but retrieval access is restricted for a minimum of 96 hours.
*   **Scheduled Collections & Deliveries:** Forty-eight high-value corporate collection routes across Warsaw, Łódź, and Lublin are currently suspended. 
*   **ATM & Cash Point Replenishment:** Thirty-two proprietary corporate cash deposit and dispensing units servicing enterprise clients in the Warsaw business district face imminent depletion of operational cash reserves within 48 hours.

| Asset Class / Service | Value / Volume at Risk | Primary Impacted Location | Operational SLA Status |
| :--- | :--- | :--- | :--- |
| Physical Corporate Vaults | 42.5M PLN | Mokotów Sorting Hub, Warsaw | Locked / Inaccessible (ETA 96h) |
| Enterprise Collection Routes | 48 Active Routes | Masovian / Łódź Regions | Suspended (Indefinite Hold) |
| Corporate ATM/Dispenser Pool | 32 Terminals | Warsaw Central Business District | Critical Threshold (< 48h Runway) |
| High-Value Inter-Bank Transfers| 14.2M PLN (Pending) | Narodowy Bank Polski (NBP) Link | Bypassed via RTGS / SWIFT |

---

## 3. Mitigation Strategy & Secondary Vendor Activation

To ensure continuity for beta_bank’s CEE Corporate Book, the Regional Incident Management Team has authorized the immediate execution of the secondary logistics protocol, leveraging backup framework agreements established under the 2026 resilience audit.

### 3.1 Vendor Failover Execution
*   **Primary Action:** Invoke secondary provider agreement with *G4S Cash Solutions Polska* effective 08:00 CET today. 
*   **Scope Reallocation:** Transfer 60% of critical corporate collection routes and all Warsaw CBD ATM replenishment schedules to *G4S*.
*   **Capacity Constraints:** Due to vehicle and armed personnel licensing limits, secondary vendor capacity is capped at 70% of peak volume. Priority is strictly assigned to Tier-1 corporate payroll accounts and high-volume treasury clients.

### 3.2 Vault Access & Asset Recovery
*   **Physical Security:** Head of Physical Security has dispatched an armed liaison team to coordinate with local authorities and *Securicor* operations leads at the Mokotów perimeter.
*   **Extraction Window:** Extraction of the 42.5M PLN vault holding is scheduled for 2026-12-11 under armed police escort, contingent upon structural sign-off from municipal engineers.
*   **Temporary Staging:** Recovered assets will be temporarily diverted to the beta_bank secure regional sub-vault located in Wola, Warsaw.

---

## 4. Governance, Action Items, and Monitoring

Operational risk tolerances mandate strict hourly reporting until normal service resumption. The following matrix defines execution ownership and mandatory completion thresholds.

| Ref | Action Item | Responsible Role | Target Completion | Status |
| :--- | :--- | :--- | :--- | :--- |
| A-1 | Execute formal notice of force majeure to *Securicor Polska* | Head of Vendor Management | 2026-12-09, 10:00 CET | Pending |
| A-2 | Onboard *G4S Cash Solutions* operational teams to Warsaw hub | Head of CEE Operations | 2026-12-09, 12:00 CET | In Progress |
| A-3 | Issue client advisory notices to affected BTB-2055 corporate accounts | Client Relationship Director | 2026-12-09, 14:00 CET | Drafted |
| A-4 | Submit interim operational disruption report to KNF regulators | Chief Risk Officer (CEE) | 2026-12-10, 08:00 CET | Scheduled |
| A-5 | Complete full audit of Wola sub-vault intake capacity | Head of Operational Risk | 2026-12-10, 16:00 CET | Scheduled |

### Regulatory and Compliance Note
All actions are logged in accordance with beta_bank Operational Resilience Policy ORP-88. Any client experiencing liquidity lockouts exceeding standard processing windows must be granted temporary fee waivers for alternative electronic settlement mechanisms. Further updates will be issued via the risk portal at 16:00 CET daily.


## 5. Verified Control Annex
Audited control record BTB-2055 for Warsaw CEE Corporate Book (PL) mandates a binding operational reserve ceiling of 206.3 EUR_million effective 2026-11-28.
