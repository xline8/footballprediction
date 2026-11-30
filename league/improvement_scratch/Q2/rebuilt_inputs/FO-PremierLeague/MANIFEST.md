# FO-PremierLeague rebuilt input manifest

Status: built (coordinator-implemented; AU/BE/CN/FI/KR/NO/SE pattern, Codex runs 1-5 failed)
Source authority: PREREG_COHORT.md (dev 2022-2025, warmup 2021);
  split cross-checked against league/FO-PremierLeague/engine/cards/results_dev.json
  (loaded_rows 674, scored 539).
Payload access: index-selected rows only; sealed-row assertion passed (0).
Sealed season 2026 (135 index rows) never opened.
Per-row extraction: the FO builder's own main() row block (build_data.py) —
  event-derived unified yellows, time-45 Half event for HT goals,
  awarded-match rule (3822183 excluded, harness parity).
Seal-driven deviation (recorded): canonical team names voted over the
  selected dev rows only, NOT over all 810 index rows as the builder
  does — voting over all rows would require opening sealed 2026
  payloads. Independent verification arbitrates (field-identical
  check vs the shipped CSV).
Extra column: 'referee' (infoBox.Referee.text) appended after the 21
  shipped fields — the shipped CSV carries no referee field; the Q2
  referee factor needs it. Verified separately from the 21 fields.
Excluded (awarded) row dropped, harness parity: 3822183 (2022).

| Season | Warehouse index rows before filter | Rows written |
|---|---:|---:|
| 2021 | 135 | 135 |
| 2022 | 135 | 134 |
| 2023 | 135 | 135 |
| 2024 | 135 | 135 |
| 2025 | 135 | 135 |
| 2026 | 135 | 0 |

Dev rows written: 674 (warmup 135, scored 539)
Prereg count cross-check: expected loaded_rows 674, observed 674 — match
Named referee on 0/674 dev rows — the original cards prereg
  records referee text empty in 810/810 payloads; the Q2 referee
  factor is therefore 1.0 on every dev row at every k (Stage B measures it).
SHA-256 (matches_dev_full.csv): `e84c5a804ea8ef7c3fda925435d0670536914f51b8784f2ff3df2bdeca8f8e03`
Field-identical mismatches against fo_premier_league_matches.csv: 0 (independent verification passed)
Sealed-season rows in output: 0 (asserted in code before payload access)

Inputs only. No k fit, replay, or verdict was run.
