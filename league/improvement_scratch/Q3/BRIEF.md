# Q3 — SOT supremacy interaction (SOT-GAP): dev replays

Coordinator brief for Codex luna. Launched by the improvement-program
watchdog 2026-11-29 21:58 WIB (heartbeat 20:58 was 60 min old).
Charter: `league/IMPROVEMENT_PROGRAM.md`. Registration:
`league/IMPROVEMENT_STATUS.md`, section "Pattern candidates", Q3.
Evidence: pooled walk-forward on warehouse history (team rates from
prior matches only, >=8 prior per team; 79,561 matches): the SOT total
residual vs the additive expectation rises monotonically with the
pre-match strength gap (goal-difference rate): balanced tercile +0.006
SD, middle +0.028 SD, lopsided +0.079 SD (about +0.24 SOT per match).
Corners show nothing — scope is SOT only.

## Coordinator ruling on cohort (read this first)

The registration says "arm = shipped SOT model" and "survivors proceed
to Lane 1 unread windows from the SOT inventory (13)". The 13 SOT
inventory leagues are dev-fail candidates — none of them has a shipped
SOT market in the runner (verified 2026-11-29: zero overlap with the
33 shipped SOT leagues). The only coherent reading: the dev-replay
cohort IS the 13 SOT inventory leagues, and "shipped SOT model" means
each league's SOT model of record — the SOT engine as built in its
original dev build (its Gate Zero arm), reproduced exactly first.
The comparison baseline in every leg is that unmodified arm.

## Cohort (13)

S-AT2 (AT-2Liga), S-CH (CH-ChallengeLeague), S-DK (DK-Superligaen),
S-HU-NBI (HU-NBI), S-IE (IE-PremierDivision), S-ITB (IT-SerieB),
S-KR (KR-KLeague1), S-KR2 (KR-KLeague2), S-MA (MA-BotolaPro),
S-QASD (QA-SecondDivision), S-TH (TH-ThaiLeague), S-VE
(VE-PrimeraDivision), S-ZA (ZA-PSL). Sealed windows are named in
`league/IMPROVEMENT_LANE1_INVENTORY.md` §SOT. Every league has a
`league/<LEAGUE>/engine/sot` directory with its dev build.

## Method (frozen in each league's prereg BEFORE any fitting)

- Arm: the league's SOT model of record with lambda_total multiplied
  by (1 + beta * gap_z).
- gap_z: standardized pre-match strength gap measured by
  goal-difference rate — team rates computed from prior matches only,
  >=8 prior matches per team, exactly the construction of the evidence
  scan. Standardization constants fitted on DEV ONLY.
- beta: fitted on DEV ONLY, by log-loss grid search over a
  pre-declared grid (declare the grid in the prereg; no peeking at
  sealed data, no retuning after the verdict). The factor
  (1 + beta * gap_z) must stay positive on every dev match; declare
  the clipping rule in the prereg if one is needed.
- Tooling: `league/gate_lib/` (reproduce the unmodified arm's dev LL
  first — replication gate: reproduce exactly before the Q3 arm is
  judged, same standard as P3), P2 design seal
  (`league/design_seal/` — zero sealed-season rows in any
  EDA/reliability artefact the replay touches), P6 worst-fold
  reporting (`league/worst_fold/`) in every verdict.

## Gate Zero legs (per league, dev replay)

(i) pooled dev LL of the Q3 arm improves vs the unmodified arm;
(ii) no dev season worse by >0.002;
(iii) sign across dev seasons.
KILL RULE: any leg fails -> that league's candidate dies at dev,
its sealed window is NEVER read. A different beta is a NEW candidate
with a new preregistration, never a retune.

## Hard rules for this stage

- DEV ONLY. Do NOT read any sealed window in this stage — not the
  named window, not the season after dev. Survivors are LISTED for
  the coordinator; their single sealed reads are a separate,
  coordinator-approved step. Touching a sealed window now burns it
  and voids the candidate.
- Fresh prereg per league, committed on the build branch BEFORE any
  beta fitting or replay computation for that league.
- Local commits only, explicit paths, NEVER push.
- Work on branch `build/q3-sot-gap` (create it from current HEAD).
- Do not touch production top-5, the runner, cron, or morning
  reports. Do not modify `league/IMPROVEMENT_STATUS.md` except
  through the coordinator — report results in your own files.

## Deliverables (under `league/improvement_scratch/Q3/`)

- `PREREG_COHORT.md`: cohort definition, gap construction, beta grid,
  legs, kill rule — committed before any league work.
- Per league `<LEAGUE>/PREREG.md` + `<LEAGUE>/VERDICT.md` (dev
  numbers: unmodified arm reproduced LL, Q3 arm LL pooled + per
  season, sign table, worst-fold legs, PASS/FAIL per leg, verdict).
- `COHORT_SUMMARY.md`: per-league table + the survivor list (if any)
  for the coordinator's sealed-read step.
- `LEDGER.md`: append a line per stage transition with WIB time
  (start, each league verdict, finish). Keep it current — the
  hourly watchdog reads it to tell live work from dead work.
- Commit per league (or per small batch) on `build/q3-sot-gap`.

## Verify before you report done

- Re-run the cohort summary numbers from the per-league verdict
  files independently (a second pass, not a re-read of your own
  output) and note any mismatch.
- Confirm no sealed-season data appears in any artefact you wrote
  (run the design-seal contamination scan over your output dirs).
- If Codex returns a quota/limit error, STOP, record it verbatim in
  `LEDGER.md`, commit what exists, and end — do not retry in a loop.
