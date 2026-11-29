# Q3 input rebuild brief (seal-filtered, dev seasons only)

Approved by the user 2026-11-29 23:12 WIB ("gas rebuild"). Coordinator: Jarvis.
Implementor: Codex luna. Branch: build/q3-sot-gap. Local commits only,
explicit paths, never push.

## Mission

The Q3 dev wave failed 13/13 at the replay-input gate: the stored dev match
inputs are missing (11 leagues aggregate-only, CH/DK incomplete, MA/QA no raw
matches). The raw dev data exists in the FotMob warehouse as per-match JSONs.
Rebuild the dev replay inputs for the 13 frozen Q3 leagues from the warehouse,
filtered so that no sealed-season data is read or written at any point.

This stage builds INPUTS ONLY. No beta fit, no replay, no verdict in this
stage. The coordinator verifies the manifests before any replay is authorized.

## The 13 leagues

AT-2Liga, CH-ChallengeLeague, DK-Superligaen, HU-NBI, IE-PremierDivision,
IT-SerieB, KR-KLeague1, KR-KLeague2, MA-BotolaPro, QA-SecondDivision,
TH-ThaiLeague, VE-PrimeraDivision, ZA-PSL.

Each league folder under league/improvement_scratch/Q3/<LEAGUE>/ holds its
frozen PREREG.md (commit 11de9864). The prereg is the only authority for that
league's dev seasons and sealed window. Read it first, per league.

## Hard seal rules

1. The season filter is applied at the warehouse INDEX level, using the index
   season field, before any match JSON is opened. A match file whose season is
   the league's sealed season (or later) is never opened.
2. If a league's prereg does not state its dev/sealed split unambiguously,
   skip that league and record the ambiguity in the ledger. Never guess a
   split.
3. Every output carries an assertion, enforced in code: sealed-season row
   count equals 0. If the assertion fails, the build stops loudly for that
   league and the failure is recorded. Partial output for a failed league is
   deleted, not kept.
4. Record in each league manifest: rows per season written, the index row
   count per dev season before filtering, and the SHA-256 of the output file.

## Output

Per league: league/improvement_scratch/Q3/rebuilt_inputs/<LEAGUE>/
- matches_dev.csv with the replay input schema the frozen prereg expects
  (match_id, date, season, home, away, sot_h, sot_a, goals_h, goals_a, plus
  any further fields the prereg's replay spec names).
- MANIFEST.md with the counts and hash from rule 4.

One cohort file: league/improvement_scratch/Q3/rebuilt_inputs/MANIFEST_ALL.md
summarizing all 13 leagues: built / skipped-ambiguous / absent-in-warehouse,
rows per league, zero-sealed assertion result per league.

## Ledger

league/improvement_scratch/Q3/REBUILD_LEDGER.md: one line per stage
transition and per league completion, WIB timestamps. Read the file fresh
from disk before editing it; a previous run died on a stale-lines patch
failure. Verify each edit landed.

## Stop conditions

- Codex quota/limit error: record it verbatim in the ledger, commit what
  exists, end.
- Warehouse lacks dev-season JSONs for a league: record absent, move on.
- Keep tool output small. Never print a full git status; use short summaries.
