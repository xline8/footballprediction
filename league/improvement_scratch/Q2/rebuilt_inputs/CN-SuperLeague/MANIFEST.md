# CN-SuperLeague rebuilt input manifest

Status: built (coordinator-implemented; AU/BE pattern, Codex runs 1-5 failed)
Source authority: PREREG_COHORT.md (dev 2024-2025, warmup 2023);
  split cross-checked against league/CN-SuperLeague/engine/cards/results_dev.json
  (dev_rows_loaded 720, scored 480).
Payload access: index-selected rows only; sealed-row assertion passed (0).
Sealed season 2026 never opened (240 index rows untouched).
Excluded eras 2021/2022 never opened (482 index rows untouched).
Dropped score-only rows (yellow absent, harness parity): none.

| Season | Warehouse index rows before filter | Rows written |
|---|---:|---:|
| 2021 | 176 | 0 |
| 2022 | 306 | 0 |
| 2023 | 240 | 240 |
| 2024 | 240 | 240 |
| 2025 | 240 | 240 |
| 2026 | 240 | 0 |

Dev rows written: 720 (warmup 240, scored 480)
Prereg count cross-check: expected dev_rows_loaded 720, observed 720 — match
Named referee on 609/720 dev rows
SHA-256 (matches_dev_full.csv): `bac3072af103c4db089f2a72ab6b5ba6364c5778f3377e63d23ceca9551da4bf`
Sealed-season rows in output: 0 (asserted in code before payload access)

Inputs only. No k fit, replay, or verdict was run.
