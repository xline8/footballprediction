# Q3 dev/sealed split table (coordinator-extracted)

Extracted by the coordinator (Jarvis) on 2026-11-29 from each league's
original SOT Gate Zero preregistration, after the Codex extraction run
returned without producing a table. This table is the split authority for
the seal-filtered input rebuild (REBUILD_BRIEF.md). "Eligible" means
warm-up/seed rows plus dev scored rows; the sealed season and anything
later or reserved are never opened.

| League | Source | Eligible input (warm-up/seed + dev) | Sealed (never open) | Status |
|---|---|---|---|---|
| AT-2Liga | league/AT-2Liga/prereg/PREREG_S_AT2.md | 2021/2022 warm-up; dev scored 2022/2023-2024/2025 (stats n = 708) | 2025/2026 (n = 210); 2026/2027 also excluded | RESOLVED |
| CH-ChallengeLeague | league/CH-ChallengeLeague/prereg/PREREG_S_CH.md | 2023/2024 warm-up (180 rows); dev scored 2024/2025 (n = 180) | 2025/2026 (n = 181) | RESOLVED |
| DK-Superligaen | league/DK-Superligaen/prereg/PREREG_S_DK.md | 2021/2022 warm-up; dev scored 2022/2023-2024/2025 (n = 579) | 2025/2026 (n = 193); 2026/2027 also excluded | RESOLVED |
| HU-NBI | league/HU-NBI/prereg/PREREG.md (combined all-markets prereg; SOT covered explicitly, lines 7 and 17) | dev walk-forward seasons 2022/2023, 2023/2024, 2024/2025 | 2025/2026 (198 matches); 2026/2027 reserved, excluded | RESOLVED |
| IE-PremierDivision | league/IE-PremierDivision/prereg/PREREG_S_IE.md | 2022 warm-up; dev scored 2023-2025 (calendar years, n = 540) | 2026 (n = 180) | RESOLVED |
| IT-SerieB | league/IT-SerieB/prereg/PREREG_S_ITB.md | 2021/2022 warm-up; dev scored 2022/2023-2024/2025 (n = 1,169) | 2025/2026 (n = 390); 2026/2027 also excluded | RESOLVED |
| KR-KLeague1 | league/KR-KLeague1/prereg/PREREG_S_KR.md | dev 2021-2024 (912) | 2025 (228); confirmatory 2026 also excluded | RESOLVED |
| KR-KLeague2 | league/KR-KLeague2/prereg/PREREG_S_KR2.md | seed 2022 (219 with target); dev scored 2023-2024 (461) | 2025 complete (273); 2026 reserved, excluded | RESOLVED |
| MA-BotolaPro | league/MA-BotolaPro/prereg/PREREG_S_MA.md | rich-era only, date filter: warm-up 2024-11-01 to 2024-12-31 (55 stats matches); dev scored 2025-01-01 to 2025-05-12 (n = 109) | 2025/2026 (stats n = 226); 2026/2027 also excluded | RESOLVED (date-window filter) |
| QA-SecondDivision | league/QA-SecondDivision/prereg/PREREG_S_QASD.md | dev: 2024/2025 stats-era rounds 6-14 (38 matches); warm-up: first 28 matches of 2025/2026 | 2026/2027 partial (n = 29, rounds 1-6, TRANSITIONAL); all other 2026/2027 excluded | RESOLVED (round/match filter) |
| TH-ThaiLeague | league/TH-ThaiLeague/prereg/PREREG_S_TH.md | 2022/2023 warm-up; dev scored 2023/2024-2024/2025 (stats n = 480) | 2025/2026 (stats n = 240); 2026/2027 also excluded | RESOLVED |
| VE-PrimeraDivision | league/VE-PrimeraDivision/prereg/PREREG_S_VE.md | seed: 2025 Clausura regular (n = 91, training only); dev eval: 2026 Apertura regular, two expanding blocks | 2026 Clausura regular (n = 91, TRANSITIONAL) | RESOLVED (tournament-block filter) |
| ZA-PSL | league/ZA-PSL/prereg/PREREG_S_ZA.md | 2022/2023 warm-up; dev scored 2023/2024-2024/2025 (stats n = 448) | 2025/2026 (stats n = 240); 2026/2027 also excluded | RESOLVED |

## Supporting quotes (verbatim, from the source files above)

- AT-2Liga, PREREG_S_AT2.md lines 30-37: "Warm-up: 2021/2022 updates
  state, never scored." / "Dev: scored seasons 2022/2023-2024/2025
  (stats rows n = 708). The dev harness must not read 2025/2026 or
  2026/2027 rows at all." / "Virgin: 2025/2026 (stats rows n = 210),
  read ONCE".
- CH-ChallengeLeague, PREREG_S_CH.md lines 14-15: "Warm-up: 2023/2024
  (180 stats rows, state only, never scored). Dev scored: 2024/2025
  (n = 180). Dev harness must not read 2025/2026 rows." / "Virgin:
  2025/2026 (n = 181), read ONCE".
- DK-Superligaen, PREREG_S_DK.md lines 24-29: "Warm-up: 2021/2022
  updates state, never scored." / "Dev: scored seasons 2022/2023-
  2024/2025 (n = 579). The dev harness must not read 2025/2026 or
  2026/2027 rows at all." / "Virgin: 2025/2026 (n = 193), read ONCE".
- HU-NBI, PREREG.md line 7: "Development is an expanding, season-
  blocked walk-forward over 2022/2023, 2023/2024, and 2024/2025.
  Virgin is 2025/2026, the last complete 198-match season, read once
  and only for arms that pass development. 2026/2027 is in progress
  and remains reserved".
- IE-PremierDivision, PREREG_S_IE.md lines 23-29: "Warm-up: 2022
  updates state, never scored" / "Dev: scored seasons 2023-2025
  (n = 540). The dev harness must not" [read 2026] / "Virgin: 2026
  (n = 180, complete), read ONCE".
- IT-SerieB, PREREG_S_ITB.md lines 25-32: "Warm-up: 2021/2022 updates
  state, never" [scored] / "Dev: scored seasons 2022/2023-2024/2025
  (n = 1,169). The dev harness must not read 2025/2026 or 2026/2027
  rows at all." / "Virgin: 2025/2026 (n = 390), read ONCE".
- KR-KLeague1, PREREG_S_KR.md line 4: "Dev 2021-2024 (912), virgin
  2025 (228 complete), confirmatory 2026 (210".
- KR-KLeague2, PREREG_S_KR2.md lines 11-13: "Dev: seed 2022 (219 with
  target), scored 2023-2024 (461)." / "Virgin: complete 2025 (273,
  target-complete), read ONCE" / "2026 reserved, unread."
- MA-BotolaPro, PREREG_S_MA.md: "Warm-up: rich-era matches 2024-11-01
  - 2024-12-31 update state, never scored (55 stats matches)." /
  "Dev: scored rich-era matches 2025-01-01 - 2025-05-12 (stats
  n = 109). The dev harness must not read 2025/2026 or 2026/2027 rows
  at all." / "Virgin: 2025/2026 (stats rows n = 226), read ONCE".
- QA-SecondDivision, PREREG_S_QASD.md lines 25-37: "Warm-up: first 28
  matches of 2025/2026" / dev from "2024/2025 stats-era rounds 6-14
  (38 matches). The dev harness must not read 2026/2027 rows at all."
  / "Virgin: 2026/2027 partial (n = 29, rounds 1-6, TRANSITIONAL)".
- TH-ThaiLeague, PREREG_S_TH.md lines 24-31: "Warm-up: 2022/2023
  (first stats season) updates state" / "Dev: scored seasons
  2023/2024-2024/2025 (stats rows n = 480). The dev harness must not
  read 2025/2026 or 2026/2027 rows at all." / "Virgin: 2025/2026
  (stats rows n = 240), read ONCE".
- VE-PrimeraDivision, PREREG_S_VE.md lines 18-38: "Seed (training
  only): 2025 Clausura regular (n = 91)." / "Dev eval blocks: 2026
  Apertura regular in two expanding blocks" / "Virgin: 2026 Clausura
  regular, TRANSITIONAL (n = 91" / "The harness's dev mode must not
  read 2026 Clausura rows."
- ZA-PSL, PREREG_S_ZA.md lines 25-32: "Warm-up: 2022/2023 (first
  stats season) updates state" / "Dev: scored seasons 2023/2024-
  2024/2025 (stats rows n = 448). The dev harness must not read
  2025/2026 or 2026/2027 rows at all." / "Virgin: 2025/2026 (stats
  rows n = 240), read ONCE".

Note on terminology: the frozen preregs use the program's older word
for the sealed season. The split itself, not the word, is what this
table freezes.
