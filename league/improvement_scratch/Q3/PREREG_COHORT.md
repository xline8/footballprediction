# Q3 SOT-GAP cohort preregistration

This preregistration is frozen before any Q3 fitting. The cohort is the 13
SOT inventory leagues named in the Q3 brief. Only each league's dev-era input
rows are eligible. No sealed-window row, aggregate, or prediction is loaded.

## Candidate and baseline

The candidate is the league's existing SOT Gate Zero/model-of-record arm, with
its total intensity changed to `lambda_total * (1 + beta * gap_z)`. The
baseline is the same unmodified arm, using the same walk-forward state,
dispersion parameter, lines, and scored rows. The baseline must reproduce the
persisted dev result before the candidate is judged.

## Gap construction

Rows are sorted by the engine's existing chronological key. For each match,
each team's goal-difference rate is computed from matches strictly earlier
than that match, with home/away goals converted to the team's own perspective.
The match gap is the absolute difference between the two team rates. A row is
eligible only when both teams have at least 8 prior matches. Same-date rows do
not update one another. The gap is standardized using the mean and population
standard deviation of eligible dev-match gaps only. If the dev standard
deviation is zero, the league is reported as not evaluable and no candidate
fit is claimed.

## Beta grid and positivity

The beta grid is the frozen set `{-0.20, -0.15, -0.10, -0.05, 0.00, 0.05,
0.10, 0.15, 0.20}`. For each grid value, every eligible dev row must satisfy
`1 + beta * gap_z > 0`. A value failing that check is rejected before scoring.
The selected beta is the grid value with the lowest pooled primary-line
log-loss. Ties resolve by smaller absolute beta, then smaller numeric beta.
There is no retuning after the verdict.

## Gate Zero legs

The candidate must first pass exact baseline replication. It then passes only
if: pooled primary-line log-loss improves versus the unmodified arm, no scored
dev season is worse by more than 0.002 log-loss, and the sign is non-negative
in every scored dev season. Any failed leg kills that league's candidate at
dev. No sealed read is permitted for any result, including a failure.

P6 worst-fold reporting is descriptive and uses the scored dev season with
the largest baseline primary-line log-loss. It does not change the gates.
