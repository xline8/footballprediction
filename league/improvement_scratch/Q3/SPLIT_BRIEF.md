# Q3 dev/sealed split extraction brief (documents only)

Coordinator: Jarvis. Implementor: Codex luna. Branch: build/q3-sot-gap.
Local commits only, explicit paths, never push. No match data is opened in
this task; this is a documents-only extraction.

## Why

The seal-filtered rebuild stopped at its own gate: all 13 Q3 preregs were
skipped because the Q3 cohort prereg says only "dev-era" and never lists
seasons. The authoritative split lives in each league's original SOT Gate
Zero preregistration. Extract it, with citations, so the rebuild can run
deterministically.

## Task

Produce league/improvement_scratch/Q3/SPLIT_TABLE.md. For each of the 13
leagues (AT-2Liga, CH-ChallengeLeague, DK-Superligaen, HU-NBI,
IE-PremierDivision, IT-SerieB, KR-KLeague1, KR-KLeague2, MA-BotolaPro,
QA-SecondDivision, TH-ThaiLeague, VE-PrimeraDivision, ZA-PSL):

1. Open league/<LEAGUE>/prereg/PREREG_S_*.md (the SOT preregistration; if
   several exist, use the Gate Zero one and name the file you used).
2. Extract: the dev seasons as an explicit list, and the single sealed
   season. Record a verbatim quote of at most 2 lines supporting each,
   with file path and line numbers.
3. If the SOT prereg references another document for its split (a shared
   protocol or the league config), follow the reference one level and cite
   that document the same way.
4. If the split is not stated explicitly in those documents, mark the
   league UNRESOLVED and give the reason. Never infer a split from another
   market's prereg (goals, corners, cards preregs are not authority for
   SOT), from the warehouse, or from season counts.

## Output format

One table: league | source file | dev seasons | sealed season | status
(RESOLVED / UNRESOLVED + reason). Below it, one short section per league
with the verbatim quotes and line numbers.

## Ledger and stop conditions

Append one line to league/improvement_scratch/Q3/REBUILD_LEDGER.md (WIB)
when the table is written. Read it fresh before editing; verify the edit
landed. Codex quota/limit error: record verbatim in the ledger, commit
what exists, end. Keep tool output small; never print a full git status.
