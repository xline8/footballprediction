# Q3 dev replays — ledger

- 2026-11-29 21:58 WIB — WATCHDOG RESUMED coordination (heartbeat
  20:58 was 60 min old). Merged state verified intact (62 leagues /
  123 markets, CO-PrimeraA cards x8 line 5.5, run_daily.py compiles,
  no Codex process running). Launchable work found: Q3 dev replays
  (13 SOT inventory leagues; Q1 tracker built+verified 21:32, Q3
  next per registered execution order). Brief written:
  `league/improvement_scratch/Q3/BRIEF.md`. Codex luna launched
  detached; log: `league/improvement_scratch/Q3/codex_q3.log`.
- 2026-11-29 22:04 WIB — Q3 implementation started on build/q3-sot-gap.
  Frozen cohort preregistration is being prepared before any beta fit or
  replay run. Dev-only boundary active.
- 2026-11-29 22:25 WIB — Resumed from frozen preregistration commit 11de9864.
  Read BRIEF.md and LEDGER.md fresh. No sealed-window data was opened.
- 2026-11-29 22:31 WIB — Dev-input audit completed for all 13 leagues.
  Persisted aggregate results exist, but replayable dev inputs/predictions
  are absent for 11 leagues; CH/DK row artifacts are present but remaining
  required gap inputs are incomplete. No beta fit was claimed from aggregates.
- 2026-11-29 22:36 WIB — Independent verification completed: 13 verdicts,
  13 P6 lines, and 13 cohort-summary rows agree; Q3 output scan found no
  sealed-season identifiers. No survivor was listed.
- 2026-11-29 22:37 WIB — Q3 dev replay stage finished as blocked/FAIL for all
  13 candidates because required replay inputs were absent or incomplete.
  No sealed-window data was read. Explicit-path local commit was attempted but
  Git could not create `.git/index.lock`: the `.git` filesystem is read-only.
- 2026-11-29 22:38 WIB — Handoff complete with uncommitted scoped Q3 outputs;
  no push attempted. The existing frozen preregistration commit remains
  11de9864.
- 2026-11-29 23:29 WIB — Q3 dev replay wave resumed from the amended
  seal-filtered `rebuilt_inputs/<LEAGUE>/matches_dev.csv` inputs. No sealed
  file or row was read; baseline replication was required before fitting.
- 2026-11-29 23:31 WIB — AT-2Liga verdict FAIL-blocked: no persisted
  per-match GZ prediction artifact, so exact baseline replication failed;
  no beta fit or sealed read.
- 2026-11-29 23:31 WIB — CH-ChallengeLeague verdict FAIL-blocked: no
  persisted per-match GZ prediction artifact, so exact baseline replication
  failed; no beta fit or sealed read.
- 2026-11-29 23:31 WIB — DK-Superligaen verdict FAIL-blocked: no persisted
  per-match GZ prediction artifact, so exact baseline replication failed;
  no beta fit or sealed read.
- 2026-11-29 23:31 WIB — HU-NBI verdict FAIL: baseline reproduced exactly;
  frozen beta 0.00, pooled-improvement leg failed; no sealed read.
- 2026-11-29 23:31 WIB — IE-PremierDivision verdict FAIL-blocked: no
  persisted per-match GZ prediction artifact; no beta fit or sealed read.
- 2026-11-29 23:31 WIB — IT-SerieB verdict FAIL-blocked: no persisted
  per-match GZ prediction artifact; no beta fit or sealed read.
- 2026-11-29 23:31 WIB — KR-KLeague1 verdict FAIL-blocked: no persisted
  per-match GZ prediction artifact; no beta fit or sealed read.
- 2026-11-29 23:31 WIB — KR-KLeague2 verdict FAIL-blocked: no persisted
  per-match GZ prediction artifact; no beta fit or sealed read.
- 2026-11-29 23:31 WIB — MA-BotolaPro verdict PASS: baseline reproduced
  exactly; beta -0.05 passed all three Gate Zero legs; no sealed read.
- 2026-11-29 23:31 WIB — QA-SecondDivision verdict FAIL-blocked: persisted
  28-row artifact did not cover the rebuilt 36 scored rows; no beta fit or
  sealed read.
- 2026-11-29 23:31 WIB — TH-ThaiLeague verdict FAIL-blocked: no persisted
  per-match GZ prediction artifact; no beta fit or sealed read.
- 2026-11-29 23:31 WIB — VE-PrimeraDivision verdict FAIL-blocked: no
  persisted per-match GZ prediction artifact; no beta fit or sealed read.
- 2026-11-29 23:31 WIB — ZA-PSL verdict FAIL-blocked: no persisted
  per-match GZ prediction artifact; no beta fit or sealed read.
- 2026-11-29 23:32 WIB — Independent second-pass check matched the two
  replicated verdict LLs and the cohort table; 11 leagues remained
  replication-blocked. Output scan found no sealed-season identifiers.
- 2026-11-29 23:32 WIB — Q3 dev replay wave finished: 1 PASS survivor
  (MA-BotolaPro), 1 replicated FAIL (HU-NBI), and 11 FAIL-blocked. No
  sealed-window data was read. No push attempted.
- 2026-11-29 23:36 WIB — MA-BotolaPro sealed read STOP: required persisted baseline predictions, virgin result, and rebuilt sealed input were missing; no scoring script, dev dry-run, or sealed row read.
- 2026-11-29 23:39 WIB — MA-BotolaPro sealed read brief 2 STOP: rebuilt dev input has 164 compact SOT rows but lacks all five fields required by the unmodified shipped engine, so the dry-run has 0 engine-valid rows versus 109 persisted GZ rows (delta -109); configured engine data path is absent, baseline/candidate reproduction was not produced, and no sealed index, payload, or row was read.
- 2026-11-29 23:53 WIB — MA-BotolaPro brief 3 STOP: full-schema dev rebuild passed exact 109-row baseline reproduction (LL 0.693923679499097) and frozen beta -0.05 candidate reproduction (LL 0.6925133411724307, delta 0.0014103383266662606); sealed index-selected extraction then hit has_stats_all != 1 before sealed CSV write or scoring, so no sealed metrics/verdict claimed.
- 2026-11-29 23:55 WIB — MA-BotolaPro sealed read DEFERRED by user ruling: A3 (stats-complete filter per prereg population) runs only after all experiments are finished. Q3-MA state: dev PASS (beta -0.05), sealed window still unread, no sealed number observed.
- 2026-11-29 23:57 WIB — MA-BotolaPro sealed read completed: dev reproduction passed; filter 230 index-selected / 4 excluded / 226 written; single sealed score beta -0.05 gave baseline LL 0.7134110363489309, candidate LL 0.7129713426081365, delta 0.00043969374079433354, calibration breach 1.2335pp vs SE 3.3883pp; verdict PROVISIONAL PASS.
