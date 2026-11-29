# Q3 SOT-GAP cohort summary

The amended seal-filtered rebuilt inputs were replayed dev-only. Exact
baseline replication was required before any beta fit. No sealed-window data
was read.

| league | result | reason |
|---|---|---|
| AT-2Liga | FAIL / blocked | no persisted per-match GZ artifact; replication failed |
| CH-ChallengeLeague | FAIL / blocked | no persisted per-match GZ artifact; replication failed |
| DK-Superligaen | FAIL / blocked | no persisted per-match GZ artifact; replication failed |
| HU-NBI | FAIL | replicated; beta 0.00; pooled improvement leg failed |
| IE-PremierDivision | FAIL / blocked | no persisted per-match GZ artifact; replication failed |
| IT-SerieB | FAIL / blocked | no persisted per-match GZ artifact; replication failed |
| KR-KLeague1 | FAIL / blocked | no persisted per-match GZ artifact; replication failed |
| KR-KLeague2 | FAIL / blocked | no persisted per-match GZ artifact; replication failed |
| MA-BotolaPro | PASS | replicated; beta -0.05; pooled delta +0.0014103383266662606 |
| QA-SecondDivision | FAIL / blocked | persisted 28 rows do not cover rebuilt 36 scored rows |
| TH-ThaiLeague | FAIL / blocked | no persisted per-match GZ artifact; replication failed |
| VE-PrimeraDivision | FAIL / blocked | no persisted per-match GZ artifact; replication failed |
| ZA-PSL | FAIL / blocked | no persisted per-match GZ artifact; replication failed |

Survivors for a coordinator sealed-read step: **MA-BotolaPro**. No
sealed-window data was read. No beta was fitted for replication-blocked
leagues.

