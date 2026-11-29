# MA-BotolaPro Q3 sealed read

**STOP - sealed read not executed.** The brief 2 hard precondition failed
before any sealed input was extracted or read.

## Dev dry-run precondition

The required rebuilt dev file exists with 164 rows, but its header is the
compact rebuild schema:

`match_id,date,season,home,away,sot_h,sot_a,goals_h,goals_a`

The unmodified shipped SOT engine requires `has_stats_all`,
`total_shots_home`, `total_shots_away`, `ShotsOnTarget_home`, and
`ShotsOnTarget_away`. All five fields are absent. Its loader therefore
accepts zero rows from the rebuilt dev file, so the required full baseline
and candidate walk-forward cannot run. The engine's configured default input
`league/MA-BotolaPro/data/ma_botola_matches.csv` is also absent.

Observed reproduction delta:

- persisted GZ dev predictions: 109 rows;
- engine-valid rows from the required rebuilt dev input: 0;
- row-count delta: -109;
- recomputed baseline LL and per-row probabilities: not produced;
- recomputed candidate LL and beta reproduction: not produced.

The persisted reference values remain baseline LL `0.693923679499097`,
candidate LL `0.6925133411724307`, and candidate improvement
`0.0014103383266662606`, but they do not satisfy the new dry-run
precondition because no walk-forward was recomputed from the required input.

## Sealed contact

No `matches_sealed.csv` was created or read. No warehouse index or sealed
payload was opened. No baseline or candidate sealed scoring was performed,
and no sealed verdict is claimed.
