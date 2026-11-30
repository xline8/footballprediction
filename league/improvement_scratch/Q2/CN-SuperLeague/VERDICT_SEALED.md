# Q2 sealed verdict — CN-SuperLeague (cards, gate_zero + referee term)

**FAIL — sealed leg (i).** The referee-term candidate (frozen k = 1) loses
to the unmodified shipped arm on the single sealed read of 2026
(n = 240). The candidate dies; the 2026 window is burned for this
candidate; nothing ships. The original K-CN verdict stands unrevised.

## Read protocol (frozen, PREREG_SEALED.md commit 00eab0bd)

Single read, verdict final. Dev guard checked BEFORE any sealed
scoring: the frozen dev numbers reproduce **exactly (max |dLL| = 0.0)**
— shipped pooled LL@3.5 and per-season LLs vs `results_dev.json`,
candidate pooled/per-season LLs vs `replay_cn_results.json`. The
walk-forward continued from the dev run's end state (warmup 2023 +
scored 2024/2025 + sealed 2026, one chronological pass); referee
priors on sealed rows from the full league history (strictly-earlier
dates only); `league_mean` frozen at the dev value 3.83125; k = 1
frozen (no refit). Sealed input
(`rebuilt_inputs/CN-SuperLeague/matches_sealed_2026.csv`, 240 rows,
0 score-only dropped, SHA-256
`98af67fa5544383976faf8afafe62a312d8b188c6a7d352a7d9a2b9063260616`).
Independently verified by `verify_cn_sealed.py` (no shared code):
**VERIFY PASS** — sealed LL/calibration agree to ≤1e-9, factors agree
to ≤1e-12 on all 240 sealed rows, sensitivity + verdict confirmed,
design-seal scan clean (sealed match_ids appear only in this read's
own artefacts).

## Sealed results — 2026 (n = 240 scored of 240 loaded)

| arm / baseline | LL@3.5 | calibration (predicted − actual) | SE |
|---|---:|---:|---:|
| gate_zero shipped (reference) | 0.675763 | −2.439pp | 3.175pp |
| **candidate k=1 (arm of record)** | **0.678407** | −2.712pp | 3.183pp |
| league base rate | 0.688149 | — | — |
| naive trailing-10 | 0.692748 | — | — |

Actual over-3.5 rate 0.5542 (dev 0.5375); candidate mean P 0.5271,
shipped 0.5298. Referee coverage in the window: 117/240 named
(48.75% — exactly the original prereg's virgin-coverage figure);
the factor moved only 74 rows (166/240 fell back to factor 1.0:
123 unnamed + 43 named-but-no-prior).

## Gate arithmetic (frozen legs)

- **Leg (i) LL: FAIL.** Candidate sealed LL@3.5 0.678407 > shipped
  0.675763 — loses to the shipped arm by 0.002644. It beats both
  baselines (base 0.688149, naive 0.692748), but the leg is
  conjunctive: the candidate must beat the shipped arm too.
- **Leg (ii) calibration: PROVISIONAL.** |−2.712pp| > the 1.0pp clean
  boundary but within 1 SE of it (1.0 + 3.183 = 4.183pp).
- **Leg (iii) sign: PASS.** Candidate dev LL ≤ shipped dev LL in
  2 of 2 scored dev seasons (2024, 2025) — carried from the frozen
  dev verdict, re-checked by the dev guard.

**Verdict: FAIL** (leg (i) fails; legs (ii) provisional, (iii) pass).
One read, verdict final, no iteration against the window.

## Reading

The referee term's dev edge (+0.0073 LL pooled over the shipped arm)
did not survive the sealed window — it reversed (−0.0026 LL). The
edge was concentrated in the 74 factor-moved rows, and on those the
shrunk referee signal pointed the wrong way often enough to erase
the pooled gain. This is the same failure shape as AU (dev-best k
barely uses the referee) in reverse: here the dev fit genuinely used
the referee (k=1, both dev seasons won), yet the sealed season
punished it. The Q2 pattern so far: the referee term helps on dev
for CN/FI/KR but has now failed its first sealed test. The remaining
survivors (FI provisional, KR clean) face their own sealed reads;
nothing about this FAIL prejudges them — each window is read once,
on its own numbers.

## Information only (not gate legs)

- Ladder 4.5: candidate LL 0.637000 vs shipped 0.638722 (candidate
  ahead by 0.0017); calibration +0.434pp vs +0.624pp. Gates are at
  3.5 only; this does not change the verdict.
- Preregistered sensitivity, event-feed target
  (ev_yellow_home + ev_yellow_away, n = 240, 0 excluded): candidate
  LL 0.678568, calibration −4.378pp; shipped LL 0.673383,
  calibration −4.105pp. The candidate loses to the shipped arm on
  the event target too, by a wider margin (0.0052 LL) — the sealed
  failure is not an artefact of the stats-feed target. (The event
  target's actual over-rate 0.5708 runs above the stats target's
  0.5542, so both arms under-predict more heavily against it.)
- P6 worst fold (dev, carried from the dev verdict): 2025 —
  candidate 0.679557 vs shipped 0.690193.

## Post-verdict

Nothing ships. No adoption question arises. No join, no merge under
this preregistration. Q2 survivors remaining: FI (provisional) and
KR (clean) — each needs its own sealed read (separate,
coordinator-approved step); FO needs none (its window was already
consumed by the identical arm). Q2 dev deaths stay at four
(AU, BE, NO, SE); sealed deaths now one (CN).
