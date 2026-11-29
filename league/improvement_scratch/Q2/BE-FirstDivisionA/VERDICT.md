# Q2 verdict — BE-FirstDivisionA (cards, gate_zero + referee term)

**FAIL — Gate Zero (dev).** The referee-term candidate dies at dev.
No sealed window was read. Sealed window 2025/2026 remains sealed for
this candidate.

## Replication gate — PASS (exact)

The unmodified shipped gate_zero arm, re-run on the rebuilt dev input
(`rebuilt_inputs/BE-FirstDivisionA/matches_dev_full.csv`, 1284 rows),
reproduces the persisted `results_dev.json` **exactly: max |ΔLL| = 0.0**
over all pooled + per-season LL@3.5 values (model/base/naive). Coverage
identical: 1284 rows loaded, 955 scored (330/312/313 per season).
r = 500.0 all methods. Shipped pooled LL@3.5: model **0.686060**, base
0.690591, naive 0.690451. Shipped pooled calibration −0.4053pp.

## k fit (dev only, frozen grid)

league_mean (scored dev rows) = 3.728796 total yellows/match.
Referee priors from dev history, strictly-earlier dates only;
same-date rows do not update one another.

| k | pooled LL@3.5 | calibration | 2022/2023 | 2023/2024 | 2024/2025 |
|---:|---:|---:|---:|---:|---:|
| 0 | 0.684289 | +0.204pp | 0.694562 | 0.671252 | 0.686453 |
| 1 | 0.684084 | +0.221pp | 0.694157 | 0.671321 | 0.686188 |
| 2 | 0.683838 | +0.244pp | 0.693849 | 0.671116 | 0.685964 |
| 4 | 0.683504 | +0.281pp | 0.693446 | 0.670908 | 0.685576 |
| 8 | 0.682922 | +0.348pp | 0.692371 | 0.670792 | 0.685052 |
| 16 | 0.682184 | +0.438pp | 0.691450 | 0.670130 | 0.684432 |
| 32 | 0.681473 | +0.510pp | 0.690878 | 0.669455 | 0.683536 |

Selected k = **32** (lowest pooled LL). The LL improves monotonically
with k — i.e. the best referee model is the one that shrinks the
referee factor hardest toward 1.0 — the same pattern as AU. The
candidate still beats the shipped arm pooled, but it loses the sign
leg in the first scored season at every k (2022/2023: 0.694562 at k=0
down to 0.690878 at k=32, always above the shipped 0.688364), so no
k on the frozen grid can pass. Calibration stays CLEAN at every k
(+0.20pp to +0.51pp, all within the 1.0pp band).

## Legs

- (i) Pooled LL@3.5 ≤ shipped AND ≤ baselines — **PASS**.
  Candidate 0.681473 beats the shipped arm (0.686060), base
  (0.690591) and naive (0.690451).
- (ii) Pooled calibration within the original 1.0pp band —
  **CLEAN**. +0.510pp (SE 1.599pp) at the selected k.
- (iii) Sign, every scored season — **FAIL**. 2022/2023: candidate
  0.690878 vs shipped 0.688364 (loses by 0.002514). 2023/2024 passes
  (0.669455 vs 0.678179); 2024/2025 passes (0.683536 vs 0.691488).

P6 worst fold: 2022/2023 — candidate 0.690878 vs shipped 0.688364.

## Verdict

**FAIL.** Leg (iii) fails while legs (i) and (ii) pass. Per the kill
rule the candidate dies at dev — no sealed read, no survivor
listing, no retune (a different k is a NEW candidate with a new
preregistration). The pooled gain (+0.0046 LL) is real but it is
bought entirely in 2023/2024–2024/2025 while the referee term
actively hurts 2022/2023 — the season where referee coverage was
thinnest in the warmup era and the trait (EDA F9, r = 0.378, the
weakest adopted in the program) does not carry. The gate worked as
designed.

## Method note

Coordinator-implemented Stage A + Stage B (watchdog resume 04:28 WIB):
Stage A rebuild `rebuilt_inputs/build_be.py` replicates the BE
builder exactly (playoff phase rule, ev_red_/ev_yellowred_ columns,
score-only nulling; the 2 dropped score-only rows are 3604331 and
4449361 — the exact two the BE builder's own comment names);
independently verified by `rebuilt_inputs/verify_be.py` (field-identical
to be_matches.csv, 0 mismatches, zero sealed rows). Prereg frozen
and committed (1b357f02) BEFORE any k fit; replay script
`replay_be.py` (replication + fit); independently verified by
`verify_be_stageb.py` (no shared code; own state machine, own NB
pmf via lgamma, own referee walk) — VERIFY PASS, all numbers agree
to ≤1e-9, selected-k re-check confirms k=32. Design-seal scan: no
sealed match_id (426 rows, 2025/2026 + 2026/2027) appears in any BE
Q2 output file. This follows the 03:40 WIB ledger instruction: apply
the coordinator-implemented AU pattern to BE, no sixth Codex launch
after five consecutive Codex failures (runs 1–5). No push.
Sealed-season labels appear in these artefacts only as the prereg's
naming of the window that must never be read; `replay_be_results.json`
carries no sealed labels at all.
