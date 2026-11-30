# Q2 verdict — NO-Eliteserien (cards, gate_zero + referee term)

**FAIL — Gate Zero (dev).** The referee-term candidate dies at dev on
two legs: leg (ii) calibration and leg (iii) sign. No sealed window
was read. Sealed window 2025 virgin (n=240) remains sealed for this
candidate. This is Q2's third dev death (AU and BE before it); the
survivors stay at three (CN and FI provisional, KR clean).

## Replication gate — PASS (exact)

The unmodified shipped gate_zero arm, re-run on the rebuilt dev input
(`rebuilt_inputs/NO-Eliteserien/matches_dev_full.csv`, 960 rows),
reproduces the persisted `results_dev.json` **exactly: max |ΔLL| = 0.0**
over all pooled + per-season LL@2.5 values (model/base/naive). Coverage
identical: 960 rows loaded, 720 scored (240/240/240 per season).
r = 500.0 (model) / 500.0 (base) / 500.0 (naive, all capped).
Shipped pooled LL@2.5: model **0.651605**, base 0.658910, naive
0.656603. Shipped pooled calibration −4.044pp (mean P 0.5984 vs
actual 0.6389) — already outside the 1.0pp band, so leg (ii) was a
real hurdle from the start (FI precedent).

## k fit (dev only, frozen grid)

league_mean (scored dev rows) = 3.215278 total yellows/match.
Referee priors from dev history, strictly-earlier dates only;
same-date rows do not update one another.

| k | pooled LL@2.5 | calibration | 2022 | 2023 | 2024 |
|---:|---:|---:|---:|---:|---:|
| 0 | 0.652366 | −5.497pp | 0.674086 | 0.661723 | 0.621290 |
| 1 | 0.652092 | −5.477pp | 0.673812 | 0.661071 | 0.621392 |
| 2 | 0.651945 | −5.463pp | 0.673597 | 0.660740 | 0.621499 |
| 4 | 0.651840 | −5.410pp | 0.673260 | 0.660587 | 0.621674 |
| 8 | 0.651627 | −5.307pp | 0.672604 | 0.660482 | 0.621796 |
| 16 | 0.650486 | −5.130pp | 0.670439 | 0.659291 | 0.621729 |
| 32 | 0.649259 | −4.915pp | 0.668003 | 0.657992 | 0.621782 |

Selected k = **32** (lowest pooled LL). The LL curve falls
monotonically with k — the best referee model uses the referee
almost unshrunk, as in AU — but the gain over the shipped arm is
small (0.0023 LL) and the referee factor moves calibration the
WRONG way at every k: shipped −4.044pp → −5.497pp at k=0, improving
only to −4.915pp at k=32, still far outside the 1.0pp + 1-SE
provisional boundary (2.774pp). NO's referees do not explain the
level miss: the shipped arm under-predicts the over-2.5 rate in
every scored season (−5.30pp / −1.87pp / −4.96pp), and the referee
adjustment steepens the miss rather than correcting it.

## Legs

- (i) Pooled LL@2.5 ≤ shipped AND ≤ baselines — **PASS**.
  Candidate 0.649259 beats the shipped arm (0.651605), base
  (0.658910) and naive (0.656603).
- (ii) Pooled calibration within the original 1.0pp band —
  **FAIL**. −4.915pp (SE 1.774pp) at the selected k; the
  provisional boundary is 2.774pp.
- (iii) Sign, every scored season — **FAIL**. 2022: candidate
  0.668003 vs shipped 0.670339 (pass); 2023: 0.657992 vs
  0.662780 (pass); 2024: 0.621782 vs shipped 0.621696 — loses by
  0.000086, the narrowest possible margin. The referee term helps
  two seasons and hurts the third by a hair.

P6 worst fold: 2022 — candidate 0.668003 vs shipped 0.670339.

## Verdict

**FAIL.** Two legs fail, so the candidate dies at dev; its sealed
window is NEVER read. Per the cohort prereg, NO-Eliteserien's Q2
candidate is closed with no survivor. The remaining cohort leagues
(SE, FO next; DK/ID warehouse-absent) still need Stage A + Stage B
— SE is next.

## Method note

Coordinator-implemented Stage B (watchdog resume 07:28 WIB): Stage A
was coordinator-built with the NO builder's own parse_match (960
rows, 0 mismatches vs no_matches.csv, zero sealed rows,
verify_no.py PASS). Prereg frozen and committed (3c0710a6) BEFORE
any k fit; replay script `replay_no.py` (replication + fit);
independently verified by `verify_no_stageb.py` (no shared code;
own state machine, own NB pmf via lgamma, own referee walk) —
VERIFY PASS, all numbers agree to ≤1e-9, selected-k re-check
confirms k=32. Design-seal scan: no sealed match_id (457 index
rows, 2025: 240 + 2026: 217) appears in any NO Q2 output file; the
rebuilt input carries zero sealed rows. One replay difference vs
KR/FI, forced by the shipped harness: NO sorts by (kickoff_utc,
match_id), not (date, match_id) — reproduced exactly, with the
strict-chronological assertion. This follows the 07:06 WIB ledger
instruction: apply the coordinator-implemented AU/BE/CN/FI/KR
pattern to NO, no Codex launch. No push. Sealed-season labels
appear in these artefacts only as the prereg's naming of the window
that must never be read; `replay_no_results.json` carries no sealed
labels at all.
