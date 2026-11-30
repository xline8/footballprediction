# Q2 verdict — KR-KLeague1 (cards, gate_zero + referee term)

**CLEAN PASS — Gate Zero (dev).** The referee-term candidate is Q2's
third survivor and its FIRST clean pass (CN and FI were provisional):
it passes legs (i) and (iii) and passes leg (ii) clean. No sealed
window was read. Sealed window 2025 virgin (n=228) remains sealed
for this candidate; the sealed read is a separate,
coordinator-approved step, and adoption into the shipped layer still
requires the user's word (runner-change rule).

## Replication gate — PASS (exact)

The unmodified shipped gate_zero arm, re-run on the rebuilt dev input
(`rebuilt_inputs/KR-KLeague1/matches_dev_full.csv`, 912 rows),
reproduces the persisted `results_dev.json` **exactly: max |ΔLL| = 0.0**
over all pooled + per-season LL@3.5 values (model/base/naive). Coverage
identical: 912 rows loaded, 684 scored (228/228/228 per season).
r = 500.0 (model) / 500.0 (base) / 500.0 (naive, all capped).
Shipped pooled LL@3.5: model **0.686354**, base 0.690860, naive
0.702985. Shipped pooled calibration −0.919pp (mean P 0.4455 vs
actual 0.4547) — inside the 1.0pp band.

## k fit (dev only, frozen grid)

league_mean (scored dev rows) = 3.399123 total yellows/match.
Referee priors from dev history, strictly-earlier dates only;
same-date rows do not update one another.

| k | pooled LL@3.5 | calibration | 2022 | 2023 | 2024 |
|---:|---:|---:|---:|---:|---:|
| 0 | 0.680521 | −0.974pp | 0.695256 | 0.686487 | 0.659819 |
| 1 | 0.680461 | −0.965pp | 0.695101 | 0.686454 | 0.659827 |
| 2 | 0.680581 | −0.961pp | 0.695132 | 0.686741 | 0.659871 |
| 4 | 0.681020 | −0.946pp | 0.695271 | 0.687608 | 0.660182 |
| 8 | 0.681749 | −0.913pp | 0.695721 | 0.688315 | 0.661210 |
| 16 | 0.682810 | −0.890pp | 0.696527 | 0.689618 | 0.662284 |
| 32 | 0.683820 | −0.862pp | 0.697841 | 0.689683 | 0.663937 |

Selected k = **1** (lowest pooled LL). Unlike FI, KR carries named
referees in every dev season (381/912 rows: 2021: 118, 2022: 41,
2023: 118, 2024: 104), so the factor moves all three scored seasons
— and it improves every one of them (2022: 0.700369 → 0.695101;
2023: 0.689377 → 0.686454; 2024: 0.669315 → 0.659827). The LL curve
is nearly flat across k = 0–2 (0.680521 / 0.680461 / 0.680581) and
rises monotonically after k = 2 — the best referee model uses the
referee almost unshrunk, but the pooled gain over the shipped arm
is still modest (0.0059 LL). Calibration stays inside the band at
every k (shipped −0.919pp → candidate −0.965pp at k=1; the
candidate moves calibration slightly the wrong way, by 0.05pp,
and still passes clean).

## Legs

- (i) Pooled LL@3.5 ≤ shipped AND ≤ baselines — **PASS**.
  Candidate 0.680461 beats the shipped arm (0.686354), base
  (0.690860) and naive (0.702985).
- (ii) Pooled calibration within the original 1.0pp band —
  **CLEAN**. −0.965pp (SE 1.889pp) at the selected k.
- (iii) Sign, every scored season — **PASS**. 2022: candidate
  0.695101 vs shipped 0.700369; 2023: 0.686454 vs 0.689377;
  2024: 0.659827 vs 0.669315.

P6 worst fold: 2022 — candidate 0.695101 vs shipped 0.700369.

## Verdict

**CLEAN PASS.** All three legs pass, leg (ii) clean. Per the cohort
prereg the candidate survives to Lane 1: its unread window is the
2025 virgin season (n=228) — single read, verdict final. The sealed
read is NOT run in this stage (per this league's prereg it is a
separate, coordinator-approved step); nothing ships yet, and adoption
into the shipped calibration layer still requires the user's word
even if the sealed read passes. This is Q2's third survivor (CN and
FI provisional before it; AU and BE both died at dev) and the first
clean one; the remaining cohort leagues (NO, SE, FO next; DK/ID
warehouse-absent) still need Stage A + Stage B — NO is next.

## Method note

Coordinator-implemented Stage B (watchdog resume 06:58 WIB): Stage A
was Codex-built in worktree `~/workspace/fp-q2-kr` and ported +
verified by the 06:37 WIB watchdog (SHA-256 verified, verify_kr.py
PASS, 912 rows, 0 mismatches, zero sealed rows). Prereg frozen and
committed (9c09d060) BEFORE any k fit; replay script `replay_kr.py`
(replication + fit); independently verified by
`verify_kr_stageb.py` (no shared code; own state machine, own NB
pmf via lgamma, own referee walk) — VERIFY PASS, all numbers agree
to ≤1e-9, selected-k re-check confirms k=1. Design-seal scan: no
sealed match_id (448 index rows, 2025: 228 + 2026: 220) appears in
any KR Q2 output file; the rebuilt input carries zero sealed rows.
This follows the 06:37 WIB ledger instruction: apply the
coordinator-implemented AU/BE/CN/FI pattern to KR, no Codex launch.
No push. Sealed-season labels appear in these artefacts only as the
prereg's naming of the window that must never be read;
`replay_kr_results.json` carries no sealed labels at all.
