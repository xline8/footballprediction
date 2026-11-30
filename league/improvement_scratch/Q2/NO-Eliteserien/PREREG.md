# Q2 referee-term preregistration — NO-Eliteserien (cards, gate_zero)

Frozen: 2026-11-30 07:35 WIB, by the improvement-program coordinator
(watchdog resume; Codex runs 1–5 failed, Stage A + Stage B
coordinator-implemented with independent verification — the escalation
the 02:37 WIB ledger entry ordered instead of a sixth Codex launch,
applied to NO per the 07:06 WIB ledger instruction). Committed on branch
`build/q2-referee` BEFORE any k fitting or Q2 replay computation for NO.
Cohort authority: `league/improvement_scratch/Q2/PREREG_COHORT.md`
(frozen 2026-11-30 01:04 WIB). League authority:
`league/NO-Eliteserien/prereg/PREREG_K_NO.md` (frozen 2026-11-09).

## League facts (frozen)

- League: NO-Eliteserien. Shipped cards arm: **gate_zero**, primary line **2.5**
  (ladder 1.5/2.5/3.5 reported). No referee term in the shipped arm
  (the X8 referee arm exists in the engine's model.py but is NOT the
  shipped arm: the shipped harness runs gate_zero only).
- Dev: warmup 2021 (n=240 loaded), scored 2022 (n=240),
  2023 (n=240), 2024 (n=240); scored total 720.
- Sealed window: 2025 virgin (n=240, complete) — NEVER read in this
  stage; confirmatory 2026 (217 partial, reserved) likewise never read.
- Rebuilt dev input (Stage A, coordinator-implemented 07:30 WIB):
  `league/improvement_scratch/Q2/rebuilt_inputs/NO-Eliteserien/matches_dev_full.csv`,
  960 rows, SHA-256
  `4dc45a3880658544a135ec00afbc04901dbcebe6a34de1d0e07b2d96174b9529`,
  zero sealed rows asserted, field-identical to no_matches.csv dev
  rows (0 mismatches, verify_no.py PASS). Named referee on 903/960
  dev rows — 2021: 183, 2022: 240, 2023: 240, 2024: 240 (29 distinct
  referees) — so the referee factor can move EVERY scored season
  (priors built within each season's own earlier dates plus warmup).
  Zero score-only rows dropped (the yellow target is event-derived
  and never absent).
- Persisted dev result to reproduce (replication gate):
  `league/NO-Eliteserien/engine/cards/results_dev.json` — pooled LL@2.5
  model 0.6516052532451971 / base 0.6589100328328799 /
  naive 0.6566032209666804; per-season model LL@2.5 0.6703393241617407 /
  0.6627804524097598 / 0.6216959831640908 (2022 / 2023 / 2024);
  r = 500.0 (model) / 500.0 (base) / 500.0 (naive, all capped).
- Processing order: the shipped harness sorts by (kickoff_utc,
  match_id) with a strict-chronological assertion; the replay
  reproduces that order exactly (not the (date, match_id) order used
  in the KR/FI replays, whose harnesses sort by date).

## Candidate construction (frozen, per cohort prereg)

- The shipped gate_zero arm runs UNMODIFIED (code imported from
  `league/NO-Eliteserien/engine/cards/model.py`; state evolves on actual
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
- `league_mean` = mean total yellows over the 720 SCORED dev rows.
- Shrinkage: rate_shrunk = (n_ref * rate_ref + k * league_mean) /
  (n_ref + k); factor = rate_shrunk / league_mean, clipped to
  [0.90, 1.10]. k grid frozen: {0, 1, 2, 4, 8, 16, 32}. k is selected
  by lowest pooled primary-line (2.5) dev log-loss; ties resolve to
  the smaller k. No post-verdict retuning; a different k is a NEW
  candidate with a new preregistration.
- Count distribution: NB with the persisted r for model/base/naive
  (the shipped harness's `estimate_r` on warmup records), identical
  for the shipped arm and the candidate. LL is Bernoulli log-loss on
  P(over 2.5) vs the actual over indicator.

## Replication gate (before the candidate is judged)

Re-run the UNMODIFIED shipped arm on the rebuilt dev input (same row
order as the shipped harness: sort by (kickoff_utc, match_id);
prediction before update, warmup first) and reproduce the persisted
dev result: row coverage identical (960 rows loaded, 720 scored,
per-season n = 240/240/240) and every persisted LL@2.5 value (pooled
+ per season, model/base/naive) reproduced within |ΔLL| ≤ 1e-6. Any
coverage mismatch or larger deviation = FAIL-blocked at the
replication gate (Q3 precedent) — no verdict is claimed from
mismatched coverage.

## Gate Zero legs (dev replay; mirror PREREG_K_NO.md + cohort prereg)

- (i) Pooled candidate LL@2.5 ≤ shipped arm AND ≤ base rate AND
  ≤ naive trailing-10.
- (ii) Pooled candidate calibration at 2.5 within the original band:
  |mean P(over 2.5) − actual over-rate| ≤ 1.0pp = CLEAN (the band
  frozen in PREREG_K_NO.md); a breach within 1 SE = PROVISIONAL
  (the original prereg's own provisional rule, applied here to the
  pooled dev calibration; SE = sd(p_i − y_i)/√n over the 720 scored
  rows); beyond 1.0pp + 1 SE = FAIL. The shipped arm's own pooled
  dev calibration is −4.044pp (mean P 0.5984 vs actual 0.6389) —
  outside the band — so leg (ii) is a real hurdle: the candidate must
  IMPROVE calibration, not merely match the shipped arm (FI precedent).
- (iii) Sign: candidate LL@2.5 ≤ shipped arm LL@2.5 in EVERY scored
  dev season (2022, 2023, 2024) — the cohort prereg's leg (iii),
  which governs this Q2 stage (the league prereg's own "at least
  half of dev seasons" rule applied to its X8 variant, not to Q2).
- KILL RULE: any leg FAIL → the candidate dies at dev; its sealed
  window is NEVER read. (i)+(iii) PASS with (ii) PROVISIONAL →
  PROVISIONAL PASS. All three CLEAN → CLEAN PASS.
- P6 worst-fold (descriptive): the scored dev season with the
  largest candidate LL@2.5, reported beside the shipped arm's LL
  for that season.

## Hard rules for this stage

- DEV ONLY. No sealed window is read — not 2025, not 2026, not any
  later season. A survivor is LISTED for the coordinator; its sealed
  read is a separate, coordinator-approved step.
- Local commits only, explicit paths, NEVER push.
- Independent verification: a second script with no shared code
  re-derives the verdict numbers from the replay output before the
  verdict is recorded.
- Design seal: no sealed-season row appears in any artefact written
  in this stage (inputs are the zero-sealed rebuilt CSV; outputs are
  dev-only numbers). The contamination scan is run over the Q2
  output dirs before the verdict is recorded.
