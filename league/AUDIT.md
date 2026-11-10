# Final Audit — World-League Program

**Status: IN PROGRESS** (started 2026-11-11 01:35 WIB on the user's
direct order, ahead of the last two runner joins).
Charter: `league/AUDIT_BRIEF.md`. Benchmark study:
`league/EXPERT_METHOD_STUDY.md`.

Audited state at start: 156 leagues complete (157 league directories —
AR-PrimeraBMetropolitana and AR-TorneoFederalA share one FotMob id and
count as one league), 122 passing markets, runner 47 leagues /
100 markets. Joins still in flight at audit start (not touched by this
audit): US-USLLeagueOne (wt-runner47), SK-1Liga (wt-runner50). Any join
landing mid-audit is noted here as audited-at state, not audited.

Method: (i) mechanical skeleton extraction of all 157 config dirs ×
5 markets = 785 candidates; (ii) Codex gpt-6.1-sol classification
batches (one session at a time) reading every candidate's verdict,
prereg and design documents into a fixed schema; (iii) deterministic
sweeps across all 1,390 engine files for known bug patterns;
(iv) clear-bug fixes confined to `league/<L>/engine/`, each with a
recorded re-test. Gates are pre-registered and were NOT moved by this
audit; no failed market is re-passed. Every number below traces to a
verdict, prereg or design file.

## 1. Failure classification — every candidate accounted for

_(filled from the classification batches)_

## 2. Ranked root causes

_(filled from the classification batches)_

## 3. EDA self-audit — dev-pass / sealed-fail cases

_(filled from the classification batches)_

## 4. Benchmark vs expert practice

_(filled at synthesis)_

## 5. Bugs found and fixed

### 5.1 Halves-split constants diverging from the frozen prereg (FIXED, commit ca1da555)

Deterministic sweep of every hard-coded half/share literal in all
league engines against each league's frozen `halves_constants`
(config.yaml, mirrored from the prereg): 103 literals checked. Seven
divergences, all in the build-time virgin-predictions writers
(presentation-only halves columns; FT columns and every verdict
unaffected — gates score FT). Verified in the archived artefacts
themselves (median mu_1h/mu in the shipped virgin CSVs):

| League / market | Engine literal | Frozen constant | Archived CSV evidence |
|---|---|---|---|
| AR-LigaProfesional corners | 0.462 | 0.480 | mu_1h/mu median 0.4620 (n=240) — the instance the ledger had already flagged |
| AU-ALeagueWomen corners | 0.452 | 0.480 | 0.4520 (n=110) |
| TR-SuperLig corners | 0.447 (= J1's constant, template residue) | 0.4801 | 0.4470 (n=306) |
| BR-SerieB corners | 0.474 / 0.512 (pair sums to 0.986) | 0.472 / 0.528 | 0.4740 / 0.5120 (n=380) |
| BR-SerieA total shots | 0.463 / **0.530** (pair sums to 0.993) | 0.463 / 0.537 | pred_total_2h ratio 0.5300 (n=380) |
| PL-Ekstraklasa total shots | 0.456 / 0.544 in `fitted_params_virgin.json` writer | 0.4592 / 0.5408 | params file not on disk at audit time; source-vs-prereg divergence verified in code |
| CY-1Division goals | HALF_SPLIT 0.4542 | 0.4563 (EDA-frozen) | code-vs-EDA divergence verified in source |

Fix: each literal replaced by the frozen constant (complement to
1.0). Re-test: `py_compile` passes on all edited files; the full-tree
re-sweep (two independent matchers) now reports **0 divergent
literals out of 103**. The archived virgin CSVs are historical
artefacts and were deliberately NOT rewritten — the record of what
was scored stands; the runner never used these harnesses (it follows
the prereg constants itself).

### 5.2 CL-LigaDePrimera engine READMEs — wrong primary lines (FIXED, commit ca1da555)

Docs-only defect (already recorded in the ledger): the four engine
READMEs carried stale template primary lines. Corrected to the
prereg-governed values — SOT 7.5 → **8.5** (ladder 7.5/8.5/9.5),
corners 8.5 → **9.5** (ladder 8.5/9.5/10.5), total shots 15.5 →
**25.5** (ladder 24.5/25.5/26.5) — plus a fourth instance the ledger
had not recorded: cards 4.5 → **5.5** (ladder 4.5/5.5/6.5, prereg
PREREG_K_CL gate at 5.5). Engines, verdicts and virgin CSVs always
agreed with the preregs; only the READMEs lied.

### 5.3 CY-1Division cards harness — stale cross-league comment (FIXED, commit ca1da555)

Comment in `engine/cards/harness.py` read "Frozen BG half split
(0.3183)" — a Bulgaria template residue in the Cyprus engine. CY's
frozen cards half constant is 0.3693 (prereg). Comment-only; the code
writes FT-only predictions. Corrected.

### 5.4 Findings recorded, NOT fixed (outside the fix scope or not code bugs)

- **World index `has_stats` false positive** (ledger-flagged,
  TH-ThaiLeague2): the warehouse index tests key presence
  (`"All" in periods`), not non-null stats; TH2 payloads carry a
  null-valued stats key in 681/681 files, so real coverage is 0.
  The index lives in `data_enrichment/`, outside this audit's fix
  scope (`league/<L>/engine/` only). Whether any feasibility verdict
  rested on the flag alone is checked in §1/§2.
- **KR-KLeague3 dev file naming**: `predictions_dev.csv` instead of
  the program-norm `results_dev.csv` — naming only, data present.
- **TZ-PremierLeague / NI-Premiership**: dev-fail leagues ship no
  `results_virgin.json` marker; the virgin-not-read state lives in
  the verdict text and the harness guard only. Process note, §6.
- **AR-LigaProfesional prereg calibration-leg wording** (literal
  reading "provisional iff |diff| ≤ 0.01 + SE") implemented in one
  harness but never exercised (virgin unread). Recorded for §6.

### 5.5 Halves-split literals, second sweep (FIXED, commit 80c06162)

A short-form multiplier sweep (`* .412` / `*.383` shapes the first
sweep missed) found the same class in 24 more files, each adjudicated
against the league's prereg (not just its config): J1 constants
(.412/.588 goals, .448 SOT, .383 cards) or another league's value
sitting where the prereg froze the league's own. Two sub-patterns:
probability computation correct but written lambdas wrong (BR-SerieB,
NL-Eredivisie, CZ-Liga, RO-LigaI), and both wrong (AU-ALeague,
DK-Superligaen, ENG-Championship, ES-LaLiga2, SCO-Premiership,
TR-SuperLig, SE-Superettan, KR-KLeague1, DE-3Liga, NL-EersteDivisie —
the last internally inconsistent, .444 in one line and .412 in the
next). Realised in shipped artefacts for the two passing goals
markets: SCO virgin CSV lam split median **0.412 vs frozen 0.4405**
(n=228) and TR **0.412 vs 0.4403** (n=306); every other instance was
latent (the market failed before any virgin write) or in an unshipped
writer. Also fixed in this batch: BR-SerieA corners complement typo
(0.512 for 0.526, pair summed to 0.986); BR-SerieA cards writer
(fields 2.5/3.5/4.5 vs loop (3.5,4.5,4.5) vs prereg ladder
3.5/4.5/5.5, plus §5.7); AT-Bundesliga cards verdict-writer identity
(wrote `K_J1_VERDICT.md` titled "K-J1" — the artefact on disk is the
correct `K_AT_VERDICT.md`, so the defect was latent in code).
Re-test: py_compile OK; the multiplier sweep now reports **0
divergent literals tree-wide**.

### 5.6 Gate-arithmetic tokens diverging from prereg (FIXED, commit b7881d90)

Token-level divergences between harness verdict-writers / gate
runners and the frozen prereg text, each verified outcome-neutral
against its verdict before fixing:

- AR cards + AT cards verdict writers: provisional calibration test
  `|diff| ≤ .01 OR |diff| ≤ SE` instead of the prereg's `≤ .01 + SE`
  (strictly stricter; K-AR arms fail under either form — breaches
  3.95/4.95pp vs SE ≈3.2pp; K-AT virgin never read).
- AR cards sign check `≥2` of 6 blocks and AR corners `sum ≥ 2`,
  where the prereg requires at least half (≥3); verdicts reapplied
  or observed 6/6 — neutral.
- AT cards best-baseline omitted the naive baseline from the min.
- BR/BRB cards both-pass selection minimised virgin LL at line 3.5
  where PREREG_K freezes selection at LL@4.5; selection never engaged
  (no eligible arm in either league).
- BR/BRB corners sealed calibration computed at 9.5 where the prereg
  primary is 10.5; both verdicts already state the correct-line
  calibration (C-BR +3.38pp would-be-provisional, moot under its leg
  (i) LL failure; C-BRB manually corrected) — code now computes at
  10.5.
- BR cards harness stored the 4.5-line calibration under keys
  `diff_3_5`/`se_3_5` while its gate runner reads `diff_4_5` (a
  KeyError crash path); AR cards stored it under the inherited name
  `diff_2_5` (disclosed in the K-AR verdict itself). Keys renamed to
  the true line in code; archived JSONs untouched.

### 5.7 Systemic latent class — unguarded sealed-read paths (RECORDED, not fixed)

Across batches 01–02 alone, ~15 callable paths in league engines
would read the sealed season without the prereg's dev-pass guard
(unguarded `virgin-predict` CLI branches, `passing or [gate_zero]`
fallbacks, `virgin()` variants that load sealed rows before checking
dev results: AR ×several, AR-PrimeraBNacional, AT-2Liga, AT-Bundesliga,
AU-ALeague, AU-ALeagueWomen, BD, BE, BR, BRB…). In **every** case the
verdict and the coordinator's verification record that the guarded
path was the one executed and the sealed window was read exactly
once or not at all — no verdict is affected. The class is recorded
here rather than patched file-by-file: the engines are frozen
build artefacts, the procedural guard held everywhere it mattered,
and a blanket patch would churn ~150 files to protect paths nobody
will invoke again. It becomes a build-checklist proposal in §6
(the guard must live in code, not in procedure).

### 5.8 Recorded deviations inside verdicts (not code bugs)

- AR cards harness computed its dev baselines differently from
  PREREG_K_AR (NB-over of a decayed mean instead of the empirical
  prior-block over-rate; NB sizes re-estimated instead of the frozen
  r=112.39). The K-AR verdict ran on, and disclosed, the numbers
  that actually ran; the candidate fails on the virgin calibration
  leg under any of these variants. Recorded, not rewritten.
- SOT harnesses in the J1-template family return Gate Zero as the
  "chosen" arm when no arm passes, and write its predictions CSV
  "for the record only". Verdicts govern (FAIL is stated plainly);
  the shape is misleading but documented in the verdicts themselves.

_(further batch findings appended as the classification proceeds)_

## 6. Proposals for a future program

_(filled at synthesis; inputs include the ranked candidates of
EXPERT_METHOD_STUDY.md §4 — inputs, not decisions)_
