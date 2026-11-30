# NO-Eliteserien rebuilt input manifest

Status: built (coordinator-implemented; AU/BE/CN/FI/KR pattern, Codex runs 1-5 failed)
Source authority: PREREG_COHORT.md (dev 2022-2024, warmup 2021);
  split cross-checked against league/NO-Eliteserien/engine/cards/results_dev.json
  (dev_rows_loaded 960, scored 720).
Payload access: index-selected rows only; sealed-row assertion passed (0).
Sealed seasons 2025 (240 index rows) and 2026 (217 index rows) never opened.
Per-row extraction: the NO builder's own parse_match (build_data.py) —
  the exact function the shipped no_matches.csv was built with.
Dropped score-only rows (yellow absent, harness parity): none.

| Season | Warehouse index rows before filter | Rows written |
|---|---:|---:|
| 2021 | 240 | 240 |
| 2022 | 240 | 240 |
| 2023 | 240 | 240 |
| 2024 | 240 | 240 |
| 2025 | 240 | 0 |
| 2026 | 217 | 0 |

Dev rows written: 960 (warmup 240, scored 720)
Prereg count cross-check: expected dev_rows_loaded 960, observed 960 — match
Named referee on 903/960 dev rows (2021: 183, 2022-2024: 240 each)
SHA-256 (matches_dev_full.csv): `4dc45a3880658544a135ec00afbc04901dbcebe6a34de1d0e07b2d96174b9529`
Field-identical mismatches against no_matches.csv: 0 (independent verification passed)
Sealed-season rows in output: 0 (asserted in code before payload access)

Inputs only. No k fit, replay, or verdict was run.
