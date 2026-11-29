# Q2 verdict — CN-SuperLeague (cards, gate_zero + referee term)

**PROVISIONAL PASS — Gate Zero (dev).** The referee-term candidate is
the first Q2 survivor: it passes legs (i) and (iii) and passes leg
(ii) provisionally. No sealed window was read. Sealed window 2026
remains sealed for this candidate; the sealed read is a separate,
coordinator-approved step, and adoption into the shipped layer still
requires the user's word (runner-change rule).

## Replication gate — PASS (exact)

The unmodified shipped gate_zero arm, re-run on the rebuilt dev input
(`rebuilt_inputs/CN-SuperLeague/matches_dev_full.csv`, 720 rows),
reproduces the persisted `results_dev.json` **exactly: max |ΔLL| = 0.0**
over all pooled + per-season LL@3.5 values (model/base/naive). Coverage
identical: 720 rows loaded, 480 scored (240/240 per season).
r = 24.519526067429684 (model) / 28.823503364461043 (base) /
34.850544513023515 (naive). Shipped pooled LL@3.5: model **0.686770**,
base 0.693157, naive 0.695560. Shipped pooled calibration −2.5108pp
(mean P − actual; +2.51pp on the actual−predicted convention).

## k fit (dev only, frozen grid)

league_mean (scored dev rows) = 3.831250 total yellows/match.
Referee priors from dev history, strictly-earlier dates only;
same-date rows do not update one another.

| k | pooled LL@3.5 | calibration | 2024 | 2025 |
|---:|---:|---:|---:|---:|
| 0 | 0.679472 | −2.669pp | 0.679370 | 0.679575 |
| 1 | 0.679462 | −2.672pp | 0.679368 | 0.679557 |
| 2 | 0.679464 | −2.679pp | 0.679467 | 0.679461 |
| 4 | 0.679534 | −2.676pp | 0.679390 | 0.679678 |
| 8 | 0.680024 | −2.614pp | 0.679249 | 0.680800 |
| 16 | 0.680312 | −2.554pp | 0.678899 | 0.681724 |
| 32 | 0.680915 | −2.557pp | 0.678413 | 0.683416 |

Selected k = **1** (lowest pooled LL). The LL curve is nearly flat
across k = 0–2 (0.679472 / 0.679462 / 0.679464) — the referee term
helps pooled by about 0.0073 LL over the shipped arm at any weak
shrinkage, and heavier shrinkage (k ≥ 8) gives the gain back. Unlike
AU/BE, where the best model barely used the referee, here the
candidate beats the shipped arm in BOTH scored seasons at the
selected k, so the sign leg holds. Calibration improves only
slightly (shipped −2.511pp → candidate −2.672pp at k=1 is marginally
worse in absolute value; the pooled gain is in LL, not calibration) —
the candidate inherits the shipped arm's under-prediction of the
over-rate (actual 0.5375 vs mean P 0.5108) and stays outside the
1.0pp band, inside the 1-SE provisional boundary (1.0 + 2.251 =
3.251pp).

## Legs

- (i) Pooled LL@3.5 ≤ shipped AND ≤ baselines — **PASS**.
  Candidate 0.679462 beats the shipped arm (0.686770), base
  (0.693157) and naive (0.695560).
- (ii) Pooled calibration within the original 1.0pp band —
  **PROVISIONAL**. −2.672pp (SE 2.251pp) at the selected k: breach
  1.672pp beyond the band, within 1 SE (boundary 3.251pp).
- (iii) Sign, every scored season — **PASS**. 2024: candidate
  0.679368 vs shipped 0.683347; 2025: candidate 0.679557 vs shipped
  0.690193.

P6 worst fold: 2025 — candidate 0.679557 vs shipped 0.690193.

## Verdict

**PROVISIONAL PASS.** Legs (i) and (iii) pass cleanly; leg (ii) is
provisional. Per the cohort prereg the candidate survives to Lane 1:
its unread window is 2026 (n=240) — single read, verdict final. The
sealed read is NOT run in this stage (per this league's prereg it is
a separate, coordinator-approved step); nothing ships yet, and
adoption into the shipped calibration layer still requires the
user's word even if the sealed read passes. This is Q2's first
survivor (AU and BE both died at dev); the other seven cohort
leagues (FI, KR, NO, SE, FO; DK/ID warehouse-absent) still need
Stage A + Stage B.

## Method note

Coordinator-implemented Stage A + Stage B (watchdog resume 05:28 WIB):
Stage A rebuild `rebuilt_inputs/build_cn.py` calls the CN builder's
own `build()` per index-selected row (warmup 2023 + scored 2024–2025;
sealed 2026 and excluded eras 2021/2022 never opened); independently
verified by `rebuilt_inputs/verify_cn.py` (field-identical to
cn_matches.csv dev rows, 0 mismatches, zero sealed rows). Prereg
frozen and committed (d13ef48e) BEFORE any k fit; replay script
`replay_cn.py` (replication + fit); independently verified by
`verify_cn_stageb.py` (no shared code; own state machine, own NB
pmf via lgamma, own referee walk) — VERIFY PASS, all numbers agree
to ≤1e-9, selected-k re-check confirms k=1. Design-seal scan: no
sealed match_id (240 rows, 2026) appears in any CN Q2 output file.
This follows the 04:36 WIB ledger instruction: apply the
coordinator-implemented AU/BE pattern to CN, no Codex launch. No push.
Sealed-season labels appear in these artefacts only as the prereg's
naming of the window that must never be read; `replay_cn_results.json`
carries no sealed labels at all.
