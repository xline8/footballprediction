# Improvement Program — Status Ledger

Charter: `league/IMPROVEMENT_PROGRAM.md` (user decisions 2026-11-11
03:25 + 03:56 WIB). Launched 2026-11-11 on the user's direct order
(18:27 WIB: "jalankan program perbaikan"), after the final league
audit closed and the build/join program reached ALL-DONE
(runner 59 leagues / 119 markets).

HEARTBEAT: 2026-11-11 18:51 WIB — **GATE ZERO PHASE COMPLETE.**
P5 PASSED and is adopted (gate library delivered). Lane 1 wave-1
cohort analysis launched.

## Workstream state

| WS | Gate Zero (pre-registered, AUDIT.md §6) | GZ state | Build state |
|---|---|---|---|
| P1 forward-stability admission leg | Replay over 221 dev-passers' persisted dev artefacts: adopt iff the forward (last-dev-season) leg would have stopped ≥⅓ of the sealed calibration failures AND killed ≤10% of the 122 eventual passes | **FAILED 18:40 — P1 KILLED.** Measure A = 18/68 = 26.5% stopped (< ⅓ required); Measure B = 11/120 = 9.2% killed (≤10% ✓). Coverage 68/70 cal failures, 120/122 passes. Robust: max attainable A under every arm-selection variant = 32.9% < 33.3%. Finding: most cal failures kept last-season ranking but drifted in LEVEL — an LL-only forward leg structurally cannot catch them (that mechanism is P4's target) | DEAD — not built |
| P2 design-seal EDA | Process control: zero sealed-season rows in EDA/reliability artefacts over the program's first 10 new builds | TOOLING DELIVERED 18:35; verdict PENDING-BUILDS by construction (0 of 10 builds yet) | Filter + scanner built (`league/design_seal/`); self-test PASS on AE-ProLeague (post-filter zero sealed rows). Baseline census: **153 of 157** league dirs carry sealed-season aggregates in builder-facing `analysis/` artefacts (138 JSON + 135 MD-table); 1 MENTION (J3), 1 CLEAN (J2), 2 NO_SEAL |
| P3 variance-component ratings | Offline on 6 thin built leagues (2 scores-only, 2 one-stats-season, 2 mid): pooled dev LL improves vs shipped Gate Zero in ≥5/6, none worse by >0.002 | **FAILED 18:37 — P3 KILLED** (improvements 4/6 < 5/6; tolerance leg held, worst regression +0.001890 < 0.002). Split recorded as evidence only, NO re-scope: VC improved all 4 goals leagues (Δ −0.0042…−0.0135) and lost narrowly in both SOT leagues (+0.0019, +0.0003). Replication gate passed first (shipped GZ reproduced exactly, MX within 3e-6) | DEAD — not built |
| P4 recalibration arm | Same replay protocol as P1 (level-only refit on last dev slice): adopt iff it rescues ≥⅓ of sealed calibration failures AND breaks ≤10% of passes (kill rule "as P1") | **FAILED 18:41 — P4 KILLED on both measures.** Rescue A = 12/40 = 30.0% (< ⅓, short by one); break B = 26/84 = 31.0% (limit ≤10%). Coverage A 57.1%, B 68.9% (above floor; SOT nearly unmeasurable — template persists no per-match dev). Mechanism: last-dev-season bias is often OPPOSITE in sign to the sealed bias, so the shift pushes passers out of band. Stricter provisional form dies harder (8/38, 35/82) | DEAD — not built |
| P5 shared gate library | Library must reproduce every shipped verdict's legs from persisted artefacts bit-for-bit on 10 sampled leagues | **PASSED 18:50 — P5 ADOPTED.** 283 comparison rows: 275 reproduced, **0 mismatches**, 8 not-reproducible BY DESIGN (dev-fails have no sealed artefacts — the correct reproduction of a dev FAIL; pooled-only dev schemas reproduce at decision level). Leg decisions 60/60 agree. Criterion \|Δ\| ≤ 5e-7; observed ≤ 2.5e-14. Zero artefact inconsistencies; one sign-convention case (C-GR, prereg froze actual−predicted) translated exactly — the §5.11 class the library now eliminates | **BUILT** — `league/gate_lib/` (fail-closed sealed loader, mechanical prereg parser, derived-constant checker, one sign convention; stdlib-only, self-tests pass). All future program builds MUST consume it |
| P6 worst-fold dev reporting | No statistical Gate Zero pre-registered (information only, adoptable independently) | N/A — **ADOPTED** by coordinator 18:35 into this program's verdict format (worst dev season's legs beside pooled legs in every verdict from now on) | Tool built (`league/worst_fold/`); extracts 373/428 (87%) of persisted dev artefacts; demos on AE SOT, J1 goals, AT corners, AE cards |

## Lane 1 — unread sealed windows

- INVENTORY COMPLETE 2026-11-11 18:29 WIB:
  `league/IMPROVEMENT_LANE1_INVENTORY.md` — **210 candidates**
  (Goals 135 · Cards 49 · SOT 13 · Corners 7 · Total shots 6),
  every FAIL-at-dev candidate from audit §1; sealed window named
  from the original prereg for 119, to be pinned verbatim at fresh
  preregistration for the remaining 91.
- State: no window read; no fresh preregistration yet. Gate Zero
  phase closed 18:50 with P5 adopted — the library + P2 seal are
  now the cleared harness for Lane 1. Wave-1 cohort analysis
  launched 18:51: (A) variants-moot candidates (audit §2 cause 4 —
  a variant beat both baselines on dev but was never read because
  Gate Zero failed; re-entry designates that variant as the arm of
  record under a fresh prereg) intersected with this inventory;
  (B) dev-fail candidates whose dev legs were computed under an
  audit-fixed bug class (§5.6 gate arithmetic, §5.9 M_BAR,
  §5.1/§5.5 halves) — re-entry under corrected code. A same-method
  re-run is NOT a Lane 1 entry: it would deterministically
  reproduce the dev FAIL and never reach the window.

## Lane 2 — provisional shipping, live verdict

- CLOSED. Opens per workstream only after that workstream's method
  is frozen AND validated on Lane 1 windows (charter rule).

## Event log

- 2026-11-11 18:29 WIB — Program launched by coordinator on user
  order. Charter + AUDIT.md §1/§2/§6 + EXPERT_METHOD_STUDY read.
  Lane 1 inventory generated from `league/audit_scratch/class_batch*.jsonl`
  (210 = audit §1's dev-gate count, reconciles exactly). Gate Zero
  workers launched for P1, P3, P4, P5 and P2+P6 tooling (5 lanes).
- 2026-11-11 18:35 WIB — P2+P6 worker completed. P2: design-seal
  filter + contamination scanner delivered and self-tested
  (`league/design_seal/`); census of the OLD program: 153/157 league
  dirs have sealed-season aggregate rows in builder-facing EDA
  artefacts — §4(b) contamination was the inherited template
  pattern, not an exception. P2 Gate Zero stays PENDING-BUILDS
  (first 10 Lane-1 builds under the seal). P6: worst-fold tool
  delivered (`league/worst_fold/`); coordinator ADOPTS P6 into the
  program verdict format effective immediately (information only,
  no gate changes). Report: `league/improvement_scratch/P2P6/report.md`.
- 2026-11-11 18:37 WIB — **P3 GATE ZERO: FAIL → P3 KILLED.**
  Variance components improved pooled dev LL in 4 of 6 sampled thin
  leagues (needed ≥5): MD-NationalDivision −0.0042, SG-PremierLeague
  −0.0062, J3 −0.0135, MX-ExpansionMX −0.0078 (all goals); LV-Virsliga
  SOT +0.0019 and SA-FirstDivision SOT +0.0003 regressed. Kill rule
  applied as written; the goals-vs-SOT split is evidence for the
  record, not a re-scope. Full report + code:
  `league/improvement_scratch/P3/` (run ≈10 s, numpy-only; worker
  implemented directly with an exact-replication gate in place of
  Codex — replication of shipped GZ was exact in 5/6, 3e-6 in MX).
- 2026-11-11 18:40 WIB — **P1 GATE ZERO: FAIL → P1 KILLED.**
  Forward (last-dev-season) leg replayed over persisted artefacts
  for all 221 dev-passers (no sealed reads). It would have stopped
  only 18/68 measurable sealed calibration failures (26.5%, needed
  ≥⅓) while killing 11/120 passes (9.2%, within the ≤10% leg).
  Sensitivity: under every arm-selection variant the stop rate caps
  at 32.9% — the kill does not hinge on judgement calls. Diagnosis
  recorded: calibration failures are predominantly LEVEL drift with
  ranking intact; a log-loss forward leg cannot see them. Full
  report + per-candidate CSV: `league/improvement_scratch/P1/`.
- 2026-11-11 18:41 WIB — **P4 GATE ZERO: FAIL → P4 KILLED.**
  Level-only refit on the last dev season, replayed over persisted
  per-match artefacts: rescues 12/40 measurable sealed calibration
  failures (30.0%, needed ≥⅓) and BREAKS 26/84 measurable passes
  (31.0%, limit ≤10%). The dev-era level is not a reliable estimate
  of the sealed-era level — era level shifts are not predictable
  from the final dev season in either direction. Both era-drift
  workstreams (P1, P4) are now dead; the era-drift problem (99
  sealed deaths, 70 on calibration) has NO adopted remedy in this
  program — what remains against it is P2's seal hygiene, P6's
  worst-fold visibility, and Lane 1's fresh windows. Report + CSV +
  replay script: `league/improvement_scratch/P4/`.
- 2026-11-11 18:50 WIB — **P5 GATE ZERO: PASS → P5 ADOPTED AND
  BUILT.** The shared gate library (`league/gate_lib/`) reproduced
  every reproducible shipped verdict leg on the 10-league sample
  (275/283 rows within \|Δ\| ≤ 5e-7, observed ≤ 2.5e-14; 60/60 leg
  decisions agree; 0 mismatches; 8 by-design non-reproductions are
  dev-fails with no sealed artefacts). No artefact inconsistencies
  found. **Gate Zero phase is now complete: P5 PASS, P6 adopted,
  P2 tooling delivered (verdict pending-builds), P1/P3/P4 killed
  by their own pre-registered rules.** Lane 1 wave-1 cohort
  analysis launched. Reports: `league/improvement_scratch/P5/`.
