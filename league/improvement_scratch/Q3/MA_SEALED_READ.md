# MA-BotolaPro Q3 sealed read

## Dev reproduction

The unmodified shipped engine was re-run on
`rebuilt_inputs/MA-BotolaPro/matches_dev_full.csv` before sealed scoring.
The 55-row warm-up and 109-row scored window reproduced the persisted GZ
baseline: pooled line-7.5 LL `0.693923679499097`. The frozen beta `-0.05`
candidate reproduced pooled LL `0.6925133411724309`, delta
`0.0014103383266660385`. Both remain within `1e-9` of the brief 3 values.
The sealed read proceeded.

## Sealed extraction and filter

The index-selected 2025/2026 population was 230 rows. Per the preregistered
stats-era population, rows were filtered to `has_stats_all == 1` after payload
construction and before writing the engine input:

- Index-selected rows: 230
- Excluded for missing stats: 4
- Rows written: 226
- Sealed input: `rebuilt_inputs/MA-BotolaPro/matches_sealed_full.csv`
- SHA-256: `f97c5b9f5a691beb5b2fb38b5e7a1fc33a4429f240dbf4dd036b93b4e9b0aa3a`

## Single sealed scoring

Baseline and candidate were scored once on the identical 226 rows, continuing
walk-forward state from the dev end state. Candidate beta was frozen at `-0.05`
with dev-only gap standardization.

- Baseline pooled LL: `0.7134110363489309`
- Candidate pooled LL: `0.7129713426081365`
- Delta, baseline minus candidate: `0.00043969374079433354`
- Actual over-rate: `0.4911504424778761`
- Mean candidate P(over 7.5): `0.4788156041799775`
- Calibration breach: `0.01233483829789861` (`1.233483829789861` pp)
- Calibration SE: `0.033883329418485` (`3.3883329418485` pp)
- P6 worst-fold, descriptive: 2025/2026, baseline LL
  `0.7134110363489309`, candidate LL `0.7129713426081365`.

## Verdict

**PROVISIONAL PASS.** The candidate pooled LL is no worse than baseline. The
calibration breach exceeds the clean 1.0pp limit but is within one SE of the
1.0pp boundary, so the calibration leg is provisional under the frozen gate.
P6 is descriptive only.
