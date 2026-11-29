# Q2 verdict — FI-Veikkausliiga (cards, gate_zero + referee term)

**PROVISIONAL PASS — Gate Zero (dev).** The referee-term candidate
is Q2's second survivor: it passes legs (i) and (iii) and passes leg
(ii) provisionally. No sealed window was read. Sealed window 2026
remains sealed for this candidate; the sealed read is a separate,
coordinator-approved step, and adoption into the shipped layer still
requires the user's word (runner-change rule).

## Replication gate — PASS (exact)

The unmodified shipped gate_zero arm, re-run on the rebuilt dev input
(`rebuilt_inputs/FI-Veikkausliiga/matches_dev_full.csv`, 840 rows),
reproduces the persisted `results_dev.json` **exactly: max |ΔLL| = 0.0**
over all pooled + per-season LL@3.5 values (model/base/naive). Coverage
identical: 840 rows loaded, 678 scored (167/167/167/177 per season).
r = 500.0 (model) / 500.0 (base) / 500.0 (naive, all capped).
Shipped pooled LL@3.5: model **0.673991**, base 0.674319, naive
0.677092. Shipped pooled calibration +1.934pp (mean P 0.6064 vs
actual 0.5870).

## k fit (dev only, frozen grid)

league_mean (scored dev rows) = 4.135693 total yellows/match.
Referee priors from dev history, strictly-earlier dates only;
same-date rows do not update one another.

| k | pooled LL@3.5 | calibration | 2022 | 2023 | 2024 | 2025 |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0.673260 | +1.881pp | 0.677940 | 0.682330 | 0.621593 | 0.709035 |
| 1 | 0.673266 | +1.876pp | 0.677940 | 0.682330 | 0.621593 | 0.709056 |
| 2 | 0.673204 | +1.877pp | 0.677940 | 0.682330 | 0.621593 | 0.708818 |
| 4 | 0.672948 | +1.884pp | 0.677940 | 0.682330 | 0.621593 | 0.707839 |
| 8 | 0.673282 | +1.896pp | 0.677940 | 0.682330 | 0.621593 | 0.709118 |
| 16 | 0.673581 | +1.906pp | 0.677940 | 0.682330 | 0.621593 | 0.710265 |
| 32 | 0.673748 | +1.920pp | 0.677940 | 0.682330 | 0.621593 | 0.710905 |

Selected k = **4** (lowest pooled LL). The referee term can only
move 2025: named referees exist only in 2025 (36/177 rows);
2021–2024 carry none, so the 2022–2024 season LLs are identical
at every k and the pooled gain comes entirely from 2025 (shipped
0.711835 → candidate 0.707839 at k=4). The LL curve is nearly flat
across k = 0–8 (0.673260 / 0.673266 / 0.673204 / 0.672948 /
0.673282) — the pooled gain over the shipped arm is small
(0.0010 LL) and concentrated in one season. Calibration barely
moves (shipped +1.934pp → candidate +1.884pp at k=4) and stays
outside the 1.0pp band, inside the 1-SE provisional boundary
(1.0 + 1.882 = 2.882pp).

## Legs

- (i) Pooled LL@3.5 ≤ shipped AND ≤ baselines — **PASS**.
  Candidate 0.672948 beats the shipped arm (0.673991), base
  (0.674319) and naive (0.677092).
- (ii) Pooled calibration within the original 1.0pp band —
  **PROVISIONAL**. +1.884pp (SE 1.882pp) at the selected k: breach
  0.884pp beyond the band, within 1 SE (boundary 2.882pp).
- (iii) Sign, every scored season — **PASS**. 2022–2024 tie the
  shipped arm exactly (no referee data); 2025: candidate 0.707839
  vs shipped 0.711835.

P6 worst fold: 2025 — candidate 0.707839 vs shipped 0.711835.

## Verdict

**PROVISIONAL PASS.** Legs (i) and (iii) pass; leg (ii) is
provisional. Per the cohort prereg the candidate survives to Lane 1:
its unread window is 2026 (n=177) — single read, verdict final. The
sealed read is NOT run in this stage (per this league's prereg it is
a separate, coordinator-approved step); nothing ships yet, and
adoption into the shipped calibration layer still requires the
user's word even if the sealed read passes. This is Q2's second
survivor (CN the first; AU and BE both died at dev); the remaining
cohort leagues (KR, NO, SE, FO next; DK/ID warehouse-absent) still
need Stage A + Stage B — KR's Stage A is now ported into this tree
(verified), so KR Stage B is next.

## Method note

Coordinator-implemented Stage A + Stage B (watchdog resume 06:28 WIB):
Stage A rebuild `rebuilt_inputs/build_fi.py` replicates the FI
builder's own per-row extraction (warmup 2021 + scored 2022–2025;
sealed 2026 never opened); independently verified by
`rebuilt_inputs/verify_fi.py` (field-identical to fi_matches.csv dev
rows, 0 mismatches, zero sealed rows). Prereg frozen and committed
(fd3a6485) BEFORE any k fit; replay script `replay_fi.py`
(replication + fit); independently verified by
`verify_fi_stageb.py` (no shared code; own state machine, own NB
pmf via lgamma, own referee walk) — VERIFY PASS, all numbers agree
to ≤1e-9, selected-k re-check confirms k=4. Design-seal scan: no
sealed match_id (177 rows, 2026) appears in any FI Q2 output file.
This follows the 05:36 WIB ledger instruction: apply the
coordinator-implemented AU/BE/CN pattern to FI, no Codex launch. No push.
Sealed-season labels appear in these artefacts only as the prereg's
naming of the window that must never be read; `replay_fi_results.json`
carries no sealed labels at all.
