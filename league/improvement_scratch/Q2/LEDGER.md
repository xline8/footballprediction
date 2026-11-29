# Q2 dev replays — ledger

- 2026-11-30 01:28 WIB — WATCHDOG RESUMED coordination (heartbeat 00:58 was 30 min old, < 45-min threshold, but the 00:58 entry instructed the next watchdog to check LEDGER + process: run-2 worker is DEAD). **Q2 run-2 DIED 01:06:** Codex luna session 01a22879 froze the cohort preregistration (01:04) then stopped before Stage A — its `git commit` failed inside the sandbox (`fatal: Unable to create '.../.git/index.lock': Read-only file system`). No league input or payload opened; no fitting or replay run. Coordinator verified `.git` writable from its own shell (transient/sandbox-scoped failure; same class as the 22:58 Q3 index.lock failure). **Merged state verified intact:** active.yaml parses to 62 leagues / 123 markets, run_daily.py compiles; no Codex process running. **Relaunched SMALLER as run 3:** Stage A only, first 3 leagues (AU/BE/CN), brief `BRIEF_RUN3_STAGEA.md`, with an explicit no-git-commands rule (coordinator commits outputs). Preregistration committed by the coordinator before launch. No QUOTA-WAIT, no PAUSED-BY-USER.


- 2026-11-30 01:04 WIB — Stage B cohort preregistration frozen; Stage A rebuild preparation started. No sealed payloads opened.

- 2026-11-30 01:06 WIB — STOPPED before Stage A: required local commit could not be created. Exact Git error: `fatal: Unable to create '/home/hatch/workspace/footballprediction/.git/index.lock': Read-only file system`. No league input or payload was opened; no fitting or replay was run.

- 2026-11-29 23:58 WIB — WATCHDOG RESUMED coordination (heartbeat
  22:58 was 60 min old). Merged state verified intact (62 leagues /
  123 markets, run_daily.py compiles, no Codex process running).
  Cohort fixed by coordinator census: 10 shipped cards leagues
  without a referee term (8 gate_zero + FO shrink + ID x5; CO and
  AR-PrimeraBNacional x8 out of scope). Brief written:
  `league/improvement_scratch/Q2/BRIEF.md`. Codex luna launched
  detached; log: `league/improvement_scratch/Q2/codex_q2.log`.

- 2026-11-30 00:58 WIB — WATCHDOG RESUMED coordination (heartbeat 23:58 was 60 min old, >= 45-min threshold). **Q2 worker DIED:** Codex luna session 01a22846 (launched 23:58) ran only ~00:07-00:09 WIB, no Codex process running at check, no verdict, no commit, no quota error in log or rollout. Rollout tail: cumulative tokens 320,610 vs model context window 258,400 — the session drowned in its own tool-output dumps (full prereg/verdict texts echoed) and died silently mid-Stage-A probing. No OOM kill in dmesg; VM booted 23:43 WIB, before the launch, so no VM restart killed it. Probe results preserved from the dead session (reuse, do not re-run): warehouse index rows AU 864, BE 1712, CN 1442, FI 1017, KR 1360, NO 1417, SE 1440, FO 810; DK-1Division and ID-SuperLeague ZERO warehouse matches. Merged state verified intact (62 leagues / 123 markets, run_daily.py compiles, K-CO join c6ecf8fc ancestor of HEAD). **Q2 RELAUNCHED 00:58 on a fresh Codex luna session** (new log codex_q2_run2.log) with token-economy rules added to the brief prompt: no full-file/output dumps, <=60-line slices, one league at a time, commit per league, stop cleanly with a ledger note if context grows large. No QUOTA-WAIT, no PAUSED-BY-USER.
