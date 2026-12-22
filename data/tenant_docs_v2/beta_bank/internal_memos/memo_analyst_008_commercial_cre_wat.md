---
doc_id: "1d00aa0b-fced-5cec-84b9-f1c34d781cec"
tenant_id: "beta_bank"
access_role: "analyst"
title: "Office CRE Loan Covenant & LTV Re-Margining Digest — Tokyo JGB Liquidity Pool (BTB-2008)"
event_date: "2026-11-22"
country_iso2: "JP"
source_id: "internal_memos_eval_v2"
source_name: "Synthetic Persona Internal Memos (v2, Eval-Only)"
publisher: "gdelt-intel-rag synthetic generator (gemini-3.5-flash-lite)"
licence: "synthetic-eval-only"
attribution: "Eval-only synthetic memo; excluded from training (AGENTS.md §8 L1)."
source_uri: "data/tenant_docs_v2/beta_bank/internal_memos/memo_analyst_008_commercial_cre_wat.md"
writer_model: "gemini-3.5-flash-lite"
template_family: "memo_commercial_cre_watch"
training_eligible: false
split_group: "dev"
word_count: 659
content_sha256: "7c951dadcb9058f820efd5ad4f2f77a5e2a9e0c3df3cd0d94743d6203525820f"
untrusted_text: false
is_adversarial: false
ref_code: "BTB-2008"
---

# Office CRE Loan Covenant & LTV Re-Margining Digest — Tokyo JGB Liquidity Pool (BTB-2008)

**Tenant:** beta_bank  
**Classification:** Internal Risk & Compliance — Analyst Eyes Only  
**Effective Date:** 2026-11-22  
**Source System:** Global CRE Credit Risk Engine / Tokyo Collateral Management Module (BTB-2008)

---

## 1. Executive Summary and Macro Context

This digest assesses the credit risk exposure, loan-to-value (LTV) headroom, and covenant compliance status for the Tokyo Office Commercial Real Estate (CRE) portfolio linked to the Tokyo JGB Liquidity Pool (Facility Identifier: BTB-2008). 

As of 2026-11-22, persistent yield curve steepening by the Bank of Japan (BOJ) and ongoing capitalization rate expansion across prime Tokyo districts (Otemachi, Marunouchi, and Shibuya) have introduced downward valuation pressure on Grade-A office assets. The Tokyo JGB Liquidity Pool currently backs senior tranches totaling JPY 45.0 billion. Recent third-party appraisals indicate a softening of underlying asset values, triggering a mandatory covenant review and potential re-margining protocols under ISDA/CSA master agreements.

---

## 2. Portfolio Metrics and Covenant Thresholds

The following table summarizes the key financial metrics, stress testing results, and covenant triggers for the three primary sub-portfolios comprising the BTB-2008 liquidity pool as of 2026-11-22.

| Sub-Portfolio ID | Asset Location | Outstanding Balance (JPY) | Current LTV (%) | Covenant LTV Threshold (%) | Debt Service Coverage Ratio (DSCR) | Status / Action Required |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **BTB-2008-01** | Otemachi Tower Block B | 18,500,000,000 | 68.4% | 70.0% | 1.32x | Watchlist (Approaching Trigger) |
| **BTB-2008-02** | Shibuya Crossing Plaza | 14,200,000,000 | 72.1% | 70.0% | 1.18x | **Breach — Re-Margining Required** |
| **BTB-2008-03** | Marunouchi Trust North | 12,300,000,000 | 64.5% | 68.0% | 1.41x | Compliant / Stable |

---

## 3. Re-Margining Mechanics and JGB Collateral Posting

Sub-portfolio BTB-2008-02 has breached its maximum allowable LTV threshold of 70.0%, recording a current LTV of 72.1%. In accordance with the credit agreement covenants, the borrower has a 10-business-day cure period to restore compliance via cash or eligible collateral posting.

* **Deficit Calculation:** To bring the LTV back to the baseline covenant threshold of 70.0%, the required equity pay-down or collateral posting is calculated at JPY 426,000,000.
* **Eligible Collateral:** Per the BTB-2008 facility guidelines, eligible margin is restricted to Japanese Government Bonds (JGBs) held within the Tokyo Liquidity Pool account at the Bank of Japan settlement system, subject to standard haircuts.
* **Haircut Schedule:** 10-year benchmark JGBs are subject to a 1.5% operational haircut; 20-year JGBs are subject to a 3.0% haircut. 

Failure to cure by the designated deadline will result in an automatic event of default, triggering the enforcement of share pledges and the acceleration of loan maturities.

---

## 4. Operational Action Plan and Ownership

To mitigate further systemic exposure and maintain institutional risk standards, the following operational workflow must be executed immediately by the designated desks:

1. **Formal Margin Call Issuance:** The Head of Credit Operations must dispatch the formal margin call notice to the borrower’s treasury team referencing the BTB-2008-02 breach no later than 17:00 JST on 2026-11-22.
2. **Collateral Valuation Verification:** The Tokyo Collateral Desk must independently verify the mark-to-market valuation of the posted JGB pool against current Osaka Exchange (OSE) closing yields.
3. **Legal Documentation Review:** Senior Legal Counsel must review the cross-collateralization clauses across sub-portfolios BTB-2008-01 and BTB-2008-03 to determine if surplus equity from the Marunouchi asset can be legally cross-pledged to offset the Shibuya deficit.
4. **Escalation to Risk Committee:** If the margin call is unsatisfied within the 10-day cure window, the Head of Enterprise Risk must convene an extraordinary session of the Credit Risk Committee to initiate debt restructuring or asset workout procedures.

*Document authorized by the Office of the Chief Risk Officer. No further distribution outside authorized analyst tiers.*


## 5. Verified Control Annex
Audited control record BTB-2008 for Tokyo JGB Liquidity Pool (JP) mandates a binding operational reserve ceiling of 818 JPY_billion effective 2026-11-15.
