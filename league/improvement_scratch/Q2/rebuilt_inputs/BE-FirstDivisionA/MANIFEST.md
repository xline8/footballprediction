# BE-FirstDivisionA rebuilt input manifest

Status: built (coordinator-implemented; AU pattern, Codex runs 1-5 failed)
Source authority: PREREG_COHORT.md (dev 2022/2023-2024/2025, warmup 2021/2022);
  split cross-checked against league/BE-FirstDivisionA/engine/cards/results_dev.json
  (dev_rows_loaded 1284, scored 955).
Payload access: index-selected rows only; sealed-row assertion passed (0).
Sealed seasons 2025/2026 + 2026/2027 never opened (426 index rows untouched).
Dropped score-only rows (yellow absent, harness parity): 3604331 (2021/2022), 4449361 (2023/2024).

| Season | Warehouse index rows before filter | Rows written |
|---|---:|---:|
| 2021/2022 | 330 | 329 |
| 2022/2023 | 330 | 330 |
| 2023/2024 | 313 | 312 |
| 2024/2025 | 313 | 313 |
| 2025/2026 | 313 | 0 |
| 2026/2027 | 113 | 0 |

Dev rows written: 1284 (warmup 329, scored 955)
Prereg count cross-check: expected dev_rows_loaded 1284, observed 1284 — match
Named referee on 1069/1284 dev rows
SHA-256 (matches_dev_full.csv): `8804adc56a69db0ba7ae8b351a8cb2f142e54b1da5df5706a0bb405c6b92d8ef`
Sealed-season rows in output: 0 (asserted in code before payload access)

Inputs only. No k fit, replay, or verdict was run.
