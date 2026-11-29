# AU-ALeague rebuilt input manifest

Status: built (coordinator-implemented escalation; Codex runs 1-5 failed)
Source authority: PREREG_COHORT.md (dev 2022/2023-2024/2025, warmup 2021/2022);
  split cross-checked against league/AU-ALeague/engine/cards/results_dev.json
  (dev_rows_loaded 671, scored 508).
Payload access: index-selected rows only; sealed-row assertion passed (0).
Sealed seasons 2025/2026 + 2026/2027 never opened (193 index rows untouched).

| Season | Warehouse index rows before filter | Rows written |
|---|---:|---:|
| 2021/2022 | 163 | 163 |
| 2022/2023 | 163 | 163 |
| 2023/2024 | 169 | 169 |
| 2024/2025 | 176 | 176 |
| 2025/2026 | 163 | 0 |
| 2026/2027 | 30 | 0 |

Dev rows written: 671 (warmup 163, scored 508)
Prereg count cross-check: expected dev_rows_loaded 671, observed 671 — match
Named referee on 612/671 dev rows
SHA-256 (matches_dev_full.csv): `934d4cc39b45a85ac1922fc9645896b1d19086e3bea788d6d62423ecbf7e5c86`
Sealed-season rows in output: 0 (asserted in code before payload access)

Inputs only. No k fit, replay, or verdict was run.
