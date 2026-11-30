# Q2 sealed verdict — KR-KLeague1 (cards, gate_zero + referee term)

**FAIL — sealed leg (i).** The referee-term candidate (frozen k = 1) loses
to the unmodified shipped arm on the single sealed read of 2025
(n = 228). The candidate dies; the 2025 window is burned for this
candidate; nothing ships. The original K-KR verdict stands unrevised.

## Read protocol (frozen, PREREG_SEALED.md commit b11e624a)

Single read, verdict final. Dev guard checked BEFORE any sealed
scoring: the frozen dev numbers reproduce **exactly (max |dLL| = 0.0)**
— shipped pooled LL@3.5 and per-season LLs vs `results_dev.json`,
candidate pooled/per-season LLs vs `replay_kr_results.json`. The
walk-forward continued from the dev run's end state (warmup 2021 +
scored 2022/2023/2024 + sealed 2025, one chronological pass);
referee priors on sealed rows from the full league history
(strictly-earlier dates only); `league_mean` frozen at the dev value
3.3991228070175437; k = 1 frozen (no refit). Sealed input
(`rebuilt_inputs/KR-KLeague1/matches_sealed_2025.csv`, 228 rows,
0 score-only dropped, SHA-256
`4e80d186e0c34d013188dd40aabe801219cb99ee1ef7b85d0a65d0416bf96b28`).
Independently verified by `verify_kr_sealed.py` (no shared code):
**VERIFY PASS** — sealed LL/calibration agree to ≤1e-9, factors agree
to ≤1e-12 on all 228 sealed rows, sealed CSV field-identical to the
frozen kr_matches.csv 2025 rows, sensitivity + verdict confirmed,
design-seal scan clean (sealed match_ids appear only in this read's
own artefacts).

**Disclosure recorded in the prereg, confirmed by the read:** the
shipped arm had already read this window once as its virgin window
(`results_virgin.json`). The recomputed shipped sealed numbers
reproduce the virgin file **exactly (delta 0.0 on model/base/naive
LL@3.5)** — virgin-consistency guard PASS, which also confirms the
sealed input lineage. The candidate itself had never been scored on
2025 before this read.

**Verifier note:** the design-seal scan's first run false-positived on
float digits — "4708364" inside CN's `ea` value 2.375143470836444 and
"4708333" inside SE's `actual_rate` 0.4708333333333333; neither file
holds a KR match_id (both ids absent from cn_matches.csv /
se2_matches.csv). The scan predicate was fixed to require a non-digit
boundary on both sides (a genuine match_id occurrence — quoted JSON
string, CSV field — always has one; a float-embedded digit run never
does), and the full verifier was re-run from scratch: VERIFY PASS.
No numbers were touched; only the scan predicate changed. Future
sealed reads should use the digit-boundary form from the start.

## Sealed results — 2025 (n = 228 scored of 228 loaded)

| arm / baseline | LL@3.5 | calibration (predicted − actual) | SE |
|---|---:|---:|---:|
| gate_zero shipped (reference) | 0.676491 | −1.740pp | 3.262pp |
| **candidate k=1 (arm of record)** | **0.676906** | −1.975pp | 3.263pp |
| league base rate | 0.689239 | — | — |
| naive trailing-10 | 0.697877 | — | — |

Actual over-3.5 rate 0.4474 (dev 0.4547); candidate mean P 0.4276,
shipped 0.4300. Mean total yellows on the sealed window 3.5132 vs
dev league_mean 3.3991 — the sealed season ran slightly hotter, and
both arms under-predicted it a little. Referee coverage in the
window: 64/228 named (28.1%); the factor moved all 64 named rows
(164/228 fell back to factor 1.0, all of them unnamed — every named
referee carried prior history).

## Gate arithmetic (frozen legs)

- **Leg (i) LL: FAIL.** Candidate sealed LL@3.5 0.676906 > shipped
  0.676491 — loses to the shipped arm by 0.000415. It beats both
  baselines (base 0.689239, naive 0.697877), but the leg is
  conjunctive: the candidate must beat the shipped arm too.
- **Leg (ii) calibration: PROVISIONAL.** |−1.975pp| > the 1.0pp clean
  boundary but within 1 SE of it (1.0 + 3.263 = 4.263pp).
- **Leg (iii) sign: PASS.** Candidate dev LL ≤ shipped dev LL in
  3 of 3 scored dev seasons (2022, 2023, 2024) — carried from the
  frozen dev verdict, re-checked by the dev guard.

**Verdict: FAIL** (leg (i) fails; legs (ii) provisional, (iii) pass).
One read, verdict final, no iteration against the window.

## Reading

The referee term's dev edge (+0.0059 LL pooled over the shipped arm,
the largest of any Q2 survivor — KR was the only CLEAN pass at dev)
did not survive the sealed window — it reversed to −0.0004 LL, the
narrowest sealed defeat in Q2 (CN −0.0026, FI −0.0070). The reversal
is small in absolute terms, but the leg is binary and the candidate
loses to the shipped arm on the window that decides it. Unlike CN/FI,
the failure is NOT a calibration blowout or a level-drift story: the
sealed season's card level (3.51 vs dev 3.40) sits close to dev, both
arms calibrate within ~2pp, and the factor moved only 64 of 228 rows.
The dev edge was real but small and does not generalise to the next
season — the same lesson as CN/FI, at a finer margin. This is Q2's
third sealed death (CN, FI, KR); no Q2 survivor now faces a sealed
read — FO needs none (its window was already consumed by the
identical arm).

## Information only (not gate legs)

- Ladder 2.5: candidate LL 0.612037 vs shipped 0.621047 (candidate
  ahead by 0.0090). Ladder 4.5: candidate LL 0.575502 vs shipped
  0.572358 (candidate behind by 0.0031). Gates are at 3.5 only; this
  does not change the verdict.
- Preregistered sensitivity, pure stats-feed target
  (yellow_cards_home + yellow_cards_away, n = 228, 0 excluded):
  candidate LL 0.676049, calibration −1.537pp; shipped LL 0.677248,
  calibration −1.301pp. The candidate WINS on the stats target by
  0.0012 LL — the opposite direction from the primary target, and
  the only Q2 sealed read where the sensitivity disagrees with the
  primary verdict. It does not change the verdict (the sensitivity
  is preregistered as information only, and the primary target is
  the events-first target the league ships), but it is recorded
  honestly: on the stats feed the referee term would have passed
  leg (i). The two feeds agree closely on this window (stats mean
  total yellows 3.5088 vs events 3.5132, diff −0.0044; 36 rows
  differ) — the disagreement is a knife-edge artefact of a
  0.0004-LL primary defeat, not a feed dispute.
- P6 worst fold (dev, carried from the dev verdict): 2022 —
  candidate 0.695101 vs shipped 0.700369.

## Post-verdict

Nothing ships. No adoption question arises. No join, no merge under
this preregistration. Q2 is now fully decided: dev deaths four (AU,
BE, NO, SE); sealed deaths three (CN, FI, KR); FO provisional with
no sealed read needed (candidate identical to the shipped arm, window
already consumed). Q1 shadow tracker still pending (population opens
with the 2026-11-30 runner output); Q3 MA sealed PROVISIONAL PASS
recorded 23:57, adoption still needs the user's word.
