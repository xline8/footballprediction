# Q2 referee-term preregistration — FO-PremierLeague (cards, shrink)

Frozen: 2026-11-30 08:35 WIB, by the improvement-program coordinator
(watchdog resume; Codex runs 1–5 failed, Stage A + Stage B
coordinator-implemented with independent verification — the escalation
the 02:37 WIB ledger entry ordered instead of a sixth Codex launch,
applied to FO per the 08:09 WIB ledger instruction; FO is the LAST
cohort league, DK/ID warehouse-absent). Committed on branch
`build/q2-referee` BEFORE any k fitting or Q2 replay computation
for FO. Cohort authority:
`league/improvement_scratch/Q2/PREREG_COHORT.md` (frozen 2026-11-30
01:04 WIB). League authority:
`league/FO-PremierLeague/prereg/PREREG_K_FO.md` (frozen 2026-11-10).

## League facts (frozen)

- League: FO-PremierLeague. Shipped cards arm: **shrink**
  (Gate Zero with K_PRIOR = 16 instead of 8), primary line **3.5**
  (ladder 3.5/4.5 reported). No referee term in the shipped arm
  (the X8 referee arm was DROPPED at the data level in the original
  prereg: referee text empty in 810/810 payloads).
- Dev: warmup 2021 (n=135 loaded), scored 2022 (n=134 — the awarded
  match 3822183 excluded), 2023 (n=135), 2024 (n=135), 2025 (n=135);
  scored total 539; loaded total 674.
- Sealed window: 2026 virgin (n=135, complete) — NEVER read in this
  stage. It was already read once by the shipped SHRINK arm in Lane 1
  (K-FO CLEAN PASS, `results_virgin_l1.json`).
- Rebuilt dev input (Stage A, coordinator-implemented 08:33 WIB):
  `league/improvement_scratch/Q2/rebuilt_inputs/FO-PremierLeague/matches_dev_full.csv`,
  674 rows, SHA-256 recorded in its MANIFEST.md, zero sealed rows
  asserted, 21 shipped fields identical to
  fo_premier_league_matches.csv dev rows (0 mismatches, verify_fo.py
  PASS). One awarded row dropped (3822183, harness parity). One
  seal-driven deviation, recorded in the build script: canonical team
  names voted over the selected dev rows only, not over all 810
  index rows as the builder does — verified harmless (0 mismatches).

## THE VACUITY FACT (frozen — this league carries no referee data)

- **Named referee on 0/674 dev rows — and 0/810 rows in the whole
  league, dev + sealed.** Three independent sources agree: the
  original cards prereg ("No referee arm exists: the appointed
  referee's identity is empty in all 810 payloads
  (`infoBox.Referee.text` == \"\")"), the shipped
  fo_premier_league_matches.csv (no referee field exists at all),
  and the Stage A rebuild (0 named referees in 674 dev rows,
  verify_fo.py PASS).
- Consequence, frozen before any fit: the Q2 referee factor is
  **1.0 on every dev row at every k** (a match with no named referee
  gets factor 1.0 per the cohort prereg). The candidate is therefore
  **identical to the shipped arm** — same lambdas, same LL, same
  calibration, same per-season sign, at every k. Stage B measures
  exactly that; it cannot find a referee effect where no referee
  data exists. A "pass" here would mean only that the shipped arm's
  own dev numbers satisfy the legs, NOT that a referee term helps.
- **No sealed read for FO-Q2, whatever the dev verdict.** The
  shipped shrink arm already consumed the 2026 window once
  (`results_virgin_l1.json`: 135 rows). A Q2 sealed read of the
  identical arm would be a RE-READ of an already-burned window,
  adding zero information and breaking the one-read rule in
  substance. The candidate's window is therefore closed by identity,
  not by a dev failure. Adoption is likewise a no-op: there is
  nothing to adopt — the shipped arm already is the candidate.

## Candidate construction (frozen, per cohort prereg)

- The shipped shrink arm runs UNMODIFIED (code imported from
  `league/FO-PremierLeague/engine/cards/model.py`, `Online(16)`;
  state evolves on actual yellows exactly as in the shipped run).
  For each scored dev match, its two expected-yellow lambdas (eh, ea)
  are multiplied EXTERNALLY by one referee factor for that match.
  Warmup rows are predicted (to evolve state) but never scored and
  never factor-adjusted for scoring; the factor is computed for
  scored rows only.
- Referee prior: the named referee's mean TOTAL yellows (home + away)
  per match over that referee's prior matches in the league's dev
  history (warmup + scored rows, the rebuilt input), with match date
  STRICTLY earlier than the current match's date. Same-date rows do
  not update one another (history is updated once per date, after all
  of that date's rows are scored). A referee with no prior matches, or
  a match with no named referee, gets factor 1.0.
- `league_mean` = mean total yellows over the 539 SCORED dev rows.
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
row coverage identical (674 rows loaded, 539 scored, per-season n =
134/135/135/135) and every persisted LL@3.5 value (pooled + per
season, model/base/naive) reproduced within |ΔLL| ≤ 1e-6. Any
coverage mismatch or larger deviation = FAIL-blocked at the
replication gate (Q3 precedent) — no verdict is claimed from
mismatched coverage.

Persisted dev result to reproduce
(`league/FO-PremierLeague/engine/cards/results_dev.json`, shrink
arm): pooled LL@3.5 model 0.6810001160073882 / base
0.6824203648810964 / naive 0.6930443087223409; per-season model
LL@3.5 0.6816003232097347 / 0.6759905097543808 / 0.6808013064355036 /
0.6856127706092102 (2022 / 2023 / 2024 / 2025); r = 138.7462283691852
(model) / 500.0 (base) / 66.37312269459582 (naive). Shipped pooled
calibration at 3.5: −3.095pp (mean P 0.5627 vs actual 0.5937) —
already outside the 1.0pp band, so leg (ii) is a real hurdle even
for the identical arm.

## Gate Zero legs (dev replay; mirror PREREG_K_FO.md + cohort prereg)

- (i) Pooled candidate LL@3.5 ≤ shipped arm AND ≤ base rate AND
  ≤ naive trailing-10.
- (ii) Pooled candidate calibration at 3.5 within the original band:
  |mean P(over 3.5) − actual over-rate| ≤ 1.0pp = CLEAN (the band
  frozen in PREREG_K_FO.md); a breach within 1 SE = PROVISIONAL
  (the original prereg's own provisional rule, applied here to the
  pooled dev calibration; SE = sd(p_i − y_i)/√n over the 539 scored
  rows); beyond 1.0pp + 1 SE = FAIL.
- (iii) Sign: candidate LL@3.5 ≤ shipped arm LL@3.5 in EVERY scored
  dev season (2022, 2023, 2024, 2025) — the cohort prereg's leg
  (iii), which governs this Q2 stage.
- KILL RULE: any leg FAIL → the candidate dies at dev; its sealed
  window is NEVER read. (i)+(iii) PASS with (ii) PROVISIONAL →
  PROVISIONAL PASS. All three CLEAN → CLEAN PASS. For FO the legs
  are decided by the shipped arm's own numbers, since the candidate
  IS the shipped arm (see the vacuity fact above).
- P6 worst-fold (descriptive): the scored dev season with the
  largest candidate LL@3.5, reported beside the shipped arm's LL
  for that season.

## Hard rules for this stage

- DEV ONLY. No sealed window is read — not 2026, not any later
  season. For FO this holds doubly: the 2026 window was already
  read once by the identical shipped arm (see the vacuity fact).
- Local commits only, explicit paths, NEVER push.
- Independent verification: a second script with no shared code
  re-derives the verdict numbers from the replay output before the
  verdict is recorded.
- Design seal: no sealed-season row appears in any artefact written
  in this stage (inputs are the zero-sealed rebuilt CSV; outputs are
  dev-only numbers). The contamination scan is run over the Q2
  output dirs before the verdict is recorded.
