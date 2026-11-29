# Q2 referee-factor cohort preregistration

Frozen before any Q2 fitting or replay computation. This cohort is limited to
the ten leagues named in BRIEF.md. All computation is dev-only; no sealed row
is opened, loaded, or written.

## Cohort and dev windows

| League | shipped arm | primary line | dev seasons |
|---|---|---:|---|
| AU-ALeague | gate_zero | 3.5 | 2022/2023, 2023/2024, 2024/2025 |
| BE-FirstDivisionA | gate_zero | 3.5 | 2022/2023, 2023/2024, 2024/2025 |
| CN-SuperLeague | gate_zero | 3.5 | 2024, 2025 |
| DK-1Division | gate_zero | 3.5 | 2022/2023, 2023/2024, 2024/2025 |
| FI-Veikkausliiga | gate_zero | 3.5 | 2022, 2023, 2024, 2025 |
| KR-KLeague1 | gate_zero | 3.5 | 2021, 2022, 2023, 2024 |
| NO-Eliteserien | gate_zero | 2.5 | 2022, 2023, 2024 |
| SE-Superettan | gate_zero | 3.5 | 2022, 2023, 2024, 2025 |
| FO-PremierLeague | shrink | 3.5 | 2022, 2023, 2024, 2025 |
| ID-SuperLeague | x5 | 4.5 | 2022/2023, 2023/2024, 2024/2025 |

These splits and primary lines are copied from each league's original cards
preregistration. DK and ID are still in scope, but the coordinator's warehouse
probe found zero matching index rows, so they will be recorded as absent and
skipped without another source.

## Candidate construction

The shipped arm remains unmodified. For each eligible dev match, its two
expected-yellow lambdas are multiplied externally by the same referee factor.
The referee's prior is the mean total yellows (home plus away) over that
referee's earlier matches in the same league and dev history, with kickoff
strictly earlier than the current match. Same-date rows do not update one
another. Missing referee history uses factor 1.0.

Let `league_mean` be the mean total yellows over scored dev rows and `n_ref` be
the referee's prior-match count. The fitted value is
`(n_ref * rate_ref + k * league_mean) / (n_ref + k)`, divided by
`league_mean`, then clipped to `[0.90, 1.10]`. The frozen k grid is
`{0, 1, 2, 4, 8, 16, 32}`. k is selected by lowest pooled primary-line
log-loss on dev only; ties resolve to the smaller k. No post-verdict retuning.

## Replication and Gate Zero

Before judging the candidate, the unmodified shipped arm must reproduce the
persisted dev result on identical rows. Any coverage mismatch is a replication
failure and blocks that league. The candidate then must pass all three legs:

1. pooled primary-line dev log-loss is no worse than the shipped arm and no
   worse than either original preregistered baseline;
2. pooled primary-line calibration is within the original preregistered band;
3. the candidate's dev-season sign is non-negative in every scored dev season
   (candidate log-loss no worse than shipped arm).

Any failed leg kills the candidate at dev. No sealed window is read after a
failure or for any other reason in this run. P6 worst-fold reporting is
descriptive, using the scored dev season with the largest candidate loss.
