# SE-Superettan rebuilt input manifest

Status: built (coordinator-implemented; AU/BE/CN/FI/KR/NO pattern, Codex runs 1-5 failed)
Source authority: PREREG_COHORT.md (dev 2022-2025, warmup 2021);
  split cross-checked against league/SE-Superettan/engine/cards/results_dev.json
  (dev_rows_loaded 1200, scored 960).
Payload access: index-selected rows only; sealed-row assertion passed (0).
Sealed season 2026 (240 index rows) never opened.
Per-row extraction: the SE builder's own main() row block (build_data.py) —
  the exact code the shipped se2_matches.csv was built with (STAT_KEYS /
  flat_stats / _num imported from the builder).
Dropped score-only rows (yellow absent, harness parity): none.
Unfinished payloads skipped: none.

| Season | Warehouse index rows before filter | Rows written |
|---|---:|---:|
| 2021 | 240 | 240 |
| 2022 | 240 | 240 |
| 2023 | 240 | 240 |
| 2024 | 240 | 240 |
| 2025 | 240 | 240 |
| 2026 | 240 | 0 |

Dev rows written: 1200 (warmup 240, scored 960)
Prereg count cross-check: expected dev_rows_loaded 1200, observed 1200 — match
Named referee on 0/1200 dev rows — referee names are EMPTY in
  every payload of this league (builder docstring, original prereg,
  results_dev.json referee_coverage 0.0 in all seasons); the Q2 referee
  factor is therefore 1.0 on every dev row at every k (Stage B measures it).
SHA-256 (matches_dev_full.csv): `c0fa71873556e139aa1f8f38107aabf5dc4793e4c44770920bbee01ca0aa4aee`
Field-identical mismatches against se2_matches.csv: 0 (independent verification passed)
Sealed-season rows in output: 0 (asserted in code before payload access)

Inputs only. No k fit, replay, or verdict was run.
