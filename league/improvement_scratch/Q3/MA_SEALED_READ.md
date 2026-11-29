# MA-BotolaPro Q3 sealed read

**STOP — sealed scoring was not executed.** The full-schema dev rebuild and
hard reproduction precondition passed. The sealed full-schema extraction then
failed its required loader-schema assertion (`has_stats_all != 1`) before a
sealed CSV was written or either arm was scored. No sealed numbers or verdict
are claimed.

## Full-schema dev rebuild

- Source: FotMob warehouse index, Morocco / Botola Pro, `has_stats=True`,
  date window 2024-11-01 through 2025-05-12; payload access was index-filtered.
- Output: `rebuilt_inputs/MA-BotolaPro/matches_dev_full.csv`.
- Rows: 164 total; 55 warm-up rows and 109 scored rows.
- Sealed-season rows selected: 0.
- Schema includes the warehouse fields required by the unmodified loader,
  including `has_stats_all`, `total_shots_home`, `total_shots_away`,
  `ShotsOnTarget_home`, and `ShotsOnTarget_away`, plus all fields read by
  `engine/sot/model.py`.

## Verified dev precondition

The unmodified shipped `league/MA-BotolaPro/engine/sot/` engine reproduced the
persisted GZ dev artifact exactly: scored row set 109/109, every persisted
per-row probability and predicted mean within 1e-9, and pooled line-7.5 LL
`0.693923679499097` within 1e-9.

The frozen candidate also reproduced the persisted dev result: beta `-0.05`,
pooled LL `0.6925133411724307`, improvement
`0.0014103383266662606`, all within 1e-9. Therefore the sealed read was
authorized to proceed, subject to the sealed input schema assertion.

## Sealed contact and stop

The index-selected 2025/2026 rich-era extraction was attempted only after the
dev precondition passed. At least one selected payload built with
`has_stats_all != 1`; the extractor stopped before writing
`matches_sealed_full.csv`, before the sealed walk-forward, and before any
baseline or candidate sealed metric was calculated. No workaround or schema
imputation was applied.
