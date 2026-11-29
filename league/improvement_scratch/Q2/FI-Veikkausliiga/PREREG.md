# Q2 referee-term preregistration — FI-Veikkausliiga (cards, gate_zero)

Frozen: 2026-11-30 06:40 WIB, by the improvement-program coordinator
(watchdog resume; Codex runs 1–5 failed, Stage A + Stage B
coordinator-implemented with independent verification — the escalation
the 02:37 WIB ledger entry ordered instead of a sixth Codex launch,
applied to FI per the 05:36 WIB ledger instruction). Committed on branch
`build/q2-referee` BEFORE any k fitting or Q2 replay computation for FI.
Cohort authority: `league/improvement_scratch/Q2/PREREG_COHORT.md`
(frozen 2026-11-30 01:04 WIB). League authority:
`league/FI-Veikkausliiga/prereg/PREREG_K_FI.md` (frozen 2026-11-10).

## League facts (frozen)

- League: FI-Veikkausliiga. Shipped cards arm: **gate_zero**, primary line **3.5**
  (ladder 2.5/3.5/4.5 reported). No referee term in the shipped arm
  (the X8 referee arm exists in the engine's model.py but is NOT the
  shipped arm: the shipped harness runs gate_zero only, and the
  original prereg records referee coverage 0% in 2021–2024).
- Dev: warmup 2021 (n=162 loaded), scored 2022 (n=167),
  2023 (n=167), 2024 (n=167), 2025 (n=177); scored total 678.
- Sealed window: 2026 (virgin, n=177) — NEVER read in this stage.
- Rebuilt dev input (Stage A, coordinator-built, verified):
  `league/improvement_scratch/Q2/rebuilt_inputs/FI-Veikkausliiga/matches_dev_full.csv`,
  840 rows, SHA-256
  `4c2bd5ae57db3e6267c713dba8a3d433b7e5e6363fa5189356d67d41a0e940a1`,
  zero sealed rows asserted. Named referee on 36/840 dev rows — all
  in 2025 (36/177); 2021–2024 carry NO named referee, so the referee
  factor can only affect 2025 scored rows (priors built within 2025).
  Zero score-only rows dropped (the yellow target is event-derived
  and never absent).
- Persisted dev result to reproduce (replication gate):
  `league/FI-Veikkausliiga/engine/cards/results_dev.json` — pooled LL@3.5
  model 0.6739911944028834 / base 0.6743192598805133 /
  naive 0.6770921476221382; per-season model LL@3.5 0.6779401364654682 /
  0.6823299660937887 / 0.6215932161169717 / 0.7118353422950549;
  r = 500.0 (model) / 500.0 (base) / 500.0 (naive, all capped);
  dev_gate_pass True.

## Candidate construction (frozen, per cohort prereg)

- The shipped gate_zero arm runs UNMODIFIED (code imported from
  `league/FI-Veikkausliiga/engine/cards/model.py`; state evolves on actual
  yellows exactly as in the shipped run). For each scored dev match,
  its two expected-yellow lambdas (eh, ea) are multiplied EXTERNALLY
  by one referee factor for that match. Warmup rows are predicted
  (to evolve state) but never scored and never factor-adjusted for
  scoring; the factor is computed for scored rows only.
- Referee prior: the named referee's mean TOTAL yellows (home + away)
  per match over that referee's prior matches in the league's dev
  history (warmup + scored rows, the rebuilt input), with match date
  STRICTLY earlier than the current match's date. Same-date rows do
  not update one another (history is updated once per date, after all
  of that date's rows are scored). A referee with no prior matches, or
  a match with no named referee, gets factor 1.0.
- `league_mean` = mean total yellows over the 678 SCORED dev rows.
- Shrinkage: rate_shrunk = (n_ref * rate_ref + k * league_mean) /
  (n_ref + k); factor = rate_shrunk / league_mean, clipped to
  [0.90, 1.10]. k grid frozen: {0, 1, 2, 4, 8, 16, 32}. k is selected
  by lowest pooled primary-line (3.5) dev log-loss; ties resolve to
  the smaller k. No post-verdict retuning; a different k is a NEW
  candidate with a new preregistration.
- Count distribution: NB with the persisted r for model/base/naive
  (the shipped harness's `estimate_r` on warmup records), identical
  for the shipped arm and the candidate. LL is Bernoulli log-loss on
  P(over 3.5) vs the actual over indicator.

## Replication gate (before the candidate is judged)

Re-run the UNMODIFIED shipped arm on the rebuilt dev input (same row
order as the shipped harness: sort by (date, match_id); prediction
before update, warmup first) and reproduce the persisted dev result:
row coverage identical (840 rows loaded, 678 scored, per-season
n = 167/167/167/177) and every persisted LL@3.5 value (pooled + per
season, model/base/naive) reproduced within |ΔLL| ≤ 1e-6. Any
coverage mismatch or larger deviation = FAIL-blocked at the
replication gate (Q3 precedent) — no verdict is claimed from
mismatched coverage.

## Gate Zero legs (dev replay; mirror PREREG_K_FI.md)

- (i) Pooled candidate LL@3.5 ≤ shipped arm AND ≤ base rate AND
  ≤ naive trailing-10.
- (ii) Pooled candidate calibration at 3.5 within the original band:
  |mean P(over 3.5) − actual over-rate| ≤ 1.0pp = CLEAN (the band
  frozen in PREREG_K_FI.md); a breach within 1 SE = PROVISIONAL
  (the original prereg's own provisional rule, applied here to the
  pooled dev calibration; SE = sd(p_i − y_i)/√n over the 678 scored
  rows); beyond 1.0pp + 1 SE = FAIL. The shipped arm's own pooled
  dev calibration is +1.93pp (mean P 0.6064 vs actual 0.5870) —
  outside the band — so leg (ii) is a real hurdle: the candidate must
  IMPROVE calibration, not merely match the shipped arm.
- (iii) Sign: candidate LL@3.5 ≤ shipped arm LL@3.5 in EVERY scored
  dev season (2022, 2023, 2024, 2025).
- KILL RULE: any leg FAIL → the candidate dies at dev; its sealed
  window is NEVER read. (i)+(iii) PASS with (ii) PROVISIONAL →
  PROVISIONAL PASS. All three CLEAN → CLEAN PASS.
- P6 worst-fold (descriptive): the scored dev season with the
  largest candidate LL@3.5, reported beside the shipped arm's LL
  for that season.

## Hard rules for this stage

- DEV ONLY. No sealed window is read — not 2026, not any later
  season. A survivor is LISTED for the coordinator; its sealed read
  is a separate, coordinator-approved step.
- Local commits only, explicit paths, NEVER push.
- Independent verification: a second script with no shared code
  re-derives the verdict numbers from the replay output before the
  verdict is recorded.
- Design seal: no sealed-season row appears in any artefact written
  in this stage (inputs are the zero-sealed rebuilt CSV; outputs are
  dev-only numbers). The contamination scan is run over the Q2
  output dirs before the verdict is recorded.
