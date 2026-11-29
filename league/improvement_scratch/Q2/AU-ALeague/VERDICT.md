# Q2 verdict — AU-ALeague (cards, gate_zero + referee term)

**FAIL — Gate Zero (dev).** The referee-term candidate dies at dev.
No sealed window was read. Sealed window 2025/2026 remains sealed for
this candidate.

## Replication gate — PASS (exact)

The unmodified shipped gate_zero arm, re-run on the rebuilt dev input
(`rebuilt_inputs/AU-ALeague/matches_dev_full.csv`, 671 rows), reproduces
the persisted `results_dev.json` **exactly: max |ΔLL| = 0.0** over all
pooled + per-season LL@3.5 values (model/base/naive). Coverage identical:
671 rows loaded, 508 scored (163/169/176 per season). r = 500.0 all
methods. Shipped pooled LL@3.5: model **0.685736**, base 0.688650,
naive 0.695781. Shipped pooled calibration +1.2911pp.

## k fit (dev only, frozen grid)

league_mean (scored dev rows) = 3.722441 total yellows/match.
Referee priors from dev history, strictly-earlier dates only;
same-date rows do not update one another.

| k | pooled LL@3.5 | calibration | 2022/2023 | 2023/2024 | 2024/2025 |
|---:|---:|---:|---:|---:|---:|
| 0 | 0.690160 | +3.436pp | 0.686156 | 0.702534 | 0.681987 |
| 1 | 0.690006 | +3.419pp | 0.685605 | 0.702540 | 0.682047 |
| 2 | 0.690034 | +3.406pp | 0.685144 | 0.702972 | 0.682140 |
| 4 | 0.689866 | +3.354pp | 0.684509 | 0.703042 | 0.682177 |
| 8 | 0.689317 | +3.255pp | 0.683551 | 0.702228 | 0.682261 |
| 16 | 0.688023 | +3.019pp | 0.681297 | 0.700360 | 0.682406 |
| 32 | 0.686669 | +2.609pp | 0.678619 | 0.699101 | 0.682188 |

Selected k = **32** (lowest pooled LL). The LL improves monotonically
with k — i.e. the best referee model is the one that shrinks the
referee factor hardest toward 1.0 — and still never reaches the
shipped arm. Calibration worsens monotonically as k falls (more
referee weight → more over-prediction): the referee prior pushes
predicted over-probabilities UP in AU, the wrong direction given the
shipped arm already over-predicts (+1.29pp).

## Legs

- (i) Pooled LL@3.5 ≤ shipped AND ≤ baselines — **FAIL**.
  Candidate 0.686669 beats base (0.688650) and naive (0.695781) but
  loses to the shipped arm (0.685736) by 0.000933.
- (ii) Pooled calibration within the original 1.0pp band —
  **PROVISIONAL**. +2.609pp (SE 2.203pp) is beyond 1.0pp but within
  1.0pp + 1 SE (3.203pp).
- (iii) Sign, every scored season — **FAIL**. 2022/2023: candidate
  0.678619 vs shipped 0.674625 (loses by 0.003994). 2023/2024 passes
  (0.699101 vs 0.699655); 2024/2025 passes (0.682188 vs 0.682662).

P6 worst fold: 2023/2024 — candidate 0.699101 vs shipped 0.699655.

## Verdict

**FAIL.** Legs (i) and (iii) fail; leg (ii) is provisional only. Per
the kill rule the candidate dies at dev — no sealed read, no survivor
listing, no retune (a different k is a NEW candidate with a new
preregistration). Consistent with the original AU prereg's own
finding: referee strictness in AU is noise (split-half r = 0.06),
so a referee term adds nothing here; the gate worked as designed.

## Method note

Coordinator-implemented Stage B (watchdog resume 03:28 WIB): prereg
frozen and committed (34d2038b) BEFORE any k fit; replay script
`replay_au.py` (replication + fit); independently verified by
`verify_au_stageb.py` (no shared code; own state machine, own NB
pmf via lgamma, own referee walk) — VERIFY PASS, all numbers agree
to ≤1e-9, selected-k re-check confirms k=32. This follows the
02:37 WIB escalation order: no sixth Codex launch after five
consecutive Codex failures (runs 1–5). No push. Sealed-season labels
appear in these artefacts only as the prereg's naming of the window
that must never be read; `replay_au_results.json` carries no sealed
labels at all.
