# Q2 sealed-read preregistration — KR-KLeague1 (cards, gate_zero + referee term)

Frozen: 2026-11-30 10:34 WIB, by the improvement-program coordinator
(watchdog resume; heartbeat 10:10 WIB was ~18 min old, < 45-min
threshold, but the 10:10 ledger entry explicitly instructed this run
to execute the KR sealed read — the instruction-driven-resume
precedent of 01:28/02:03/02:37/06:37/07:06/07:37/07:58/08:09/08:28/
08:38/09:28/09:58). Committed on branch `build/q2-referee` BEFORE any sealed
access — before the sealed-input builder runs, before any sealed
payload is opened, before any sealed computation. One read, verdict
final, no iteration against the window after the read.

Cohort authority: `league/improvement_scratch/Q2/PREREG_COHORT.md`
(frozen 2026-11-30 01:04 WIB). Dev-stage authority:
`league/improvement_scratch/Q2/KR-KLeague1/PREREG.md` (frozen
2026-11-30 07:02 WIB) + `VERDICT.md` (CLEAN PASS at dev,
2026-11-30 06:58 WIB). League authority:
`league/KR-KLeague1/prereg/PREREG_K_KR.md` (frozen 2026-11-09).
Sealed-leg design: Lane 1 fresh-prereg pattern
(`league/improvement_scratch/LANE1_WAVE1/cohort_report.md` §1.5)
as applied in the Q2 CN and FI sealed reads
(`Q2/CN-SuperLeague/PREREG_SEALED.md`, commit 00eab0bd;
`Q2/FI-Veikkausliiga/PREREG_SEALED.md`, commit 11dcefc8) — legs
(i)/(ii) judged on the sealed window, leg (iii) the dev sign check,
both-pass rule adapted (the shipped arm cannot ship under this
preregistration; only the candidate can).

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

From `replay_kr_results.json` (replication exact, max |dLL| = 0.0):

- Rebuilt dev input: `rebuilt_inputs/KR-KLeague1/matches_dev_full.csv`,
  912 rows, SHA-256
  `1a44cba9b137604e13102da5d588b3e43a5b747d57864608cab3964fc58b2ace`.
- league_mean (scored dev rows) = **3.3991228070175437** total yellows/match — FROZEN,
  not recomputed over sealed rows.
- r (warmup 2021): model 500.0 / base 500.0 / naive 500.0 (all capped) — FROZEN
  (re-estimated on the same warmup rows in the sealed run; must reproduce exactly).
- Candidate at k=1, pooled dev LL@3.5 **0.6804605925287589**,
  calibration −0.9646400653623821pp (mean P − actual), SE 1.8890390810515931pp.
  Per-season candidate LL: 2022 **0.69510085758183**,
  2023 **0.686454099514061**, 2024 **0.6598268204903855**.
- Shipped pooled dev LL@3.5: model 0.6863538141700005, base 0.6908599073906704,
  naive 0.702985041803593.
- Shipped per-season dev LL@3.5 (model): 2022 0.700369467319576,
  2023 0.6893766076024541, 2024 0.6693153675879714.
- Dev legs: (i) PASS, (ii) CLEAN, (iii) PASS (candidate ≤ shipped
  in all three scored seasons). P6 worst fold: 2022 (candidate 0.695101 vs
  shipped 0.700369).

## Sealed window (frozen)

- Window: **2025, complete season** — 228 warehouse index rows
  (league_id 9080), dates 2025-02-15 .. 2025-11-30; last match 2025-11-30,
  before this run (2026-11-30). Window completeness pinned from the
  index row count (228) and date range only — no sealed payload, score,
  or outcome was read to establish it.
- Sealed input: `rebuilt_inputs/KR-KLeague1/matches_sealed_2025.csv`,
  built by `rebuilt_inputs/build_kr_sealed.py` (the KR Stage A
  `extract_row` — the replica of the KR builder's own `main()` row
  block — per index-selected row; same code that wrote the frozen
  `matches_dev_full.csv`; sorted by (date, match_id)). The KR target
  is event-feed yellows when events exist, stats fallback otherwise
  (PREREG_K_KR.md); a target-absent row STOPS the build (the shipped
  harness reads yellow_home/yellow_away directly with no skip — there
  is no drop path to mirror). An unfinished payload likewise STOPS
  the build (Stage A precedent: no silent skip). The dropped count is
  a measured fact recorded in the manifest, and the scored n = 228 −
  dropped. Expected: 0 dropped (the shipped `kr_matches.csv` carries
  228 rows for 2025 with no absent target — recorded here only as the
  cross-check expectation, not as a frozen outcome of this build).
- The sealed builder refuses to run if its output already exists
  (single build); the sealed replay refuses to run if its results
  file already carries a verdict (single read).
- **Disclosure — the shipped arm has read this window once before.**
  The 2025 season is the shipped arm's original virgin window
  (`league/KR-KLeague1/engine/cards/results_virgin.json`, n=228:
  gate_zero LL@3.5 0.6764913738443823, base 0.68923881030138, naive
  0.6978771000469084; mean P(over 3.5) 0.4299711982255521 vs actual
  0.4473684210526316, calibration −1.740pp). The ledger and the KR dev
  verdict call 2025 the candidate's "unread window" — precise
  meaning: unread **by the candidate**. The candidate (k=1 referee
  factor) has never been scored on 2025, and no 2025 outcome informed
  its design (k frozen on dev 2022–2024 only; no refit). The sealed
  read below is therefore a genuine single prospective evaluation of
  the candidate. The one consequence is disclosed, not hidden: leg
  (i)'s shipped-arm threshold on this window is known in advance from
  the virgin file — the threshold, not the candidate's number, which
  is what the read measures. To make the lineage checkable, the sealed
  run recomputes the shipped arm's sealed numbers and asserts they
  reproduce `results_virgin.json` (LL@3.5 model/base/naive) within
  |ΔLL| ≤ 1e-6 — a virgin-consistency guard. If it fails, the verdict
  is recorded as STOPPED (inconsistent input lineage) and no PASS/FAIL
  is claimed. (Contrast FO/SE, whose candidates were the shipped arm
  itself and needed no sealed read at all.)

## Sealed protocol (frozen)

- Walk-forward CONTINUES from the dev run's end state: the Online
  model runs over warmup 2021 + scored 2022/2023/2024 + sealed
  2025 in one chronological pass (sort by (date, match_id); prediction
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
  3.3991228070175437. Factor clipped to [0.90, 1.10]; k = 1 frozen.
- Count distribution: NB with the frozen r, identical for shipped
  arm and candidate. LL is Bernoulli log-loss on P(over 3.5) vs the
  actual over indicator. Primary line **3.5** (ladder 2.5/4.5
  reported for the sealed window as information only; gates at 3.5).
- Calibration convention: gate_lib — predicted − actual
  (mean P(over 3.5) − actual over-rate), in pp; SE =
  sd(p_i − y_i)/√n. The original prereg reports actual − predicted;
  the legs use |breach|, so they are identical.
- Preregistered sensitivity (NOT a gate leg; the mirror of the
  PREREG_K_KR.md dev agreement note — 683 both-present, 630 equal,
  53 disagree, events larger in 47): on the sealed read, the
  candidate's AND the shipped arm's LL@3.5 and calibration are ALSO
  computed against the pure stats-feed target
  (yellow_cards_home + yellow_cards_away) and reported in the
  verdict. Rows where either stats column is absent are excluded
  from the sensitivity only; the excluded count is reported. (For KR
  the primary target is events-first with stats fallback, so the
  alternative target is the pure stats feed — the same direction as
  FI, the reverse of CN, whose primary is the stats feed.)

## GATE LEGS (frozen — mirror PREREG_K_KR.md virgin legs + Lane 1 §1.5)

- (i) Sealed LL@3.5: candidate ≤ shipped gate_zero sealed LL AND
  ≤ league base rate AND ≤ naive trailing-10.
- (ii) Sealed calibration: |mean P(over 3.5) − actual over-rate|
  ≤ 1.0pp = CLEAN; a breach within 1 SE of the boundary
  (≤ 1.0pp + SE) = PROVISIONAL; beyond it = FAIL.
- (iii) Sign: candidate dev LL@3.5 ≤ shipped dev LL@3.5 in at
  least half the scored dev seasons — established at dev, 3 of 3
  (2022, 2023, 2024); carried from the frozen dev verdict and
  re-checked by the dev guard (not judged on the single sealed season).
- Verdict labels: all legs clean → CLEAN PASS; (i) and (iii)
  passed with (ii) PROVISIONAL → PROVISIONAL PASS; otherwise FAIL.
  One read, verdict final.

## Post-verdict (frozen)

- If PASS: NOTHING ships under this preregistration. Adoption into
  the shipped layer still requires the user's word (runner-change
  rule), and before any join the referee operational gate runs
  (K-CO precedent): probe the upcoming KR-KLeague1 fixtures for
  pre-match referee publication — a PASS ships with the fallback
  condition attached (unnamed / no-prior referee → factor 1.0, no
  imputation). No merge under this preregistration.
- If FAIL: nothing ships; the 2025 window is burned for this
  candidate. The original K-KR verdict stands unrevised — this
  sealed read is a new candidate judged on its own preregistration.
- Independent verification: a second script with no shared code
  re-derives the sealed numbers (own state machine, own NB pmf via
  lgamma, own referee walk, own LL/calibration arithmetic) from the
  raw CSVs before the verdict is recorded; it also re-checks the
  dev guard, the frozen k, the input SHAs, the virgin-consistency
  guard, the sealed CSV's field-identity against the frozen
  kr_matches.csv 2025 rows, and runs the design-seal scan (no sealed
  match_id in any Q2 output except this read's own artefacts).
- Design seal: no sealed-season row appears in any artefact except
  this read's own inputs/outputs (sealed CSV, manifest, results,
  predictions, verdict).
- Local commits only, explicit paths, NEVER push.
