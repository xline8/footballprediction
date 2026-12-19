"""Half split (1H/2H) of the production GOALS prediction — constant share.

This module is NOT a new model and NOT a per-half model. It reads the
production full-time lambdas (predictions_upcoming.csv, columns lam_h /
lam_a from the production goals model) and splits each team's expectation
into first half and second half with a frozen CONSTANT SHARE,
per side:

    exp_1h_home = lam_h * 0.4419    exp_2h_home = lam_h * (1 - 0.4419)
    exp_1h_away = lam_a * 0.4440    exp_2h_away = lam_a * (1 - 0.4440)

Over probabilities for the 0.5/1.5/2.5 ladder per half are computed with a pure Poisson
on the half total (the sum of two independent Poissons is Poisson).

Why so plain — no correction, no per-match modelling?
- A per-half Dixon-Coles fit LOST to this constant-share split
  (the first halves experiment, 2026-11-08).
- Calibration corrections (per-half scale / per-half rho / NB) were tested
  twice: in experiment 2 the correction chased a static-fit bias that
  turned out to be a harness artefact; in experiment 3 — under a refit harness
  faithful to production (monthly refit, exactly the production blend engine)
  — the candidate chosen from the tuning window FAILED validation in the first half
  (RESULTS_HALVES_GOALS_V3.md). The fitted rho/NB corrections were also
  practically Poisson (rho 0,00/+0,02; r = 1200).
- The product that ships is the null design that has existed since
  the first study: its parameters (the frozen shares above) were NEVER
  fitted on the validation window. Under the production-faithful harness,
  its validation numbers on 2023/24–2025/26 (top-5, n = 5.255) are:
  Over 1.5 calibration first half +0,22pp, second half −0,71pp — inside
  the same ±1pp gate as those experiments.
- The shipping decision was taken by the user on 2026-11-08 (the same pattern as
  SOT v9: the modelled variant lost, the constant-share product
  ships). Confirmation on the 2026/27 season — a window never yet
  used to choose anything — is still PENDING (meaning around
  n ≈ 1.500, roughly February 2027); if this product degrades
  there, it is withdrawn. Full decision record: the addendum in
  RESULTS_HALVES_GOALS_V3.md.

Consequences output readers must understand:
- The half numbers are merely an indicative split of the production
  full-time total; there is NO per-match half modelling here, and halves
  are inherently noisier than full-time.
- There is no per-half goals odds source in the system yet — this output is
  presentation probabilities only, not a value assessment.

Mode:
  python model_goals_halves.py
Input:
  predictions_upcoming.csv    # goals model production output (lam_h/lam_a)
Output:
  predictions_goals_halves_upcoming.csv
"""
import os
import csv
import sys
import math

# Directories from paths (single source of truth), the same pattern
# as model_sot_halves_share.py.
try:
    from paths import BASE
except Exception:
    BASE = os.path.join(os.path.expanduser("~"), "football-data")

from model_sot import _atomic_text_write

GOALS_IN = os.path.join(BASE, "predictions_upcoming.csv")
HALVES_OUT = os.path.join(BASE, "predictions_goals_halves_upcoming.csv")

SHARE_1H_HOME = 0.4419   # first-half share of home goals, frozen (halves study 1)
SHARE_1H_AWAY = 0.4440   # first-half share of away goals, frozen (halves study 1)
LINES = [0.5, 1.5, 2.5]  # O/U ladder per half


def pois_over(mu, line):
    """P(X > line) for X ~ Poisson(mu): 1 - CDF(floor(line))."""
    k_max = int(line)
    term = math.exp(-mu)
    total = term
    for k in range(1, k_max + 1):
        term *= mu / k
        total += term
    return 1.0 - total


def build_rows():
    """Half-split rows for every predictions_upcoming row
    whose lambda is readable. Returns (rows, skipped): rows
    without numeric lam_h/lam_a are skipped and counted.

    Row order follows the input file."""
    if not os.path.exists(GOALS_IN):
        print(f"  ! {GOALS_IN} does not exist — split skipped")
        return [], 0
    rows, skipped = [], 0
    with open(GOALS_IN, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            try:
                lam_h = float(r["lam_h"])
                lam_a = float(r["lam_a"])
            except (KeyError, TypeError, ValueError):
                skipped += 1
                continue
            e1h_h = lam_h * SHARE_1H_HOME
            e1h_a = lam_a * SHARE_1H_AWAY
            e2h_h = lam_h * (1.0 - SHARE_1H_HOME)
            e2h_a = lam_a * (1.0 - SHARE_1H_AWAY)
            tot_1h = e1h_h + e1h_a
            tot_2h = e2h_h + e2h_a
            row = {
                "date": r["date"], "div": r["div"],
                "home": r["home"], "away": r["away"],
                "exp_goals_1h_home": round(e1h_h, 3),
                "exp_goals_1h_away": round(e1h_a, 3),
                "exp_goals_1h_total": round(tot_1h, 3),
                "exp_goals_2h_home": round(e2h_h, 3),
                "exp_goals_2h_away": round(e2h_a, 3),
                "exp_goals_2h_total": round(tot_2h, 3),
            }
            for L in LINES:
                row[f"p_over_1h_{L}"] = round(pois_over(tot_1h, L), 4)
                row[f"p_over_2h_{L}"] = round(pois_over(tot_2h, L), 4)
            rows.append(row)
    return rows, skipped


def predict_upcoming():
    rows, skipped = build_rows()
    if skipped:
        print(f"  ! {skipped} rows without a readable lambda — skipped")
    if not rows:
        return 0
    cols = ["date", "div", "home", "away",
            "exp_goals_1h_home", "exp_goals_1h_away", "exp_goals_1h_total",
            "exp_goals_2h_home", "exp_goals_2h_away", "exp_goals_2h_total"] + \
           [f"p_over_1h_{L}" for L in LINES] + \
           [f"p_over_2h_{L}" for L in LINES]

    def write_upcoming(f):
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    _atomic_text_write(HALVES_OUT, write_upcoming)
    print(f"  {len(rows)} upcoming goal halves splits -> {HALVES_OUT}")
    return len(rows)


if __name__ == "__main__":
    # Split validation lives in experiments/halves
    # (run_halves_goals_v3.py, RESULTS_HALVES_GOALS_V3.md);
    # the production module only applies the frozen share to the production output.
    print("=== predict upcoming goal halves splits (constant share) ===")
    predict_upcoming()
    sys.exit(0)
