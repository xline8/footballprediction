# Q2 referee-term preregistration — CN-SuperLeague (cards, gate_zero)

Frozen: 2026-11-30 05:33 WIB, by the improvement-program coordinator
(watchdog resume; Codex runs 1–5 failed, Stage A + Stage B
coordinator-implemented with independent verification — the escalation
the 02:37 WIB ledger entry ordered instead of a sixth Codex launch,
applied to CN per the 04:36 WIB ledger instruction). Committed on branch
`build/q2-referee` BEFORE any k fitting or Q2 replay computation for CN.
Cohort authority: `league/improvement_scratch/Q2/PREREG_COHORT.md`
(frozen 2026-11-30 01:04 WIB). League authority:
`league/CN-SuperLeague/prereg/PREREG_K_CN.md` (frozen 2026-11-10).

## League facts (frozen)

- League: CN-SuperLeague. Shipped cards arm: **gate_zero**, primary line **3.5**
  (ladder 3.5/4.5/5.5 reported). No referee term in the shipped arm
  (the X8 referee arm exists in the engine but is NOT built: the
  original prereg records referee strictness reliability ≈ 0 and
  virgin referee coverage 117/240 = 48.75%).
- Dev: warmup 2023 (n=240 loaded), scored 2024 (n=240),
  2025 (n=240); scored total 480. Era restriction (frozen in the
  original prereg): fits use 2023+ only — 2021/2022 are excluded eras
  and are never opened in this stage.
- Sealed window: 2026 (virgin, n=240) — NEVER read in this stage.
- Rebuilt dev input (Stage A, coordinator-built, verified):
  `league/improvement_scratch/Q2/rebuilt_inputs/CN-SuperLeague/matches_dev_full.csv`,
  720 rows, SHA-256
  `bac3072af103c4db089f2a72ab6b5ba6364c5778f3377e63d23ceca9551da4bf`,
  zero sealed rows asserted. Named referee on 609/720 dev rows.
  Zero score-only rows dropped (the stats-feed yellow target is
  present on every dev row).
- Persisted dev result to reproduce (replication gate):
  `league/CN-SuperLeague/engine/cards/results_dev.json` — pooled LL@3.5
  model 0.686770 / base 0.693157 / naive 0.695560; per-season model
  LL@3.5 0.683347 / 0.690193; r = 24.519526067429684 (model) /
  28.823503364461043 (base) / 34.850544513023515 (naive);
  dev_gate_pass True.

## Candidate construction (frozen, per cohort prereg)

- The shipped gate_zero arm runs UNMODIFIED (code imported from
  `league/CN-SuperLeague/engine/cards/model.py`; state evolves on actual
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
- `league_mean` = mean total yellows over the 480 SCORED dev rows.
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
row coverage identical (720 rows loaded, 480 scored, per-season
n = 240/240) and every persisted LL@3.5 value (pooled + per
season, model/base/naive) reproduced within |ΔLL| ≤ 1e-6. Any
coverage mismatch or larger deviation = FAIL-blocked at the
replication gate (Q3 precedent) — no verdict is claimed from
mismatched coverage.

## Gate Zero legs (dev replay; mirror PREREG_K_CN.md)

- (i) Pooled candidate LL@3.5 ≤ shipped arm AND ≤ base rate AND
  ≤ naive trailing-10.
- (ii) Pooled candidate calibration at 3.5 within the original band:
  |mean P(over 3.5) − actual over-rate| ≤ 1.0pp = CLEAN (the band
  frozen in PREREG_K_CN.md); a breach within 1 SE = PROVISIONAL
  (the original prereg's own provisional rule, applied here to the
  pooled dev calibration; SE = sd(p_i − y_i)/√n over the 480 scored
  rows); beyond 1.0pp + 1 SE = FAIL. The shipped arm's own pooled
  dev calibration is +2.51pp on the actual−predicted convention
  (actual over-rate 0.5375 vs mean P 0.5124) — outside the band —
  so leg (ii) is a real hurdle: the candidate must IMPROVE
  calibration, not merely match the shipped arm.
- (iii) Sign: candidate LL@3.5 ≤ shipped arm LL@3.5 in EVERY scored
  dev season (2024, 2025).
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
