# FI-Veikkausliiga rebuilt input manifest

Status: built (coordinator-implemented; AU/BE/CN pattern, Codex runs 1-5 failed)
Source authority: PREREG_COHORT.md (dev 2022-2025, warmup 2021);
  split cross-checked against league/FI-Veikkausliiga/engine/cards/results_dev.json
  (dev_rows_loaded 840, scored 678).
Payload access: index-selected rows only; sealed-row assertion passed (0).
Sealed season 2026 never opened (177 index rows untouched).
Dropped score-only rows (yellow absent, harness parity): none.

| Season | Warehouse index rows before filter | Rows written |
|---|---:|---:|
| 2021 | 162 | 162 |
| 2022 | 167 | 167 |
| 2023 | 167 | 167 |
| 2024 | 167 | 167 |
| 2025 | 177 | 177 |
| 2026 | 177 | 0 |

Dev rows written: 840 (warmup 162, scored 678)
Prereg count cross-check: expected dev_rows_loaded 840, observed 840 — match
Named referee on 36/840 dev rows (all in 2025; 2021-2024 carry none)
SHA-256 (matches_dev_full.csv): `4c2bd5ae57db3e6267c713dba8a3d433b7e5e6363fa5189356d67d41a0e940a1`
Sealed-season rows in output: 0 (asserted in code before payload access)

Inputs only. No k fit, replay, or verdict was run.
