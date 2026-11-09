# League Model Program — Status Ledger

Spine of the per-league model program (user mandate 2026-11-09 14:38 WIB).
Updated at EVERY wave/step transition, failures included — a dead builder
is recorded as dead here, never silently dropped (continuity requirement,
user 2026-11-09 14:41 WIB). A separate monitor agent reads this file.

Conventions: step = 1 understanding · 2 preprocessing · 3 EDA ·
4 visualization · 5 feature engineering · 6 design · B build · G gate.
Verdicts: PASS / FAIL per gate leg, from the candidate's report in
`league/<L>/reports/`. All timestamps WIB (Asia/Jakarta).

## J.League (design frozen; build mandated 2026-11-09)

| League | Steps 1–6 | Candidate | Market | Status | Verdict |
|---|---|---|---|---|---|
| J1 | done (in J1/analysis) | G-J1 | goals | BUILDING — Wave 1, branch build/g-j1, wt-g-j1 | — |
| J2 | done (via J1 analysis) | G-J2 | goals | BUILDING — Wave 1, branch build/g-j2, wt-g-j2 | — |
| J3 | done (via J1 analysis) | G-J3 | goals | BUILDING — Wave 1, branch build/g-j3, wt-g-j3 | — |
| J1 | done | C-J1 | corners | queued — Wave 2 | — |
| J1 | done | K-J1 | cards | queued — Wave 2 | — |
| J2 | done | K-J2 | cards | queued — Wave 2 | — |
| J1 | done | S-J1 | SOT | queued — Wave 2 | — |
| J1 | done | T-J1 | total shots | queued — Wave 2 | — |

## Conveyor — world warehouse leagues (6-step process, then build)

Batch 1 — SELECTED 2026-11-09 (richest by index depth flags, production
top-5 excluded; stats% / shotmap% / n from the world index):

| League | FotMob id | n | stats | shotmap | Status |
|---|---|---|---|---|---|
| Austria Bundesliga | 38 | 1,047 | 100% | 100% | queued — conveyor |
| Denmark Superligaen | 46 | 1,049 | 100% | 100% | queued — conveyor |
| Netherlands Eredivisie | 57 | 1,659 | 100% | 100% | queued — conveyor |
| Portugal Liga Portugal | 61 | 1,628 | 100% | 100% | queued — conveyor |
| USA MLS | 130 | 3,054 | 100% | 100% | queued — conveyor |
| Australia A-League | 113 | 857 | 100% | 99.9% | queued — conveyor |
| Argentina Liga Profesional | 112 | 2,464 | 100% | 72.6% | queued — conveyor |
| Brazil Série A | 268 | 2,239 | 100% | 68.8% | queued — conveyor |

Each league: steps 1–6, J1 feature template (X1–X9 analogues) adopted
only where data exists AND reliability passes in that league; markets
per its feasibility matrix; prereg + gate per candidate.

Remaining queue (ordered by richness, after Batch 1): Scotland
Premiership, Norway Eliteserien, Switzerland Super League, Sweden
Allsvenskan, Belgium First Division A, England Championship, Germany
2. Bundesliga, Mexico Liga MX, India ISL, South Korea K League 1,
Turkiye Süper Lig, Saudi Pro League, then the rest of the 158 selected
leagues in index-richness order (full ordering computed from the index
when Batch 1 completes). The conveyor continues in later runs.

## Event log (append-only)

- 2026-11-09 14:39 — Program started. Wave 0 (scaffold) begun by coordinator.
- 2026-11-09 14:40 — Analysis docs git-mv'd from experiments/jleague_eda/
  to league/J1/analysis/ (J2/J3 analysis = pointer READMEs; no duplication).
- 2026-11-09 14:40 — Data builder committed (league/build_league_data.py +
  jleague_lib.py); CSVs regenerated into league/<L>/data/ — J1 2,091 /
  J2 2,318 / J3 1,819 matches, total 6,228 == warehouse; byte-identical to
  the exploration CSVs.
- 2026-11-09 14:41 — Step-4 visualization backfilled for J1:
  league/J1/analysis/charts/ (levels_by_season, trait_reliability,
  tier_gap, halves_constants, referee_and_territory) from frozen EDA
  numbers via league/J1/analysis/make_charts.py.
- 2026-11-09 14:41 — MODEL_DESIGN amended: per-league-engines decision
  (user 14:33) replaces forbidden item 7; build mandate recorded (§7b.5–6);
  T-J1 deferral overridden by user (§6).
- 2026-11-09 14:42 — Continuity requirement (user 14:41) adopted as a hard
  program rule: this ledger is updated at every transition, failures
  included; dead builders are relaunched from their last commit or the
  blocker is recorded here with its reason.
- 2026-11-09 14:43 — Wave 0 committed (d1011e1). Wave 1 LAUNCHED: three
  builders in parallel, each own worktree+branch, Codex luna implementing,
  builder verifies independently — G-J1 (build/g-j1), G-J2 (build/g-j2),
  G-J3 (build/g-j3). Each must commit its prereg before any fitting.
- 2026-11-09 14:47 — Conveyor Batch 1 selected from the world index by
  depth richness (production top-5 excluded): Austria Bundesliga,
  Denmark Superligaen, Netherlands Eredivisie, Portugal Liga Portugal,
  USA MLS, Australia A-League, Argentina Liga Profesional, Brazil
  Série A. Remaining queue ordered in the conveyor section above.
