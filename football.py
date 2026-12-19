#!/usr/bin/env python3
"""Interactive menu for the football prediction pipeline.

Run:  python football.py
Then pick a menu number.

Direct commands also work:
  python football.py update
  python football.py predict
  python football.py results
  python football.py demo
"""

import csv
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PREDICTIONS = os.path.join(ROOT, "predictions_upcoming.csv")


def run_script(label, script, *args):
    print(f"\n{label} ...", flush=True)
    result = subprocess.run([sys.executable, os.path.join(ROOT, script), *args], cwd=ROOT)
    if result.returncode != 0:
        print(f"Failed: {label}. See the output above.")
        return False
    return True


def update_data():
    return run_script("Refreshing fixtures and training data", "setup_cache.py")


def predict():
    if not os.path.exists(os.path.join(ROOT, "all_matches_clean.csv")):
        print("Training data not found on this computer yet.")
        answer = input("Download and prepare data now? (y/n) ").strip().lower()
        if answer != "y":
            print("Cancelled. Use the Update data menu when ready.")
            return False
        if not update_data():
            return False
    if not run_script("Running the daily prediction pipeline", "run_daily_shadow.py"):
        return False
    return show_results()


MARKET_FILES = {
    "corners": "predictions_corners_upcoming.csv",
    "sot": "predictions_sot_upcoming.csv",
    "cards": "predictions_cards_upcoming.csv",
    "goals_halves": "predictions_goals_halves_upcoming.csv",
}


def _key(row):
    home = (row.get("home") or row.get("HomeTeam") or "").strip().lower()
    away = (row.get("away") or row.get("AwayTeam") or "").strip().lower()
    return (home, away)


def _pct(row, *keys):
    for key in keys:
        value = row.get(key)
        if value:
            try:
                return f"{float(value) * 100:.0f}%"
            except ValueError:
                pass
    return None


def _num(row, key, digits=2):
    value = row.get(key)
    if value:
        try:
            return f"{float(value):.{digits}f}"
        except ValueError:
            pass
    return None


def load_market(name, root=None):
    """Read one market prediction file into a fixture-keyed dict.

    Missing file or empty file returns an empty dict, so the menu
    degrades to the markets that exist.
    """
    path = os.path.join(root or ROOT, MARKET_FILES[name])
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {_key(row): row for row in csv.DictReader(f)}


def format_fixture(row, markets):
    """One fixture as display lines covering every available market."""
    home = row.get("HomeTeam") or row.get("home") or "?"
    away = row.get("AwayTeam") or row.get("away") or "?"
    date = row.get("Date") or row.get("date") or ""
    time = row.get("time") or ""
    lines = [f"{date} {time}  {home} vs {away}".rstrip()]
    parts = []
    for label, keys in (
        ("Home", ("ph_bl", "p_home", "ph_dc", "ph")),
        ("Draw", ("pd_bl", "p_draw", "pd_dc", "pd")),
        ("Away", ("pa_bl", "p_away", "pa_dc", "pa")),
    ):
        value = _pct(row, *keys)
        if value:
            parts.append(f"{label} {value}")
    lam_h, lam_a = _num(row, "lam_h"), _num(row, "lam_a")
    if lam_h and lam_a:
        parts.append(f"xG {lam_h}-{lam_a}")
    over = _pct(row, "p_over_bl", "p_over_dc")
    if over:
        parts.append(f"Over 2.5 {over}")
    btts = _pct(row, "p_btts")
    if btts:
        parts.append(f"BTTS {btts}")
    dc = [_pct(row, k) for k in ("p_dc_1x", "p_dc_12", "p_dc_x2")]
    if all(dc):
        parts.append(f"DC 1X {dc[0]} 12 {dc[1]} X2 {dc[2]}")
    if parts:
        lines.append("    " + "  ".join(parts))
    key = _key(row)
    corners = markets.get("corners", {}).get(key)
    if corners:
        bits = []
        mu = _num(corners, "mu_shots_cs", 1)
        if mu:
            bits.append(f"exp {mu}")
        for line in ("8.5", "9.5", "10.5"):
            value = _pct(corners, f"p_gt_{line}")
            if value:
                bits.append(f"Over {line} {value}")
        if bits:
            lines.append("    Corners: " + "  ".join(bits))
    sot = markets.get("sot", {}).get(key)
    if sot:
        bits = []
        exp = _num(sot, "exp_sot_total", 1)
        if exp:
            bits.append(f"exp {exp}")
        for line in ("7.5", "8.5", "9.5"):
            value = _pct(sot, f"p_over_{line}")
            if value:
                bits.append(f"Over {line} {value}")
        if bits:
            lines.append("    Shots on target: " + "  ".join(bits))
    cards = markets.get("cards", {}).get(key)
    if cards:
        bits = []
        exp = _num(cards, "exp_cards_total", 1)
        if exp:
            bits.append(f"exp {exp}")
        for line in ("3.5", "4.5", "5.5"):
            value = _pct(cards, f"p_over_{line}")
            if value:
                bits.append(f"Over {line} {value}")
        if bits:
            lines.append("    Cards: " + "  ".join(bits))
    halves = markets.get("goals_halves", {}).get(key)
    if halves:
        bits = []
        for label, key_name in (("1H Over 0.5", "p_over_1h_0.5"), ("2H Over 0.5", "p_over_2h_0.5")):
            value = _pct(halves, key_name)
            if value:
                bits.append(f"{label} {value}")
        if bits:
            lines.append("    Goals by half: " + "  ".join(bits))
    return lines


def show_results(path=None):
    path = path or PREDICTIONS
    if not os.path.exists(path):
        print("No predictions yet. Run Predict first, or try the demo.")
        return False
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        print("The predictions file is empty.")
        return False
    root = os.path.dirname(os.path.abspath(path))
    markets = {name: load_market(name, root) for name in MARKET_FILES}
    print(f"\n{len(rows)} upcoming fixtures:\n")
    for row in rows[:30]:
        for line in format_fixture(row, markets):
            print(line)
    if len(rows) > 30:
        print(f"... and {len(rows) - 30} more in predictions_upcoming.csv")
    return True


def demo():
    return run_script("Running the bundled sample demo", "demo/demo_predict.py")


def menu():
    print("=" * 44)
    print("  FOOTBALL PREDICTION")
    print("  Top-five leagues plus the league programme")
    print("=" * 44)
    while True:
        print("\nMenu:")
        print("  1. Update data")
        print("  2. Predict upcoming fixtures")
        print("  3. Show last predictions")
        print("  4. Run the sample demo")
        print("  0. Exit")
        choice = input("\nChoice: ").strip()
        if choice == "1":
            update_data()
        elif choice == "2":
            predict()
        elif choice == "3":
            show_results()
        elif choice == "4":
            demo()
        elif choice == "0":
            print("Bye.")
            return
        else:
            print("Unknown choice. Enter a number from 0 to 4.")


def main(argv):
    if not argv:
        menu()
        return 0
    command = argv[0]
    if command == "update":
        return 0 if update_data() else 1
    if command == "predict":
        return 0 if predict() else 1
    if command == "results":
        return 0 if show_results() else 1
    if command == "demo":
        return 0 if demo() else 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
