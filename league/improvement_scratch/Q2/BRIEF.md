# Q2 — Referee term for cards markets shipped without one: dev replays

Coordinator brief for Codex luna. Launched by the improvement-program
watchdog 2026-11-29 23:58 WIB (heartbeat 22:58 was 60 min old).
Charter: `league/IMPROVEMENT_PROGRAM.md`. Registration:
`league/IMPROVEMENT_STATUS.md`, section "Pattern candidates", Q2.
Evidence: warehouse split-half across 49 leagues, 55,337 matches with
named referee + yellow cards: referee card rate persists (split-half
r = 0.42; 837 referees with >=5 matches in both halves); referees
>=0.5 cards above their league mean in half 1 ran +0.22 cards/match
vs league mean in half 2; referees >=0.5 below ran -0.22. Live cards
is the runner's worst market (calibration -7.5pp, n=88).

## Coordinator ruling on cohort (read this first)

The registration scopes Q2 to "live cards markets whose shipped arm
has NO referee term". Census verified by the coordinator 2026-11-29
23:58 WIB from `league/runner/active.yaml` (62 leagues / 123
markets) plus each cards engine's `model.py`:

- 12 shipped cards leagues. Arms: gate_zero x8, x8 x2, shrink x1,
  x5 x1.
- The shared cards template applies its referee multiplier ONLY when
  `arm == "x8"` (`model.py` line 78: `if arm == "x8" and not reason`,
  multiplier 1.0 otherwise). FO-PremierLeague (shrink) `model.py`
  contains no referee code at all. ID-SuperLeague (x5) gates its
  multiplier on `arm == "x8"`, so the shipped x5 arm runs at 1.0.
- **Cohort (10):** AU-ALeague (gate_zero, line 3.5),
  BE-FirstDivisionA (gate_zero, 3.5), CN-SuperLeague (gate_zero, 3.5),
  DK-1Division (gate_zero, 3.5), FI-Veikkausliiga (gate_zero, 3.5),
  KR-KLeague1 (gate_zero, 3.5), NO-Eliteserien (gate_zero, 2.5),
  SE-Superettan (gate_zero, 3.5), FO-PremierLeague (shrink, 3.5),
  ID-SuperLeague (x5, 4.5).
- **Out of scope (referee term already active):** CO-PrimeraA (x8,
  line 5.5), AR-PrimeraBNacional (x8, 4.5). Do not touch them.

## Coordinator ruling on the sealed step

Survivors are LISTED for the coordinator; their single sealed reads
are a separate, coordinator-approved step. A shipped league's original
sealed window was read at build time and is burned for a clean verdict,
so a survivor's sealed read needs a NEW window (next completed season)
or an unread window the coordinator finds in the cards inventory —
the dev stage does NOT decide this. **Do NOT read any sealed window
in this stage** — not the named window, not the season after dev.
Touching a sealed window now burns it and voids the candidate.

## Method (frozen in each league's prereg BEFORE any fitting)

- Arm: the league's shipped cards model (unmodified code, shipped
  arm as in active.yaml) with both home and away expected yellows
  (eh, ea) multiplied by one referee factor per match. The factor is
  applied EXTERNALLY in the replay script to the shipped arm's
  lambdas; do NOT flip the arm to x8 and do NOT edit the shipped
  model code.
- Referee rate: for each match, the named referee's mean TOTAL
  yellows (home + away) per match over that referee's prior matches
  in the league's dev history only, kickoff strictly earlier than
  the match; same-date rows do not update one another. A referee
  with no prior matches gets factor 1.0 automatically.
- Shrinkage (fitted on DEV ONLY): rate_shrunk =
  (n_ref * rate_ref + k * league_mean) / (n_ref + k), where
  league_mean is the dev mean of total yellows per match across
  scored dev rows. k is fitted on dev only by pooled primary-line
  log-loss over the pre-declared grid in the cohort prereg (declare
  the grid there; no peeking, no retuning after the verdict).
- Factor = rate_shrunk / league_mean, clipped to [0.90, 1.10].
  The +/-10% cap is the wave-1 lesson carried in (X8's binding
  failure mode was calibration under level drift).
- Tooling: `league/gate_lib/` (reproduce the unmodified arm's dev LL
  first — replication gate: reproduce exactly before the Q2 arm is
  judged, same standard as P3/Q3), P2 design seal
  (`league/design_seal/` — zero sealed-season rows in any
  EDA/reliability artefact the replay touches), P6 worst-fold
  reporting (`league/worst_fold/`) in every verdict.

## Gate Zero legs (per league, dev replay)

Legs mirror the league's ORIGINAL cards preregistration
(`league/<LEAGUE>/prereg/PREREG_K_<CODE>.md` — read it per league;
it is the only authority for that league's dev seasons, sealed
window, primary line, baselines and calibration band):
(i) dev LL at the primary line <= shipped arm AND <= baselines;
(ii) calibration within the original band;
(iii) sign across dev seasons.
KILL RULE: any leg fails -> that league's candidate dies at dev,
its sealed window is NEVER read. A different k is a NEW candidate
with a new preregistration, never a retune.

## Stage A — dev-input rebuild (expect the Q3 wall)

Q3 hit the same wall: persisted dev match/prediction inputs are
absent or incomplete for most leagues (only aggregates persisted).
The raw dev data exists in the FotMob warehouse as per-match JSONs.
Rebuild the dev replay inputs for the 10 cohort leagues from the
warehouse, using the user-approved (2026-11-29 23:12 WIB, "gas
rebuild") seal-filtered procedure — the same hard rules as
`league/improvement_scratch/Q3/REBUILD_BRIEF.md`:

1. The season filter is applied at the warehouse INDEX level, using
   the index season field, before any match JSON is opened. A match
   file whose season is the league's sealed season (or later) is
   never opened.
2. If a league's prereg does not state its dev/sealed split
   unambiguously, skip that league and record the ambiguity in the
   ledger. Never guess a split.
3. Every output carries an assertion, enforced in code:
   sealed-season row count equals 0. If the assertion fails, the
   build stops loudly for that league and the failure is recorded.
   Partial output for a failed league is deleted, not kept.
4. Record in each league manifest: rows per season written, the
   index row count, the SHA-256 of the output, and the sealed-row
   assertion result. Write a cohort manifest.
5. This stage builds INPUTS ONLY. No k fit, no replay, no verdict
   in this stage.

## Stage B — prereg + replays (only after Stage A validates)

- Validate Stage A first: every CSV schema, manifest dev counts vs
  the prereg, SHA-256 values, and zero-sealed assertions. Any league
  failing validation is skipped and recorded; the rest proceed.
- Fresh prereg per league (`<LEAGUE>/PREREG.md`, cohort prereg
  `PREREG_COHORT.md` first), committed on the build branch BEFORE
  any k fitting or replay computation for that league. The cohort
  prereg freezes: the k grid, the referee-rate construction, the
  factor clip, and the legs.
- Replication gate per league: re-run the UNMODIFIED shipped arm on
  the rebuilt dev input and reproduce the persisted dev result
  (results_dev.json / results_dev.csv in the league's engine/cards
  dir) before the Q2 arm is judged. If persisted per-match
  predictions are absent, reproduce the persisted aggregate dev LL
  from the unmodified engine on identical rows; if row coverage
  differs from the persisted artefact, record the delta and mark the
  league FAIL-blocked at the replication gate (Q3 precedent) — do
  NOT claim a verdict from mismatched coverage.
- Then fit k on dev only, run the Gate Zero legs, write the verdict.

## Hard rules for this run

- DEV ONLY. Do NOT read any sealed window in this stage — not the
  named window, not the season after dev.
- Fresh prereg per league, committed on the build branch BEFORE any
  k fitting or replay computation for that league.
- Local commits only, explicit paths, NEVER push.
- Work on branch `build/q2-referee` (create it from current HEAD).
- Do not touch production top-5, the runner, cron, or morning
  reports. Do not modify `league/IMPROVEMENT_STATUS.md` except
  through the coordinator — report results in your own files.
- Keep tool output small; never print a full git status.

## Deliverables (under `league/improvement_scratch/Q2/`)

- `PREREG_COHORT.md`: cohort definition, referee-rate construction,
  k grid, factor clip, legs, kill rule — committed before any league
  work.
- `rebuilt_inputs/<LEAGUE>/` + per-league `MANIFEST.md` + cohort
  manifest (Stage A).
- Per league `<LEAGUE>/PREREG.md` + `<LEAGUE>/VERDICT.md` (dev
  numbers: unmodified arm reproduced LL, Q2 arm LL pooled + per
  season, sign table, worst-fold legs, PASS/FAIL per leg, verdict).
- `COHORT_SUMMARY.md`: per-league table + the survivor list (if any)
  for the coordinator's sealed-read step.
- `LEDGER.md`: append a line per stage transition with WIB time
  (start, each league verdict, finish). Keep it current — the
  hourly watchdog reads it to tell live work from dead work.
- Commit per league (or per small batch) on `build/q2-referee`.

## Verify before you report done

- Re-run the cohort summary numbers from the per-league verdict
  files independently (a second pass, not a re-read of your own
  output) and note any mismatch.
- Confirm no sealed-season data appears in any artefact you wrote
  (run the design-seal contamination scan over your output dirs).
- If Codex returns a quota/limit error, STOP, record it verbatim in
  `LEDGER.md`, commit what exists, and end — do not retry in a loop.
