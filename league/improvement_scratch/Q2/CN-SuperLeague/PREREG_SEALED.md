# Q2 sealed-read preregistration — CN-SuperLeague (cards, gate_zero + referee term)

Frozen: 2026-11-30 09:35 WIB, by the improvement-program coordinator
(watchdog resume; heartbeat 08:38 WIB was 50 min old, >= 45-min
threshold). Committed on branch `build/q2-referee` BEFORE any sealed
access — before the sealed-input builder runs, before any sealed
payload is opened, before any sealed computation. One read, verdict
final, no iteration against the window after the read.

Cohort authority: `league/improvement_scratch/Q2/PREREG_COHORT.md`
(frozen 2026-11-30 01:04 WIB). Dev-stage authority:
`league/improvement_scratch/Q2/CN-SuperLeague/PREREG.md` (frozen
2026-11-30 05:33 WIB) + `VERDICT.md` (PROVISIONAL PASS at dev,
2026-11-30 05:36 WIB). League authority:
`league/CN-SuperLeague/prereg/PREREG_K_CN.md` (frozen 2026-11-10).
Sealed-leg design: Lane 1 fresh-prereg pattern
(`league/improvement_scratch/LANE1_WAVE1/cohort_report.md` §1.5)
as applied in `league/CO-PrimeraA/prereg/PREREG_L1_K_CO.md` —
legs (i)/(ii) judged on the sealed window, leg (iii) the dev sign
check, both-pass rule adapted (the shipped arm cannot ship under
this preregistration; only the candidate can).

## Arm of record and comparators

- **Arm of record: the Q2 referee-factor candidate at frozen k = 1**
  (selected at dev: lowest pooled dev LL@3.5 on the frozen grid
  {0,1,2,4,8,16,32}; NO refit on the sealed window — a different k
  is a NEW candidate with a new preregistration, never a retune).
  Candidate = unmodified shipped gate_zero arm, its two
  expected-yellow lambdas (eh, ea) multiplied EXTERNALLY by one
  referee factor per match: factor from the shrunk referee rate
  ratio, clipped to [0.90, 1.10]; factor 1.0 when the match has no
  named referee or the referee has no prior matches.
- Shipped gate_zero arm — retained as comparator/baseline only
  (its dev numbers are recomputed as a guard; it cannot ship under
  this preregistration).
- Baselines (harness, unchanged): league base rate and naive
  trailing-10, through the same count distribution as the shipped
  harness.

## Frozen dev numbers (the guard)

From `replay_cn_results.json` (replication exact, max |dLL| = 0.0):

- Rebuilt dev input: `rebuilt_inputs/CN-SuperLeague/matches_dev_full.csv`,
  720 rows, SHA-256
  `bac3072af103c4db089f2a72ab6b5ba6364c5778f3377e63d23ceca9551da4bf`.
- league_mean (scored dev rows) = **3.83125** total yellows/match — FROZEN,
  not recomputed over sealed rows.
- r (warmup 2023): model 24.519526067429684 / base 28.823503364461043 /
  naive 34.850544513023515 — FROZEN (re-estimated on the same warmup
  rows in the sealed run; must reproduce exactly).
- Candidate at k=1, pooled dev LL@3.5 **0.6794621837769679**,
  calibration −2.671827097599555pp (mean P − actual), SE 2.2505972080487817pp.
  Per-season candidate LL: 2024 **0.6793675366400788**,
  2025 **0.6795568309138571**.
- Shipped pooled dev LL@3.5: model 0.6867700746128726, base 0.6931573382590557,
  naive 0.6955600736669185.
- Dev legs: (i) PASS, (ii) PROVISIONAL, (iii) PASS (candidate ≤ shipped
  in both scored seasons: 2024 0.679368 vs 0.683347; 2025 0.679557 vs
  0.690193). P6 worst fold: 2025 (candidate 0.679557 vs shipped 0.690193).

## Sealed window (frozen)

- Window: **2026, complete season** — 240 warehouse index rows
  (league_id 120), dates 2026-03-06 .. 2026-11-08, 30 rounds x 8
  matches; last match 2026-11-08, before this run (2026-11-30).
  Window completeness pinned from the index row count (240) and
  date range only — no sealed payload, score, or outcome was read
  to establish it.
- Sealed input: `rebuilt_inputs/CN-SuperLeague/matches_sealed_2026.csv`,
  built by `rebuilt_inputs/build_cn_sealed.py` (the CN builder's own
  `build()` per index-selected row, same code that wrote the frozen
  `cn_matches.csv`; sorted by (date, match_id)). Rows whose
  stats-feed yellow target is absent are dropped per harness parity
  (the shipped harness skips target-absent rows, never imputes);
  the dropped count is a measured fact recorded in the manifest,
  and the scored n = 240 − dropped. Expected: 0 dropped (dev had 0).
- The sealed builder refuses to run if its output already exists
  (single build); the sealed replay refuses to run if its results
  file already carries a verdict (single read).

## Sealed protocol (frozen)

- Walk-forward CONTINUES from the dev run's end state: the Online
  model runs over warmup 2023 + scored 2024/2025 + sealed 2026 in
  one chronological pass (sort by (date, match_id); prediction
  before update; warmup predicted but never scored). r is estimated
  on the warmup records exactly as in the dev replay.
- **Dev guard, checked BEFORE any sealed scoring:** the sealed run
  first replays the dev rows only and asserts the frozen dev numbers
  reproduce — candidate pooled LL@3.5 and per-season LL within
  |ΔLL| ≤ 1e-6 of the frozen values above, shipped pooled LL within
  1e-6 of results_dev.json. If the guard fails, the run STOPS before
  the sealed CSV is loaded: no sealed read, verdict written as a
  STOPPED report explaining the discrepancy (K-CO precedent).
- Referee priors on sealed rows: the named referee's mean TOTAL
  yellows over that referee's prior matches in the league's history
  (warmup + scored dev + earlier sealed dates), match date STRICTLY
  earlier than the current match's date; same-date rows do not
  update one another (history updated once per date, after all of
  that date's rows are scored). Warmup rows feed the history, as in
  the dev replay. `league_mean` stays the frozen dev value 3.83125.
  Factor clipped to [0.90, 1.10]; k = 1 frozen.
- Count distribution: NB with the frozen r, identical for shipped
  arm and candidate. LL is Bernoulli log-loss on P(over 3.5) vs the
  actual over indicator. Primary line **3.5** (ladder 3.5/4.5
  reported for the sealed window as information only; gates at 3.5).
- Calibration convention: gate_lib — predicted − actual
  (mean P(over 3.5) − actual over-rate), in pp; SE =
  sd(p_i − y_i)/√n. The original prereg reports actual − predicted;
  the legs use |breach|, so they are identical.
- Preregistered sensitivity (NOT a gate leg; PREREG_K_CN.md):
  on the sealed read, the candidate's AND the shipped arm's LL@3.5
  and calibration are ALSO computed against the event-feed target
  (ev_yellow_home + ev_yellow_away) and reported in the verdict.
  Rows where either event-feed column is absent are excluded from
  the sensitivity only; the excluded count is reported.

## GATE LEGS (frozen — mirror PREREG_K_CN.md virgin legs + Lane 1 §1.5)

- (i) Sealed LL@3.5: candidate ≤ shipped gate_zero sealed LL AND
  ≤ league base rate AND ≤ naive trailing-10.
- (ii) Sealed calibration: |mean P(over 3.5) − actual over-rate|
  ≤ 1.0pp = CLEAN; a breach within 1 SE of the boundary
  (≤ 1.0pp + SE) = PROVISIONAL; beyond it = FAIL.
- (iii) Sign: candidate dev LL@3.5 ≤ shipped dev LL@3.5 in at
  least half the scored dev seasons — established at dev, 2 of 2
  (2024, 2025); carried from the frozen dev verdict and re-checked
  by the dev guard (not judged on the single sealed season).
- Verdict labels: all legs clean → CLEAN PASS; (i) and (iii)
  passed with (ii) PROVISIONAL → PROVISIONAL PASS; otherwise FAIL.
  One read, verdict final.

## Post-verdict (frozen)

- If PASS: NOTHING ships under this preregistration. Adoption into
  the shipped layer still requires the user's word (runner-change
  rule), and before any join the referee operational gate runs
  (K-CO precedent): probe the upcoming CN-SuperLeague fixtures for
  pre-match referee publication — a PASS ships with the fallback
  condition attached (unnamed / no-prior referee → factor 1.0, no
  imputation). No merge under this preregistration.
- If FAIL: nothing ships; the 2026 window is burned for this
  candidate. The original K-CN verdict stands unrevised — this
  sealed read is a new candidate judged on its own preregistration.
- Independent verification: a second script with no shared code
  re-derives the sealed numbers (own state machine, own NB pmf via
  lgamma, own referee walk, own LL/calibration arithmetic) from the
  raw CSVs before the verdict is recorded; it also re-checks the
  dev guard, the frozen k, the input SHAs, and runs the design-seal
  scan (no sealed match_id in any Q2 output except this read's own
  artefacts).
- Design seal: no sealed-season row appears in any artefact except
  this read's own inputs/outputs (sealed CSV, manifest, results,
  predictions, verdict).
- Local commits only, explicit paths, NEVER push.
