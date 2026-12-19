"""Half split (1H/2H) of the production corner prediction — subtraction.

This module is NOT a new model. It assembles ONE per-half corner
presentation file from two already-adopted production outputs:

- First half: the adopted first-half corner model output
  (model_corners_1h.py -> predictions_corners_1h_upcoming.csv),
  reused AS-IS — the per-team/total expectations and the
  3.5/4.5/5.5 probability ladder are NOT recomputed here.
- Full-time: the production FT corner model mu (model_corners_v3.py ->
  predictions_corners_upcoming.csv, column mu_shots_cs, ALREADY including
  the adopted territorial-dominance multiplier) together with its
  dispersion ratio r_cs.
- Second half: DERIVED BY SUBTRACTION, not a model of its own:

      exp_2h = max(mu_ft - exp_1h_total, 1.0)

  The 1.0 floor is a safeguard only (on the running file of 2026-11-08
  the smallest observed difference was 4.25, so the floor never
  binds; it exists so a future corrupt row does not
  produce an impossible second-half expectation). The second-half ladder
  probabilities (4.5/5.5/6.5) are computed with exactly the same negative binomial
  engine as the FT model (pmf_k/k_of from model_corners_v3)
  at the FT dispersion r_cs and that subtracted mean.

Consequences output readers must understand:
- The second-half numbers inherit the errors of BOTH parent models; they are
  never fitted and have no walk-forward validation of their own —
  their validation is the validation of their two parent models.
- There is no per-half corner odds source in the system yet — this output is
  presentation probabilities only, not a value assessment.

Mode:
  python model_corners_halves.py
Input:
  predictions_corners_upcoming.csv      # FT model production output
  predictions_corners_1h_upcoming.csv   # 1H model production output
Output:
  predictions_corners_halves_upcoming.csv
"""
import os
import csv
import sys

# Directories from paths (single source of truth), the same pattern
# as model_sot_halves_share.py.
try:
    from paths import BASE
except Exception:
    BASE = os.path.join(os.path.expanduser("~"), "football-data")

from football_etl import normalize_name
from model_sot import _atomic_text_write
from model_corners_v3 import pmf_k, k_of

FT_IN = os.path.join(BASE, "predictions_corners_upcoming.csv")
H1_IN = os.path.join(BASE, "predictions_corners_1h_upcoming.csv")
HALVES_OUT = os.path.join(BASE, "predictions_corners_halves_upcoming.csv")

FLOOR_2H = 1.0                 # safeguard floor for the second-half expectation
LINES_1H = [3.5, 4.5, 5.5]     # ladder from the 1H model file (reused)
LINES_2H = [4.5, 5.5, 6.5]     # second-half ladder (NB with FT dispersion)


def _key(r):
    return (r["div"], r["date"], normalize_name(r["home"]),
            normalize_name(r["away"]))


def _nb_over(mu, r, line):
    """P(total > line) with the production FT corner model NB engine."""
    return sum(pmf_k(mu, k_of(r, mu))[int(line) + 1:])


def build_rows():
    """One row per match present in BOTH parent files, following
    the FT corner file order. Matches missing from either file are
    skipped (counted and reported by the caller)."""
    if not os.path.exists(FT_IN):
        print(f"  ! {FT_IN} does not exist — corner halves skipped")
        return [], 0
    if not os.path.exists(H1_IN):
        print(f"  ! {H1_IN} does not exist — corner halves skipped")
        return [], 0
    with open(H1_IN, newline="", encoding="utf-8") as fh:
        h1 = {_key(r): r for r in csv.DictReader(fh)}
    rows, skipped = [], 0
    with open(FT_IN, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            o = h1.get(_key(r))
            if o is None:
                skipped += 1
                continue
            mu_ft = float(r["mu_shots_cs"])
            r_cs = float(r["r_cs"])
            e1h = float(o["exp_corners_1h_total"])
            e2h = max(mu_ft - e1h, FLOOR_2H)
            row = {
                "date": r["date"], "div": r["div"],
                "home": o["home"], "away": o["away"],
                "exp_corners_1h_home": o["exp_corners_1h_home"],
                "exp_corners_1h_away": o["exp_corners_1h_away"],
                "exp_corners_1h_total": o["exp_corners_1h_total"],
                "exp_corners_2h_total": round(e2h, 3),
                "exp_corners_ft_total": round(mu_ft, 3),
            }
            for L in LINES_1H:
                row[f"p_over_1h_{L}"] = o[f"p_over_{L}"]
            for L in LINES_2H:
                row[f"p_over_2h_{L}"] = round(_nb_over(e2h, r_cs, L), 4)
            rows.append(row)
    return rows, skipped


def predict_upcoming():
    rows, skipped = build_rows()
    if skipped:
        print(f"  ! {skipped} FT corner matches without a 1H pair — skipped")
    if not rows:
        return 0
    cols = ["date", "div", "home", "away",
            "exp_corners_1h_home", "exp_corners_1h_away",
            "exp_corners_1h_total", "exp_corners_2h_total",
            "exp_corners_ft_total"] + \
           [f"p_over_1h_{L}" for L in LINES_1H] + \
           [f"p_over_2h_{L}" for L in LINES_2H]

    def write_upcoming(f):
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    _atomic_text_write(HALVES_OUT, write_upcoming)
    print(f"  {len(rows)} upcoming corner halves -> {HALVES_OUT}")
    return len(rows)


if __name__ == "__main__":
    print("=== predict upcoming corner halves (subtraction) ===")
    predict_upcoming()
    sys.exit(0)
