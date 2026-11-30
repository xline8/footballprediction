# Q2 sealed verdict — FI-Veikkausliiga (cards, gate_zero + referee term)

**FAIL — sealed leg (i).** The referee-term candidate (frozen k = 4) loses
to the unmodified shipped arm on the single sealed read of 2026
(n = 177). The candidate dies; the 2026 window is burned for this
candidate; nothing ships. The original K-FI verdict stands unrevised.

## Read protocol (frozen, PREREG_SEALED.md commit 11dcefc8)

Single read, verdict final. Dev guard checked BEFORE any sealed
scoring: the frozen dev numbers reproduce **exactly (max |dLL| = 0.0)**
— shipped pooled LL@3.5 and per-season LLs vs `results_dev.json`,
candidate pooled/per-season LLs vs `replay_fi_results.json`. The
walk-forward continued from the dev run's end state (warmup 2021 +
scored 2022/2023/2024/2025 + sealed 2026, one chronological pass);
referee priors on sealed rows from the full league history
(strictly-earlier dates only); `league_mean` frozen at the dev value
4.135693215339233; k = 4 frozen (no refit). Sealed input
(`rebuilt_inputs/FI-Veikkausliiga/matches_sealed_2026.csv`, 177 rows,
0 score-only dropped, SHA-256
`0529d0426d5b1b74773caec41a9c0d8483f2cc629860e5cba80afec7b7dbc205`).
Independently verified by `verify_fi_sealed.py` (no shared code):
**VERIFY PASS** — sealed LL/calibration agree to ≤1e-9, factors agree
to ≤1e-12 on all 177 sealed rows, sensitivity + verdict confirmed,
sealed CSV field-identical to the frozen fi_matches.csv 2026 rows,
design-seal scan clean (sealed match_ids appear only in this read's
own artefacts).

## Sealed results — 2026 (n = 177 scored of 177 loaded)

| arm / baseline | LL@3.5 | calibration (predicted − actual) | SE |
|---|---:|---:|---:|
| gate_zero shipped (reference) | 0.679517 | −2.157pp | 3.715pp |
| **candidate k=4 (arm of record)** | **0.686504** | −3.959pp | 3.732pp |
| league base rate | 0.694058 | — | — |
| naive trailing-10 | 0.692489 | — | — |

Actual over-3.5 rate 0.5254 (dev 0.5870); candidate mean P 0.4858,
shipped 0.5039. Mean total yellows on the sealed window 3.6497 —
exactly the prereg's frozen EDA note ("the virgin sits at 3.65").
Referee coverage in the window: 96/177 named (54.2% — up from 36/177
in 2025); the factor moved 91 rows (86/177 fell back to factor 1.0:
81 unnamed + 5 named-but-no-prior).

## Gate arithmetic (frozen legs)

- **Leg (i) LL: FAIL.** Candidate sealed LL@3.5 0.686504 > shipped
  0.679517 — loses to the shipped arm by 0.006987. It beats both
  baselines (base 0.694058, naive 0.692489), but the leg is
  conjunctive: the candidate must beat the shipped arm too.
- **Leg (ii) calibration: PROVISIONAL.** |−3.959pp| > the 1.0pp clean
  boundary but within 1 SE of it (1.0 + 3.732 = 4.732pp).
- **Leg (iii) sign: PASS.** Candidate dev LL ≤ shipped dev LL in
  4 of 4 scored dev seasons (2022, 2023, 2024, 2025) — carried from
  the frozen dev verdict, re-checked by the dev guard.

**Verdict: FAIL** (leg (i) fails; legs (ii) provisional, (iii) pass).
One read, verdict final, no iteration against the window.

## Reading

The referee term's dev edge (+0.0010 LL pooled over the shipped arm)
did not survive the sealed window — it reversed (−0.0070 LL). The
edge was thin to begin with and concentrated in a single season
(2025, the only dev season with named referees); on the sealed
window the factor moved 91 of 177 rows and pointed the wrong way
often enough to cost more than the dev gain. The sealed season's
card level also fell (mean total yellows 3.65 vs dev 4.14, over-3.5
rate 0.5254 vs 0.5870) and every arm under-predicted it — the same
level-drift failure shape as K-SE/K-US in Lane 1 and CN's sealed
read an hour earlier. This is Q2's second sealed death (CN, FI);
KR (clean at dev) is the last survivor facing a sealed read.

## Information only (not gate legs)

- Ladder 4.5: candidate LL 0.598473 vs shipped 0.590136 (candidate
  behind by 0.0083); calibration +1.928pp vs +3.442pp. Gates are at
  3.5 only; this does not change the verdict.
- Preregistered sensitivity, stats-feed target
  (stats_yellow_home + stats_yellow_away, n = 177, 0 excluded):
  candidate LL 0.688505, calibration −2.264pp; shipped LL 0.684495,
  calibration −0.462pp. The candidate loses to the shipped arm on
  the stats target too, by 0.0040 LL — the sealed failure is not an
  artefact of the event target. (The stats target's mean total
  yellows 3.5537 runs 0.096 below the event target's 3.6497,
  reproducing the prereg's frozen EDA F6 figure for 2026 exactly.)
- P6 worst fold (dev, carried from the dev verdict): 2025 —
  candidate 0.707839 vs shipped 0.711835.

## Post-verdict

Nothing ships. No adoption question arises. No join, no merge under
this preregistration. Q2 survivors remaining: KR (clean) — its sealed
read is the next coordinator-approved step; FO needs none (its window
was already consumed by the identical arm). Q2 dev deaths stay at
four (AU, BE, NO, SE); sealed deaths now two (CN, FI).
