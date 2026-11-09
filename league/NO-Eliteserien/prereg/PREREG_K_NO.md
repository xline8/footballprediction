# Pre-registration — K-NO (NO-Eliteserien cards model, yellows)

Frozen: 2026-11-09, before any fitting. Branch `build/no-eliteserien`.
Design authority: `MODEL_DESIGN.md` §4; features per `FEATURES.md`
(X5 base; X8 DROPPED — F8); evidence per `EDA.md` (F2/F8). Reference:
production `model_cards.py` via the J1 engine
`league/J1/engine/cards/` (model.py copied; pattern unchanged), with
ONE documented data difference carried from AT: the NO CSV carries
the referee name directly (`referee` column from Phase 2), so no
separate warehouse referee table is built.

## Target and lines
- Target: total yellows = `yellow_home + yellow_away` (stats feed,
  100% coverage; unified target per Phase 2 rule 7). **Primary line
  2.5** (dev over-rate 60.3% — the ladder line closest to 50%; the
  next line, 3.5, sits at 33.9%. J1's primary was also 2.5, at a 2.34
  mean; NO's dev mean is 3.01). Ladder 1.5 / 2.5 / 3.5. All gate legs
  use binary LL at 2.5.

## Reference architecture (all arms share)
Exactly as PREREG_K_J1's harness: per-match online walk-forward
(predict-then-update), team card ratings with the production decay/
shrinkage pattern, NB count distribution with the engine's fitted r,
ensemble with the naive trailing-10 as in the J1 cards engine.

## Arms
1. **Gate Zero (GZ)** — the reference pattern, no referee. **This is
   the only arm.** No X8 referee arm exists for this league: the
   referee strictness trait failed its reliability check on this
   corpus (F8, split-half r = 0.291, below the 0.3 noise-zone line;
   J1 0.646 / AT 0.547), so X8 was dropped at the feature step — the
   AU-ALeague single-arm precedent. Referee coverage is reported per
   season in the results for the record (virgin: 100%).

With a single arm, the gate reading is mechanical: Gate Zero must
pass its dev gate (else the candidate is FAIL and the virgin is not
read), then pass virgin legs (i) LL ≤ best baseline's and (ii)
calibration as below; leg (iii) has no variant to bind.

## Baselines
League base rate (prior-seasons over-2.5 rate) and naive trailing-10
through the same NB — as the J1 cards harness computes them, at the
2.5 line.

## Dev protocol
Warm-up 2021 (updates state, never scored); scored dev 2022–2024
(n=720). Dev harness must not read 2025 or 2026 rows.

## Virgin protocol
Season 2025 (complete, n=240), read ONCE, only if Gate Zero passes
the dev gate, online walk-forward continuing from the dev end state.
Calibration = mean P(over 2.5) − actual over-rate, SE reported.

## GATE LEGS (verbatim, frozen — identical across the program)

Dev gate — pooled dev LL at the primary line beats BOTH baselines (league base rate; naive trailing-10 / climatology), else arm dead, no virgin read. Virgin legs — (i) LL ≤ Gate Zero's and ≤ best baseline's; (ii) calibration |mean P(over) − actual| ≤ 1.0pp, SE reported, breach within 1 SE = PROVISIONAL PASS; (iii) dev per-season sign check for both-pass (variant dev LL ≤ Gate Zero's in at least half the dev seasons; Gate Zero exempt). Both-pass: both → lower pooled virgin LL ships; one → ships; none → FAIL. Ties → simpler arm (Gate Zero first). If Gate Zero fails its own dev gate, the variants are moot — verdict FAIL regardless of variant dev numbers, and the virgin window is not read.

## Operational condition (as K-J1, recorded for completeness)
Referee assignment must be known at prediction time in the live
pipeline; warehouse records are post-match snapshots and cannot prove
pre-match publication. No arm in this build uses the referee, so the
condition is dormant here.

## Forbidden
Red-card target modelling (R12); halves modelling (presentation via
frozen constant 0.317 only); absence features; snapshot features;
any referee covariate (X8 dropped — re-adding it would need a new
prereg and new reliability evidence).

## Outputs
- Engine: `league/NO-Eliteserien/engine/cards/`; `results_dev.json`
  (+ CSV), `results_virgin.json`, `fitted_params_virgin.json`.
- Virgin predictions: `league/NO-Eliteserien/predictions/k_no_virgin_predictions.csv`
  (Gate Zero — the only arm; labelled as such whether it ships or
  not): match_id, date, teams, actual total yellows, exp_yellows_total,
  referee, FT ladder P(over 1.5/2.5/3.5), 1H/2H ladders
  presentation-only via frozen constant 0.317 with the arm's NB r
  (1H lines 0.5/1.5/2.5; 2H lines 1.5/2.5/3.5).
- Verdict: `league/NO-Eliteserien/reports/K_NO_VERDICT.md`.
