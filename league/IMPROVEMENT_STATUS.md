# Improvement Program — Status Ledger

Charter: `league/IMPROVEMENT_PROGRAM.md` (user decisions 2026-11-11
03:25 + 03:56 WIB). Launched 2026-11-11 on the user's direct order
(18:27 WIB: "jalankan program perbaikan"), after the final league
audit closed and the build/join program reached ALL-DONE
(runner 59 leagues / 119 markets).

HEARTBEAT: 2026-11-11 18:29 WIB — program launched; Lane 1 inventory
complete; Gate Zero tests for P1–P6 launched in parallel.

## Workstream state

| WS | Gate Zero (pre-registered, AUDIT.md §6) | GZ state | Build state |
|---|---|---|---|
| P1 forward-stability admission leg | Replay over 221 dev-passers' persisted dev artefacts: adopt iff the forward (last-dev-season) leg would have stopped ≥⅓ of the sealed calibration failures AND killed ≤10% of the 122 eventual passes | LAUNCHED 18:29 | — |
| P2 design-seal EDA | Process control: zero sealed-season rows in EDA/reliability artefacts over the program's first 10 new builds | LAUNCHED (tooling + scanner); verdict PENDING-BUILDS by construction | — |
| P3 variance-component ratings | Offline on 6 thin built leagues (2 scores-only, 2 one-stats-season, 2 mid): pooled dev LL improves vs shipped Gate Zero in ≥5/6, none worse by >0.002 | LAUNCHED 18:29 | — |
| P4 recalibration arm | Same replay protocol as P1 (level-only refit on last dev slice): adopt iff it rescues ≥⅓ of sealed calibration failures AND breaks ≤10% of passes (kill rule "as P1") | LAUNCHED 18:29 | — |
| P5 shared gate library | Library must reproduce every shipped verdict's legs from persisted artefacts bit-for-bit on 10 sampled leagues | LAUNCHED 18:29 | — |
| P6 worst-fold dev reporting | No statistical Gate Zero pre-registered (information only, adoptable independently) | N/A — build directly | LAUNCHED 18:29 |

## Lane 1 — unread sealed windows

- INVENTORY COMPLETE 2026-11-11 18:29 WIB:
  `league/IMPROVEMENT_LANE1_INVENTORY.md` — **210 candidates**
  (Goals 135 · Cards 49 · SOT 13 · Corners 7 · Total shots 6),
  every FAIL-at-dev candidate from audit §1; sealed window named
  from the original prereg for 119, to be pinned verbatim at fresh
  preregistration for the remaining 91.
- State: no window read; no fresh preregistration yet. Candidates
  are prepared per workstream as methods freeze (Gate Zero
  verdicts first). Candidates whose failure mode needs no method
  change may be preregistered once the P5 library (or the shipped
  harness under P2's seal) is cleared for use.

## Lane 2 — provisional shipping, live verdict

- CLOSED. Opens per workstream only after that workstream's method
  is frozen AND validated on Lane 1 windows (charter rule).

## Event log

- 2026-11-11 18:29 WIB — Program launched by coordinator on user
  order. Charter + AUDIT.md §1/§2/§6 + EXPERT_METHOD_STUDY read.
  Lane 1 inventory generated from `league/audit_scratch/class_batch*.jsonl`
  (210 = audit §1's dev-gate count, reconciles exactly). Gate Zero
  workers launched for P1, P3, P4, P5 and P2+P6 tooling (5 lanes).
