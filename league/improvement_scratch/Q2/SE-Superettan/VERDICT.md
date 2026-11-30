# Q2 verdict — SE-Superettan (cards, gate_zero + referee term)

**FAIL — Gate Zero (dev).** The referee-term candidate dies at dev on
one leg: leg (ii) calibration. No sealed window was read. Sealed
window 2026 virgin (n=240) remains sealed for this candidate — and
doubly closed: the identical shipped arm already read it once (see
below). This is Q2's fourth dev death (AU, BE and NO before it); the
survivors stay at three (CN and FI provisional, KR clean).

## The vacuity fact

SE-Superettan carries **no referee data at all**: named referee on
0/1200 dev rows, 0/1440 rows in the whole league. Four sources agree
(builder docstring, original prereg, results_dev.json
referee_coverage 0.0 in every season, verify_se.py). The referee
factor is therefore 1.0 on every dev row at every k — the candidate
IS the shipped arm, and Stage B measured exactly that: the k table
is perfectly flat (all seven k values give pooled LL 0.672526,
calibration +2.616pp, identical per-season LLs), 0 rows with a factor
different from 1.0, selected k = 0 by the tie rule. The verdict below
is decided entirely by the shipped arm's own dev numbers.

## Replication gate — PASS (exact)

The unmodified shipped gate_zero arm, re-run on the rebuilt dev input
(`rebuilt_inputs/SE-Superettan/matches_dev_full.csv`, 1200 rows),
reproduces the persisted `results_dev.json` **exactly: max |ΔLL| = 0.0**
over all pooled + per-season LL@3.5 values (model/base/naive).
Coverage identical: 1200 rows loaded, 960 scored (240/240/240/240
per season). r = 500.0 (model) / 500.0 (base) / 500.0 (naive, all
capped). Shipped pooled LL@3.5: model **0.672526**, base 0.690891,
naive 0.682459.

## k fit (dev only, frozen grid)

league_mean (scored dev rows) = 3.933333 total yellows/match.
Referee priors from dev history, strictly-earlier dates only;
same-date rows do not update one another — but no referee is ever
named, so no prior is ever built.

| k | pooled LL@3.5 | calibration | 2022 | 2023 | 2024 | 2025 |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0.672526 | +2.616pp | 0.670829 | 0.662576 | 0.693347 | 0.663355 |
| 1 | 0.672526 | +2.616pp | 0.670829 | 0.662576 | 0.693347 | 0.663355 |
| 2 | 0.672526 | +2.616pp | 0.670829 | 0.662576 | 0.693347 | 0.663355 |
| 4 | 0.672526 | +2.616pp | 0.670829 | 0.662576 | 0.693347 | 0.663355 |
| 8 | 0.672526 | +2.616pp | 0.670829 | 0.662576 | 0.693347 | 0.663355 |
| 16 | 0.672526 | +2.616pp | 0.670829 | 0.662576 | 0.693347 | 0.663355 |
| 32 | 0.672526 | +2.616pp | 0.670829 | 0.662576 | 0.693347 | 0.663355 |

Selected k = **0** (tie — all k identical; smallest k wins). The
flat table is the measurement, not a bug: with no referee names the
factor cannot move anything.

## Legs

- (i) Pooled LL@3.5 ≤ shipped AND ≤ baselines — **PASS**.
  Candidate 0.672526 equals the shipped arm (0.672526) and beats
  base (0.690891) and naive (0.682459).
- (ii) Pooled calibration within the original 1.0pp band —
  **FAIL**. +2.616pp (SE 1.578pp) at the selected k; the provisional
  boundary is 2.578pp — the candidate misses it by **0.038pp**, the
  narrowest possible margin. The shipped arm over-predicts the
  over-3.5 rate in three of four scored seasons (+1.62pp in 2022 is
  the only near miss; 2024 is +5.52pp, 2025 +4.25pp), and with no
  referee data there is no adjustment that could correct it.
- (iii) Sign, every scored season — **PASS** (ties). Candidate
  equals the shipped arm in 2022, 2023, 2024 and 2025.

P6 worst fold: 2024 — candidate 0.693347 vs shipped 0.693347
(identical, as everywhere).

## Verdict

**FAIL.** One leg fails, so the candidate dies at dev; its sealed
window is NEVER read. Per the cohort prereg, SE-Superettan's Q2
candidate is closed with no survivor. The remaining cohort league is
FO (DK/ID warehouse-absent) — FO is next.

The sealed-window closure is double for SE: besides the dev fail,
the 2026 window was already read once by the identical shipped arm
(`results_virgin.json`: 240 rows, LL@3.5 0.667511, calibration
+3.768pp), so a Q2 sealed read would have been a re-read of an
already-burned window even had the dev legs passed. Nothing is
lost by the fail that a pass could have won: there was no referee
term to adopt — adoption would have been a no-op.

## Method note

Coordinator-implemented Stage A + Stage B (watchdog resume 07:58
WIB): Stage A was coordinator-built by replicating the SE builder's
own main() row block (the builder has no parse_match function;
1200 rows, 0 mismatches vs se2_matches.csv, zero sealed rows,
verify_se.py PASS, named referee 0/1200). Prereg frozen and
committed (46dc16b3) BEFORE any k fit; replay script `replay_se.py`
(replication + fit); independently verified by
`verify_se_stageb.py` (no shared code; own state machine, own NB
pmf via lgamma, own referee walk) — VERIFY PASS, all numbers agree
to ≤1e-9, k-table flatness re-checked, selected-k tie rule
re-checked (k=0), leg (ii) boundary re-checked independently
(+2.616pp vs 2.578pp). Design-seal scan: no sealed match_id (240
index rows, 2026) appears in any SE Q2 output file; the rebuilt
input carries zero sealed rows. One replay difference vs NO/KR/FI,
forced by the shipped harness: SE sorts by (date + "T00:00:00Z",
match_id) — the CSV carries no kickoff_utc column; reproduced
exactly, with the strict-chronological assertion. This follows the
07:37 WIB ledger instruction: apply the coordinator-implemented
AU/BE/CN/FI/KR/NO pattern to SE, no Codex launch. No push.
Sealed-season labels appear in these artefacts only as the prereg's
naming of the window that must never be read;
`replay_se_results.json` carries no sealed labels at all.
