# Q2 verdict — FO-PremierLeague (cards, shrink + referee term)

**PROVISIONAL PASS — Gate Zero (dev).** The referee-term candidate
passes the dev legs provisionally: leg (i) PASS, leg (ii)
PROVISIONAL, leg (iii) PASS. No sealed window was read, and none
follows: the candidate IS the shipped arm (see the vacuity fact),
and the sealed window 2026 virgin (n=135) was already read once by
that identical shipped arm in Lane 1 (K-FO CLEAN PASS). This is Q2's
fourth survivor (CN and FI provisional, KR clean — and now FO
provisional); the dev deaths stay at four (AU, BE, NO, SE).

**What the pass means, stated plainly:** the pass certifies only
that the SHIPPED arm's own dev numbers satisfy the legs. There is no
referee term to adopt — adoption would be a no-op — and no sealed
read can add anything, because the identical arm already consumed
the 2026 window once. FO is recorded as a provisional survivor of
the dev stage, with nothing to ship beyond what already ships.

## The vacuity fact

FO-PremierLeague carries **no referee data at all**: named referee on
0/674 dev rows, 0/810 rows in the whole league. Three sources agree
(the original cards prereg — referee text empty in 810/810 payloads;
the shipped fo_premier_league_matches.csv, which carries no referee
field at all; verify_fo.py). The referee factor is therefore 1.0 on
every dev row at every k — the candidate IS the shipped arm, and
Stage B measured exactly that: the k table is perfectly flat (all
seven k values give pooled LL 0.681000, calibration −3.095pp,
identical per-season LLs), 0 rows with a factor different from 1.0,
selected k = 0 by the tie rule. The verdict below is decided
entirely by the shipped arm's own dev numbers.

## Replication gate — PASS (exact)

The unmodified shipped shrink arm (`Online(16)`), re-run on the
rebuilt dev input
(`rebuilt_inputs/FO-PremierLeague/matches_dev_full.csv`, 674 rows),
reproduces the persisted `results_dev.json` **exactly: max |ΔLL| =
0.0** over all pooled + per-season LL@3.5 values (model/base/naive).
Coverage identical: 674 rows loaded, 539 scored (134/135/135/135
per season). r = 138.7462283691852 (model) / 500.0 (base) /
66.37312269459582 (naive). Shipped pooled LL@3.5: model **0.681000**,
base 0.682420, naive 0.693044.

## k fit (dev only, frozen grid)

league_mean (scored dev rows) = 4.024119 total yellows/match.
Referee priors from dev history, strictly-earlier dates only;
same-date rows do not update one another — but no referee is ever
named, so no prior is ever built.

| k | pooled LL@3.5 | calibration | 2022 | 2023 | 2024 | 2025 |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0.681000 | −3.095pp | 0.681600 | 0.675991 | 0.680801 | 0.685613 |
| 1 | 0.681000 | −3.095pp | 0.681600 | 0.675991 | 0.680801 | 0.685613 |
| 2 | 0.681000 | −3.095pp | 0.681600 | 0.675991 | 0.680801 | 0.685613 |
| 4 | 0.681000 | −3.095pp | 0.681600 | 0.675991 | 0.680801 | 0.685613 |
| 8 | 0.681000 | −3.095pp | 0.681600 | 0.675991 | 0.680801 | 0.685613 |
| 16 | 0.681000 | −3.095pp | 0.681600 | 0.675991 | 0.680801 | 0.685613 |
| 32 | 0.681000 | −3.095pp | 0.681600 | 0.675991 | 0.680801 | 0.685613 |

Selected k = **0** (tie — all k identical; smallest k wins). The
flat table is the measurement, not a bug: with no referee names the
factor cannot move anything.

## Legs

- (i) Pooled LL@3.5 ≤ shipped AND ≤ baselines — **PASS**.
  Candidate 0.681000 equals the shipped arm (0.681000) and beats
  base (0.682420) and naive (0.693044).
- (ii) Pooled calibration within the original 1.0pp band —
  **PROVISIONAL**. −3.095pp (SE 2.125pp) at the selected k; the
  provisional boundary is 3.125pp — the candidate clears it by
  **0.030pp**, the narrowest possible margin. The shipped arm
  under-predicts the over-3.5 rate (mean P 0.5627 vs actual 0.5937),
  and with no referee data there is no adjustment that could correct
  it. Note the mirror image of SE, which failed this leg by 0.038pp
  on the other side.
- (iii) Sign, every scored season — **PASS** (ties). Candidate
  equals the shipped arm in 2022, 2023, 2024 and 2025.

P6 worst fold: 2025 — candidate 0.685613 vs shipped 0.685613
(identical, as everywhere).

## Verdict

**PROVISIONAL PASS.** All three legs pass with leg (ii)
provisional. FO is Q2's fourth survivor — but the survivor carries
nothing new: the candidate is the shipped shrink arm, the 2026
window was already read once by that identical arm in Lane 1
(`results_virgin_l1.json`), so no Q2 sealed read follows and there
is nothing to adopt. The cohort is now COMPLETE: all 8
warehouse-present leagues decided (survivors CN/FI/FO provisional,
KR clean; deaths AU/BE/NO/SE), DK/ID warehouse-absent and skipped
without another source.

What remains for Q2 is the survivors' separate coordinator-approved
steps, not this stage: sealed reads for CN, FI and KR (FO needs
none — its window is already consumed by the identical arm), and any
adoption into the shipped layer still requires the user's word.

## Method note

Coordinator-implemented Stage A + Stage B (watchdog resume 08:28
WIB): Stage A was coordinator-built by replicating the FO builder's
own main() row block (674 rows, 0 mismatches on the 21 shipped
fields vs fo_premier_league_matches.csv, zero sealed rows,
verify_fo.py PASS, named referee 0/674). One seal-driven deviation,
recorded in build_fo.py: canonical team names voted over the
selected dev rows only, not over all 810 index rows as the builder
does — verified harmless (0 mismatches). The rebuilt CSV carries a
trailing "referee" column the shipped CSV lacks (infoBox.Referee.text),
verified separately. Prereg frozen and committed (e68a7b6d) BEFORE
any k fit; replay script `replay_fo.py` (replication + fit);
independently verified by `verify_fo_stageb.py` (no shared code; own
state machine with K_PRIOR=16, own NB pmf via lgamma, own referee
walk) — VERIFY PASS, all numbers agree to ≤1e-9, k-table flatness
re-checked, selected-k tie rule re-checked (k=0), leg (ii) boundary
re-checked independently (−3.095pp vs 3.125pp). Design-seal scan:
no sealed match_id (135 index rows, 2026) appears in any FO Q2
output file; the rebuilt input carries zero sealed rows. One replay
difference vs SE, forced by the shipped harness: FO sorts by (date,
match_id) and clips log-loss at 1e-15 — reproduced exactly, with the
strict-chronological assertion. This follows the 08:09 WIB ledger
instruction: apply the coordinator-implemented AU/BE/CN/FI/KR/NO/SE
pattern to FO, no Codex launch. FO is the LAST cohort league. No
push. Sealed-season labels appear in these artefacts only as the
prereg's naming of the window that must never be read;
`replay_fo_results.json` carries no sealed labels at all.
