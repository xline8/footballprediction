"""Half split (1H/2H) of the production SOT v5 prediction — constant share.

This module is NOT a new model. It reads the production full-time expectations
(model_sot.py v5 recipe, predictions_sot_upcoming.csv) and splits them
into first-half and second-half expectations with a frozen CONSTANT
LEAGUE SHARE:

    exp_1h = exp_ft * S,   exp_2h = exp_ft * (1 - S),   S = 0.4563

with S = the first-half SOT share from 6.888 half-labelled top-5 matches
in 2019/20–2022/23 (the tuning era; see the v9 experiment).

Why constant, not a per-match share? Because the per-match modelled
share (per-half ratings + a half-time state multiplier, experiments
v6/v9) was ALREADY tested walk-forward and LOST to this constant
share on log loss in both halves (+0,0003 first half, +0,0012 second half;
RESULTS_V9_HALVES_PRODUCT.md). The constant share is the v9 validation
winner, and this choice is deliberate and documented — not a reopening
of v9. So: there is NO per-match split modelling here.

Consequences output readers must understand:
- The full-time total = production v5 as-is; the half numbers here
  are merely an indicative split of that total.
- Per-half Over probabilities are computed with the same negative
  binomial engine as production (nb_over from model_sot.py)
  on the half total, with the frozen NB sizes from v9:
  r_1H = 86,39 and r_2H = 1000 (the moment-estimator limit; second-half
  warm-up-era residuals are practically Poisson-dispersed).
- Halves are inherently noisier than full-time; do not
  read the half numbers as sharply as the v5 total numbers.

Mode:
  python model_sot_halves_share.py [--predict]
Input:
  predictions_sot_upcoming.csv    # model_sot.py production output
Output:
  predictions_sot_halves_upcoming.csv
"""
import os
import csv
import sys

# Directories from paths (single source of truth), the same pattern
# as model_sot.py.
try:
    from paths import BASE
except Exception:
    BASE = os.path.join(os.path.expanduser("~"), "football-data")

from model_sot import _atomic_text_write, nb_over

SOT_IN = os.path.join(BASE, "predictions_sot_upcoming.csv")
HALVES_OUT = os.path.join(BASE, "predictions_sot_halves_upcoming.csv")

SHARE_1H = 0.4563   # frozen first-half share (6.888 matches, 2019/20-2022/23, v9)
R_1H = 86.39        # frozen first-half NB size (method of moments, v9)
R_2H = 1000.0       # frozen second-half NB size (estimator limit, ~Poisson, v9)
LINES_1H = [2.5, 3.5, 4.5, 5.5]
LINES_2H = [3.5, 4.5, 5.5, 6.5]


def build_rows():
    """Half-split rows for every predictions_sot_upcoming row.

    Row order follows the input file (chronological, row-aligned
    with the v5 production output)."""
    if not os.path.exists(SOT_IN):
        print(f"  ! {SOT_IN} does not exist — split skipped")
        return []
    rows = []
    with open(SOT_IN, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            exp_h = float(r["exp_sot_home"])
            exp_a = float(r["exp_sot_away"])
            e1h_h, e1h_a = exp_h * SHARE_1H, exp_a * SHARE_1H
            e2h_h, e2h_a = exp_h * (1.0 - SHARE_1H), exp_a * (1.0 - SHARE_1H)
            tot_1h = e1h_h + e1h_a
            tot_2h = e2h_h + e2h_a
            row = {
                "date": r["date"], "div": r["div"],
                "home": r["home"], "away": r["away"],
                "exp_sot_1h_home": round(e1h_h, 2),
                "exp_sot_1h_away": round(e1h_a, 2),
                "exp_sot_1h_total": round(tot_1h, 2),
                "exp_sot_2h_home": round(e2h_h, 2),
                "exp_sot_2h_away": round(e2h_a, 2),
                "exp_sot_2h_total": round(tot_2h, 2),
            }
            for L in LINES_1H:
                row[f"p_over_1h_{L}"] = round(nb_over(tot_1h, R_1H, L), 4)
            for L in LINES_2H:
                row[f"p_over_2h_{L}"] = round(nb_over(tot_2h, R_2H, L), 4)
            rows.append(row)
    return rows


def predict_upcoming():
    rows = build_rows()
    if not rows:
        return 0
    cols = ["date", "div", "home", "away",
            "exp_sot_1h_home", "exp_sot_1h_away", "exp_sot_1h_total",
            "exp_sot_2h_home", "exp_sot_2h_away", "exp_sot_2h_total"] + \
           [f"p_over_1h_{L}" for L in LINES_1H] + \
           [f"p_over_2h_{L}" for L in LINES_2H]

    def write_upcoming(f):
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    _atomic_text_write(HALVES_OUT, write_upcoming)
    print(f"  {len(rows)} upcoming SOT halves splits -> {HALVES_OUT}")
    return len(rows)


if __name__ == "__main__":
    # Split validation lives in experiments/sot_model
    # (run_sot_v9_halves_product.py, RESULTS_V9_HALVES_PRODUCT.md);
    # the production module only applies the frozen share to the v5 output.
    print("=== predict upcoming SOT halves splits (constant share) ===")
    predict_upcoming()
    sys.exit(0)
