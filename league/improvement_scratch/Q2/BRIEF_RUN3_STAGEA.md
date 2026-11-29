# Q2 run 3 — Stage A ONLY, first 3 leagues (coordinator brief, small relaunch)

Coordinator brief for Codex luna. Launched by the improvement-program
watchdog 2026-11-30 01:28 WIB. Charter: `league/IMPROVEMENT_PROGRAM.md`.
Registration: `league/IMPROVEMENT_STATUS.md`, section "Pattern candidates", Q2.
Full method: `league/improvement_scratch/Q2/BRIEF.md` (read its Stage A
section in full) and `league/improvement_scratch/Q2/PREREG_COHORT.md`
(already frozen 01:04 WIB, committed by the coordinator before this launch).

## Why this is a small run

Two previous sessions on the full brief died:

- Run 1 (23:58, session 01a22846): died silently ~00:09 WIB, cumulative
  tokens 320,610 vs the 258,400 context window — drowned in its own
  full-file/output dumps. No verdict, no commit.
- Run 2 (00:58, session 01a22879): froze the cohort preregistration
  (01:04) then STOPPED at 01:06 before Stage A, because its required
  `git commit` failed inside the sandbox:
  `fatal: Unable to create '.../.git/index.lock': Read-only file system`.
  No league input or payload was opened; no fitting or replay was run.

This run is therefore SMALLER by design: Stage A only, 3 leagues only.
Do NOT attempt Stage B, any k fit, any replay, or any verdict here.

## Scope: 3 leagues only

AU-ALeague, BE-FirstDivisionA, CN-SuperLeague — in that order, one at a
time. Dev seasons and primary lines are in PREREG_COHORT.md. Warehouse
index rows (reuse, do not re-probe): AU 864, BE 1712, CN 1442.
Stop cleanly after the third league's manifest is written. Do NOT start
a fourth league. Do NOT touch DK/ID/FI/KR/NO/SE/FO in this run.

## Work: Stage A seal-filtered dev-input rebuild

Follow BRIEF.md Stage A exactly, using the user-approved (2026-11-29
23:12 WIB) seal-filtered procedure from
`league/improvement_scratch/Q3/REBUILD_BRIEF.md`:

1. Season filter at the warehouse INDEX level, using the index season
   field, before any match JSON is opened. A match file whose season
   is the league's sealed season (or later) is never opened.
2. If a league's prereg does not state its dev/sealed split
   unambiguously, skip that league and record the ambiguity in the
   ledger. Never guess a split.
3. Every output carries an assertion, enforced in code:
   sealed-season row count equals 0. If it fails, stop loudly for
   that league, delete partial output, record the failure.
4. Record in each league manifest: rows per season written, the index
   row count, the SHA-256 of the output, and the sealed-row assertion
   result. Write a cohort manifest for these 3 leagues.
5. This stage builds INPUTS ONLY. No k fit, no replay, no verdict.

Deliverables (under `league/improvement_scratch/Q2/`):
`rebuilt_inputs/<LEAGUE>/` + per-league `MANIFEST.md` + cohort manifest.
Append one LEDGER.md line per league completed (WIB time, rows, SHA-256,
assertion result). Keep LEDGER.md current — the hourly watchdog reads it.

## Hard rules for this run

- DEV ONLY. Do NOT read any sealed window — not the named window, not
  the season after dev.
- **DO NOT RUN ANY GIT COMMAND.** `git commit` fails inside your
  sandbox with the index.lock read-only error above, and that failure
  killed run 2. Write files, verify them, stop. The coordinator
  commits your outputs.
- TOKEN ECONOMY IS MANDATORY: never print a full file or a full command
  output; read files in 60-line slices or less; summarize each tool
  result in 5 lines or less; do not re-dump prereg/brief texts you
  already read. Work ONE league at a time.
- If your context grows large, record progress in LEDGER.md and stop
  cleanly instead of dying mid-work.
- Do not touch production top-5, the runner, cron, morning reports, or
  `league/IMPROVEMENT_STATUS.md` (coordinator-owned).
- If Codex returns a quota/limit error, STOP, record it verbatim in
  LEDGER.md, and end — do not retry in a loop.
- Confirm no sealed-season data appears in any artefact you wrote (run
  the design-seal contamination scan over your output dirs) before you
  report done.
