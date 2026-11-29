# Q2 referee-term preregistration — BE-FirstDivisionA (cards, gate_zero)

Frozen: 2026-11-30 04:32 WIB, by the improvement-program coordinator
(watchdog resume; Codex runs 1–5 failed, Stage A + Stage B
coordinator-implemented with independent verification — the escalation
the 02:37 WIB ledger entry ordered instead of a sixth Codex launch,
applied to BE per the 03:40 WIB ledger instruction). Committed on branch
`build/q2-referee` BEFORE any k fitting or Q2 replay computation for BE.
Cohort authority: `league/improvement_scratch/Q2/PREREG_COHORT.md`
(frozen 2026-11-30 01:04 WIB). League authority:
`league/BE-FirstDivisionA/prereg/PREREG_K_BE.md` (frozen 2026-11-09).

## League facts (frozen)

- League: BE-FirstDivisionA. Shipped cards arm: **gate_zero**, primary line **3.5**
  (ladder 2.5/3.5/4.5 reported). No referee term in the shipped arm
  (the X8 referee arm exists in the engine and passed its own dev gate,
  but the shipped arm of record is gate_zero per the cohort census).
  BE's referee trait is the weakest adopted in the program (EDA F9,
  r = 0.378).
- Dev: warmup 2021/2022 (n=329 loaded), scored 2022/2023 (n=330),
  2023/2024 (n=312), 2024/2025 (n=313); scored total 955. (The
  original prereg's "dev n = 956" counts one score-only row whose
  yellow target is absent; the shipped harness drops it, so the
  replay population is 955. The warmup likewise loads 329 of 330
  index rows — the other score-only row, 3604331.)
- Sealed window: 2025/2026 (virgin, n=313) — NEVER read in this stage.
- Rebuilt dev input (Stage A, coordinator-built, verified):
  `league/improvement_scratch/Q2/rebuilt_inputs/BE-FirstDivisionA/matches_dev_full.csv`,
  1284 rows, SHA-256
  `8804adc56a69db0ba7ae8b351a8cb2f142e54b1da5df5706a0bb405c6b92d8ef`,
  zero sealed rows asserted. Named referee on 1069/1284 dev rows.
  The 2 dropped score-only rows are 3604331 (2021/2022) and 4449361
  (2023/2024) — the exact two the BE builder's own comment names.
- Persisted dev result to reproduce (replication gate):
  `league/BE-FirstDivisionA/engine/cards/results_dev.json` — pooled LL@3.5
  model 0.686060 / base 0.690591 / naive 0.690451; per-season model
  LL@3.5 0.688364 / 0.678179 / 0.691488; r = 500.0 for all three
  methods; dev_gate_pass True.

## Candidate construction (frozen, per cohort prereg)

- The shipped gate_zero arm runs UNMODIFIED (code imported from
  `league/BE-FirstDivisionA/engine/cards/model.py`; state evolves on actual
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
- `league_mean` = mean total yellows over the 955 SCORED dev rows.
- Shrinkage: rate_shrunk = (n_ref * rate_ref + k * league_mean) /
  (n_ref + k); factor = rate_shrunk / league_mean, clipped to
  [0.90, 1.10]. k grid frozen: {0, 1, 2, 4, 8, 16, 32}. k is selected
  by lowest pooled primary-line (3.5) dev log-loss; ties resolve to
  the smaller k. No post-verdict retuning; a different k is a NEW
  candidate with a new preregistration.
- Count distribution: NB with the persisted r = 500.0 for model/base/
  naive (the shipped harness's `estimate_r` on warmup records, capped
  at 500.0), identical for the shipped arm and the candidate. LL is
  Bernoulli log-loss on P(over 3.5) vs the actual over indicator.

## Replication gate (before the candidate is judged)

Re-run the UNMODIFIED shipped arm on the rebuilt dev input (same row
order as the shipped harness: sort by (date, match_id); prediction
before update, warmup first) and reproduce the persisted dev result:
row coverage identical (1284 rows loaded, 955 scored, per-season
n = 330/312/313) and every persisted LL@3.5 value (pooled + per
season, model/base/naive) reproduced within |ΔLL| ≤ 1e-6. Any
coverage mismatch or larger deviation = FAIL-blocked at the
replication gate (Q3 precedent) — no verdict is claimed from
mismatched coverage.

## Gate Zero legs (dev replay; mirror PREREG_K_BE.md)

- (i) Pooled candidate LL@3.5 ≤ shipped arm AND ≤ base rate AND
  ≤ naive trailing-10.
- (ii) Pooled candidate calibration at 3.5 within the original band:
  |mean P(over 3.5) − actual over-rate| ≤ 1.0pp = CLEAN (the band
  frozen in PREREG_K_BE.md); a breach within 1 SE = PROVISIONAL
  (the original prereg's own provisional rule, applied here to the
  pooled dev calibration; SE = sd(p_i − y_i)/√n over the 955 scored
  rows); beyond 1.0pp + 1 SE = FAIL. The shipped arm's own pooled
  dev calibration is −0.4053pp (persisted), so leg (ii) is a real
  hurdle, not a formality.
- (iii) Sign: candidate LL@3.5 ≤ shipped arm LL@3.5 in EVERY scored
  dev season (2022/2023, 2023/2024, 2024/2025).
- KILL RULE: any leg FAIL → the candidate dies at dev; its sealed
  window is NEVER read. (i)+(iii) PASS with (ii) PROVISIONAL →
  PROVISIONAL PASS. All three CLEAN → CLEAN PASS.
- P6 worst-fold (descriptive): the scored dev season with the
  largest candidate LL@3.5, reported beside the shipped arm's LL
  for that season.

## Hard rules for this stage

- DEV ONLY. No sealed window is read — not 2025/2026, not any later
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
