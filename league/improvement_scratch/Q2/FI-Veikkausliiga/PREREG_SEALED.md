# Q2 sealed-read preregistration — FI-Veikkausliiga (cards, gate_zero + referee term)

Frozen: 2026-11-30 10:00 WIB, by the improvement-program coordinator
(watchdog resume; heartbeat 09:41 WIB was ~17 min old, < 45-min
threshold, but the 09:41 ledger entry explicitly instructed this run
to execute the FI sealed read — the instruction-driven-resume
precedent of 01:28/02:03/02:37/06:37/07:06/07:37/07:58/08:09/08:28/
08:38/09:28). Committed on branch `build/q2-referee` BEFORE any sealed
access — before the sealed-input builder runs, before any sealed
payload is opened, before any sealed computation. One read, verdict
final, no iteration against the window after the read.

Cohort authority: `league/improvement_scratch/Q2/PREREG_COHORT.md`
(frozen 2026-11-30 01:04 WIB). Dev-stage authority:
`league/improvement_scratch/Q2/FI-Veikkausliiga/PREREG.md` (frozen
2026-11-30 06:40 WIB) + `VERDICT.md` (PROVISIONAL PASS at dev,
2026-11-30 06:35 WIB). League authority:
`league/FI-Veikkausliiga/prereg/PREREG_K_FI.md` (frozen 2026-11-10).
Sealed-leg design: Lane 1 fresh-prereg pattern
(`league/improvement_scratch/LANE1_WAVE1/cohort_report.md` §1.5)
as applied in `league/CO-PrimeraA/prereg/PREREG_L1_K_CO.md` and in
the Q2 CN sealed read (`Q2/CN-SuperLeague/PREREG_SEALED.md`, commit
00eab0bd) — legs (i)/(ii) judged on the sealed window, leg (iii) the
dev sign check, both-pass rule adapted (the shipped arm cannot ship
under this preregistration; only the candidate can).

## Arm of record and comparators

- **Arm of record: the Q2 referee-factor candidate at frozen k = 4**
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

From `replay_fi_results.json` (replication exact, max |dLL| = 0.0):

- Rebuilt dev input: `rebuilt_inputs/FI-Veikkausliiga/matches_dev_full.csv`,
  840 rows, SHA-256
  `4c2bd5ae57db3e6267c713dba8a3d433b7e5e6363fa5189356d67d41a0e940a1`.
- league_mean (scored dev rows) = **4.135693215339233** total yellows/match — FROZEN,
  not recomputed over sealed rows.
- r (warmup 2021): model 500.0 / base 500.0 / naive 500.0 (all capped) — FROZEN
  (re-estimated on the same warmup rows in the sealed run; must reproduce exactly).
- Candidate at k=4, pooled dev LL@3.5 **0.6729478519698354**,
  calibration +1.884233474173369pp (mean P − actual), SE 1.8816940401556133pp.
  Per-season candidate LL: 2022 **0.6779401364654682**,
  2023 **0.6823299660937887**, 2024 **0.6215932161169717**,
  2025 **0.70783881026338**.
- Shipped pooled dev LL@3.5: model 0.6739911944028834, base 0.6743192598805133,
  naive 0.6770921476221382.
- Shipped per-season dev LL@3.5 (model): 2022 0.6779401364654682,
  2023 0.6823299660937887, 2024 0.6215932161169717, 2025 0.7118353422950549.
- Dev legs: (i) PASS, (ii) PROVISIONAL, (iii) PASS (candidate ≤ shipped
  in all four scored seasons: 2022–2024 tie exactly — no referee data —
  2025 0.707839 vs 0.711835). P6 worst fold: 2025 (candidate 0.707839 vs
  shipped 0.711835).

## Sealed window (frozen)

- Window: **2026, complete season** — 177 warehouse index rows
  (league_id 51), dates 2026-04-04 .. 2026-11-08; last match 2026-11-08,
  before this run (2026-11-30). Window completeness pinned from the
  index row count (177) and date range only — no sealed payload, score,
  or outcome was read to establish it.
- Sealed input: `rebuilt_inputs/FI-Veikkausliiga/matches_sealed_2026.csv`,
  built by `rebuilt_inputs/build_fi_sealed.py` (the FI Stage A
  `extract_row` — the replica of the FI builder's own `main()` row
  block — per index-selected row; same code that wrote the frozen
  `matches_dev_full.csv`; sorted by (date, match_id)). The FI target
  is event-derived (yellow_home = ev_yellow_home) and never absent,
  so the expected dropped count is 0; a target-absent row STOPS the
  build (the shipped harness reads yellow_home/yellow_away directly
  with no skip — there is no drop path to mirror). An unfinished
  payload likewise STOPS the build (Stage A precedent: no silent skip).
  The dropped count is a measured fact recorded in the manifest, and
  the scored n = 177 − dropped. Expected: 0 dropped.
- The sealed builder refuses to run if its output already exists
  (single build); the sealed replay refuses to run if its results
  file already carries a verdict (single read).
- **Not a re-read:** the candidate is NOT identical to the shipped arm
  (k=4 with referee factors on named-referee rows; the dev gain came
  entirely from 2025's 36 named-referee rows), so this is a genuine
  single read of the window for the candidate. (Contrast FO/SE, whose
  candidates were the shipped arm itself and needed no sealed read.)
  The shipped arm's sealed numbers are recomputed here as comparator
  only.

## Sealed protocol (frozen)

- Walk-forward CONTINUES from the dev run's end state: the Online
  model runs over warmup 2021 + scored 2022/2023/2024/2025 + sealed
  2026 in one chronological pass (sort by (date, match_id); prediction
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
  the dev replay. `league_mean` stays the frozen dev value
  4.135693215339233. Factor clipped to [0.90, 1.10]; k = 4 frozen.
- Count distribution: NB with the frozen r, identical for shipped
  arm and candidate. LL is Bernoulli log-loss on P(over 3.5) vs the
  actual over indicator. Primary line **3.5** (ladder 3.5/4.5
  reported for the sealed window as information only; gates at 3.5).
- Calibration convention: gate_lib — predicted − actual
  (mean P(over 3.5) − actual over-rate), in pp; SE =
  sd(p_i − y_i)/√n. The original prereg reports actual − predicted;
  the legs use |breach|, so they are identical.
- Preregistered sensitivity (NOT a gate leg; the mirror of EDA F6 in
  PREREG_K_FI.md, which validated the event target against the stats
  feed where both exist): on the sealed read, the candidate's AND the
  shipped arm's LL@3.5 and calibration are ALSO computed against the
  stats-feed target (stats_yellow_home + stats_yellow_away) and
  reported in the verdict. Rows where either stats column is absent
  are excluded from the sensitivity only; the excluded count is
  reported. (For FI the primary target IS the event feed, so the
  alternative target is the stats feed — the reverse of CN, whose
  primary is the stats feed.)

## GATE LEGS (frozen — mirror PREREG_K_FI.md virgin legs + Lane 1 §1.5)

- (i) Sealed LL@3.5: candidate ≤ shipped gate_zero sealed LL AND
  ≤ league base rate AND ≤ naive trailing-10.
- (ii) Sealed calibration: |mean P(over 3.5) − actual over-rate|
  ≤ 1.0pp = CLEAN; a breach within 1 SE of the boundary
  (≤ 1.0pp + SE) = PROVISIONAL; beyond it = FAIL.
- (iii) Sign: candidate dev LL@3.5 ≤ shipped dev LL@3.5 in at
  least half the scored dev seasons — established at dev, 4 of 4
  (2022, 2023, 2024, 2025); carried from the frozen dev verdict and
  re-checked by the dev guard (not judged on the single sealed season).
- Verdict labels: all legs clean → CLEAN PASS; (i) and (iii)
  passed with (ii) PROVISIONAL → PROVISIONAL PASS; otherwise FAIL.
  One read, verdict final.

## Post-verdict (frozen)

- If PASS: NOTHING ships under this preregistration. Adoption into
  the shipped layer still requires the user's word (runner-change
  rule), and before any join the referee operational gate runs
  (K-CO precedent): probe the upcoming FI-Veikkausliiga fixtures for
  pre-match referee publication — a PASS ships with the fallback
  condition attached (unnamed / no-prior referee → factor 1.0, no
  imputation). No merge under this preregistration.
- If FAIL: nothing ships; the 2026 window is burned for this
  candidate. The original K-FI verdict stands unrevised — this
  sealed read is a new candidate judged on its own preregistration.
- Independent verification: a second script with no shared code
  re-derives the sealed numbers (own state machine, own NB pmf via
  lgamma, own referee walk, own LL/calibration arithmetic) from the
  raw CSVs before the verdict is recorded; it also re-checks the
  dev guard, the frozen k, the input SHAs, the sealed CSV's
  field-identity against the frozen fi_matches.csv 2026 rows, and
  runs the design-seal scan (no sealed match_id in any Q2 output
  except this read's own artefacts).
- Design seal: no sealed-season row appears in any artefact except
  this read's own inputs/outputs (sealed CSV, manifest, results,
  predictions, verdict).
- Local commits only, explicit paths, NEVER push.
