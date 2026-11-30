# Q2 referee-term preregistration — SE-Superettan (cards, gate_zero)

Frozen: 2026-11-30 08:00 WIB, by the improvement-program coordinator
(watchdog resume; Codex runs 1–5 failed, Stage A + Stage B
coordinator-implemented with independent verification — the escalation
the 02:37 WIB ledger entry ordered instead of a sixth Codex launch,
applied to SE per the 07:37 WIB ledger instruction). Committed on
branch `build/q2-referee` BEFORE any k fitting or Q2 replay computation
for SE. Cohort authority:
`league/improvement_scratch/Q2/PREREG_COHORT.md` (frozen 2026-11-30
01:04 WIB). League authority:
`league/SE-Superettan/prereg/PREREG_K_SE2.md` (frozen 2026-11-10).

## League facts (frozen)

- League: SE-Superettan. Shipped cards arm: **gate_zero**, primary line
  **3.5** (ladder 2.5/3.5/4.5 reported). No referee term in the shipped
  arm (the X8 referee arm exists in the engine's model.py but is NOT
  the shipped arm: the shipped harness runs gate_zero only).
- Dev: warmup 2021 (n=240 loaded), scored 2022 (n=240),
  2023 (n=240), 2024 (n=240), 2025 (n=240); scored total 960.
- Sealed window: 2026 virgin (n=240, complete) — NEVER read in this
  stage.
- Rebuilt dev input (Stage A, coordinator-implemented 08:00 WIB):
  `league/improvement_scratch/Q2/rebuilt_inputs/SE-Superettan/matches_dev_full.csv`,
  1200 rows, SHA-256 recorded in its MANIFEST.md, zero sealed rows
  asserted, field-identical to se2_matches.csv dev rows (0
  mismatches, verify_se.py PASS). Zero score-only rows dropped (the
  yellow target is event-derived and never absent); zero unfinished
  payloads skipped.

## THE VACUITY FACT (frozen — this league carries no referee data)

- **Named referee on 0/1200 dev rows — and 0/1440 rows in the whole
  league, dev + sealed.** Four independent sources agree: the SE
  builder docstring ("referee name is empty in all 1,440 payloads"),
  the original cards prereg ("NO X8 arm: referee names are empty in
  1,440/1,440 payloads, so the referee trait cannot be measured, let
  alone used"), `results_dev.json` referee_coverage (0.0 known in
  every season 2021–2025), and the shipped se2_matches.csv (0 named
  referees in 1,440 rows, verified again by verify_se.py).
- Consequence, frozen before any fit: the Q2 referee factor is
  **1.0 on every dev row at every k** (a match with no named referee
  gets factor 1.0 per the cohort prereg). The candidate is therefore
  **identical to the shipped arm** — same lambdas, same LL, same
  calibration, same per-season sign, at every k. Stage B measures
  exactly that; it cannot find a referee effect where no referee
  data exists. A "pass" here would mean only that the shipped arm's
  own dev numbers satisfy the legs, NOT that a referee term helps.
- **No sealed read for SE-Q2, whatever the dev verdict.** The
  shipped gate_zero arm already consumed the 2026 window once
  (`results_virgin.json`: 240 rows, LL@3.5 0.667511, calibration
  +3.768pp). A Q2 sealed read of the identical arm would be a
  RE-READ of an already-burned window, adding zero information and
  breaking the one-read rule in substance. The candidate's window
  is therefore closed by identity, not by a dev failure. Adoption
  is likewise a no-op: there is nothing to adopt — the shipped arm
  already is the candidate.

## Candidate construction (frozen, per cohort prereg)

- The shipped gate_zero arm runs UNMODIFIED (code imported from
  `league/SE-Superettan/engine/cards/model.py`; state evolves on
  actual yellows exactly as in the shipped run). For each scored dev
  match, its two expected-yellow lambdas (eh, ea) are multiplied
  EXTERNALLY by one referee factor for that match. Warmup rows are
  predicted (to evolve state) but never scored and never
  factor-adjusted for scoring; the factor is computed for scored
  rows only.
- Referee prior: the named referee's mean TOTAL yellows (home + away)
  per match over that referee's prior matches in the league's dev
  history (warmup + scored rows, the rebuilt input), with match date
  STRICTLY earlier than the current match's date. Same-date rows do
  not update one another (history is updated once per date, after all
  of that date's rows are scored). A referee with no prior matches, or
  a match with no named referee, gets factor 1.0.
- `league_mean` = mean total yellows over the 960 SCORED dev rows.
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
order as the shipped harness: sort by (date + "T00:00:00Z",
match_id); prediction before update, warmup first) and reproduce the
persisted dev result: row coverage identical (1200 rows loaded, 960
scored, per-season n = 240/240/240/240) and every persisted LL@3.5
value (pooled + per season, model/base/naive) reproduced within
|ΔLL| ≤ 1e-6. Any coverage mismatch or larger deviation =
FAIL-blocked at the replication gate (Q3 precedent) — no verdict is
claimed from mismatched coverage.

Persisted dev result to reproduce
(`league/SE-Superettan/engine/cards/results_dev.json`): pooled
LL@3.5 model 0.6725264996791430 / base 0.6908913297019896 /
naive 0.6824588560963287; per-season model LL@3.5 0.6708292623436095 /
0.6625756307642016 / 0.6933465530155115 / 0.6633545525932493 (2022 /
2023 / 2024 / 2025); r = 500.0 (model) / 500.0 (base) / 500.0
(naive, all capped). Shipped pooled calibration at 3.5: +2.616pp
(mean P 0.5616 vs actual 0.5354) — already outside the 1.0pp band,
so leg (ii) is a real hurdle even for the identical arm.

## Gate Zero legs (dev replay; mirror PREREG_K_SE2.md + cohort prereg)

- (i) Pooled candidate LL@3.5 ≤ shipped arm AND ≤ base rate AND
  ≤ naive trailing-10.
- (ii) Pooled candidate calibration at 3.5 within the original band:
  |mean P(over 3.5) − actual over-rate| ≤ 1.0pp = CLEAN (the band
  frozen in PREREG_K_SE2.md); a breach within 1 SE = PROVISIONAL
  (the original prereg's own provisional rule, applied here to the
  pooled dev calibration; SE = sd(p_i − y_i)/√n over the 960 scored
  rows); beyond 1.0pp + 1 SE = FAIL.
- (iii) Sign: candidate LL@3.5 ≤ shipped arm LL@3.5 in EVERY scored
  dev season (2022, 2023, 2024, 2025) — the cohort prereg's leg
  (iii), which governs this Q2 stage.
- KILL RULE: any leg FAIL → the candidate dies at dev; its sealed
  window is NEVER read. (i)+(iii) PASS with (ii) PROVISIONAL →
  PROVISIONAL PASS. All three CLEAN → CLEAN PASS. For SE the legs
  are decided by the shipped arm's own numbers, since the candidate
  IS the shipped arm (see the vacuity fact above).
- P6 worst-fold (descriptive): the scored dev season with the
  largest candidate LL@3.5, reported beside the shipped arm's LL
  for that season.

## Hard rules for this stage

- DEV ONLY. No sealed window is read — not 2026, not any later
  season. For SE this holds doubly: the 2026 window was already
  read once by the identical shipped arm (see the vacuity fact).
- Local commits only, explicit paths, NEVER push.
- Independent verification: a second script with no shared code
  re-derives the verdict numbers from the replay output before the
  verdict is recorded.
- Design seal: no sealed-season row appears in any artefact written
  in this stage (inputs are the zero-sealed rebuilt CSV; outputs are
  dev-only numbers). The contamination scan is run over the Q2
  output dirs before the verdict is recorded.
