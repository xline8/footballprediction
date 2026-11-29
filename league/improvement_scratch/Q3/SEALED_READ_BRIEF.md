# Q3 Lane 1 sealed read brief: MA-BotolaPro only (single read)

Coordinator: Jarvis. Implementor: Codex luna. Branch: build/q3-sot-gap.
Local commits only, explicit paths, never push.

## Scope

MA-BotolaPro is the sole Q3 dev survivor (replicated; beta -0.05; pooled
dev improvement +0.00141). All other Q3 leagues are closed: HU-NBI clean
FAIL at dev, 10 leagues replication-blocked, QA-SecondDivision blocked.
This brief authorizes exactly one sealed read, for MA-BotolaPro only.

## Frozen candidate (no tuning, no refit)

Shipped Gate Zero SOT arm for MA-BotolaPro with lambda_total multiplied
by (1 + beta * gap_z), beta = -0.05 exactly as selected on dev. Gap
construction and standardization exactly per PREREG_COHORT.md; the gap
mean and standard deviation come from the dev matches only.

## Window and protocol

Sealed window: MA-BotolaPro 2025/2026, rich-era rows only, per
league/MA-BotolaPro/prereg/PREREG_S_MA.md. Walk-forward per match,
predict-then-update, continuing from the dev end state, as in that
prereg's virgin protocol. Primary line 7.5.

Baseline: the shipped arm's persisted sealed predictions
(league/MA-BotolaPro/predictions/s_ma_virgin_predictions.csv) and its
persisted virgin result. The candidate is scored on exactly the same
row set as the baseline. If the row sets cannot be aligned exactly, or
any required persisted artifact is missing: STOP, record why in the
ledger, and end without reading further. Do not improvise a baseline.

## Procedure discipline

Write the scoring script first and dry-run it against the rebuilt DEV
inputs (league/improvement_scratch/Q3/rebuilt_inputs/MA-BotolaPro/) to
prove the code path reproduces the dev verdict numbers. Only then
execute it once against the sealed window. One execution; no rerun for
any reason other than a crash before any sealed row was scored (record
that case explicitly if it happens).

## Legs (frozen, mirroring MA's original prereg pattern)

(i) LL leg: candidate pooled primary-line log-loss at 7.5 is less than
or equal to the baseline's pooled log-loss on the identical rows.
(ii) Calibration leg: |actual over-rate - mean candidate P(over 7.5)|
at most 1.0pp is a clean PASS; a breach within 1 SE is PROVISIONAL;
beyond 1 SE is FAIL (SE as defined in PREREG_S_MA.md).
(iii) P6 worst-fold reporting is descriptive only.

Verdict: PASS if (i) and (ii) both pass (PROVISIONAL counts as a
provisional pass); otherwise FAIL. The verdict is final for Q3-MA.

## Outputs

- league/improvement_scratch/Q3/MA_SEALED_READ.md: row count, baseline
  and candidate pooled LL, the delta, actual over-rate, mean candidate
  P(over 7.5), the calibration breach and SE, the verdict.
- One line in league/improvement_scratch/Q3/LEDGER.md (read fresh
  before editing, verify the edit landed, WIB time).
- Local commit, explicit paths, never push.
- Codex quota/limit error: record verbatim in the ledger, commit what
  exists, end. Keep tool output small; never print a full git status.
