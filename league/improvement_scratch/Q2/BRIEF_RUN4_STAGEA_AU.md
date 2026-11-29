# Q2 run 4 — Stage A ONLY, AU-ALeague ONLY (coordinator brief, minimal relaunch)

Coordinator brief for Codex luna. Launched by the improvement-program
watchdog 2026-11-30 ~02:00 WIB. Charter: `league/IMPROVEMENT_PROGRAM.md`.
Registration: `league/IMPROVEMENT_STATUS.md`, section "Pattern candidates", Q2.

## Why this run is minimal

Three sessions died in a row:

- Run 1 (23:58): died silently ~00:09, cumulative tokens 320,610 vs the
  258,400 context window — drowned in its own full-file/output dumps.
- Run 2 (00:58): froze the cohort preregistration (01:04) then STOPPED
  at 01:06 before Stage A — its required `git commit` failed inside the
  sandbox (`fatal: Unable to create '.../.git/index.lock': Read-only
  file system`).
- Run 3 (01:28, Stage A only, AU/BE/CN): DIED ~01:36, 8 minutes in,
  mid-file-write. No quota error, no completion marker, no output
  files. Its log shows it drifted into writing a full online-model /
  replay script — Stage B work — during a Stage A run, echoing the
  whole script inline. That drift is the suspected killer.

This run is therefore ONE league, Stage A only, and it contains NO
model code, NO replay code, NO fitting, NO verdict.

## Scope: AU-ALeague only

Dev seasons and primary line are in
`league/improvement_scratch/Q2/PREREG_COHORT.md` (AU section only —
read that section, not the whole cohort file unless needed).
Warehouse index rows for AU: 864 (reuse, do not re-probe).
Stop cleanly after AU's manifest is written. Do NOT start BE, CN, or
any other league in this run.

## Work: Stage A seal-filtered dev-input rebuild, AU only

Follow BRIEF.md Stage A exactly, using the user-approved (2026-11-29
23:12 WIB) seal-filtered procedure from
`league/improvement_scratch/Q3/REBUILD_BRIEF.md`. Read those two
documents in 60-line slices; do not re-dump their full text.

1. Season filter at the warehouse INDEX level, using the index season
   field, before any match JSON is opened. A match file whose season
   is AU's sealed season (or later) is never opened.
2. If AU's prereg does not state its dev/sealed split unambiguously,
   stop and record the ambiguity in the ledger. Never guess a split.
3. Write ONE small extraction script (read index rows -> copy dev-season
   match fields to CSV). That script is the ONLY code in this run.
   Do NOT write any model, replay, fitting, or referee-term code.
4. Every output carries an assertion, enforced in code:
   sealed-season row count equals 0. If it fails, stop loudly,
   delete partial output, record the failure.
5. Record in the AU manifest: rows per season written, the index row
   count, the SHA-256 of the output, and the sealed-row assertion
   result.

Deliverables (under `league/improvement_scratch/Q2/`):
`rebuilt_inputs/AU-ALeague/` + `rebuilt_inputs/AU-ALeague/MANIFEST.md`.
Append one LEDGER.md line when AU is done (WIB time, rows, SHA-256,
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
  result in 5 lines or less; write code in small chunks, never echo a
  whole script in one tool call. Work on AU only.
- If your context grows large, record progress in LEDGER.md and stop
  cleanly instead of dying mid-work.
- Do not touch production top-5, the runner, cron, morning reports, or
  `league/IMPROVEMENT_STATUS.md` (coordinator-owned).
- If Codex returns a quota/limit error, STOP, record it verbatim in
  LEDGER.md, and end — do not retry in a loop.
- Confirm no sealed-season data appears in any artefact you wrote (run
  the design-seal contamination scan over your output dir) before you
  report done.
