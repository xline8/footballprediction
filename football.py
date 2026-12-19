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
    print(f"\n{len(rows)} upcoming fixtures:\n")
    for row in rows[:30]:
        home = row.get("HomeTeam") or row.get("home") or "?"
        away = row.get("AwayTeam") or row.get("away") or "?"
        date = row.get("Date") or row.get("date") or ""
        probs = []
        for label, keys in (
            ("Home", ("ph_bl", "p_home", "ph")),
            ("Draw", ("pd_bl", "p_draw", "pd")),
            ("Away", ("pa_bl", "p_away", "pa")),
        ):
            for key in keys:
                if row.get(key):
                    try:
                        probs.append(f"{label} {float(row[key]) * 100:.0f}%")
                    except ValueError:
                        pass
                    break
        print(f"{date}  {home} vs {away}  " + "  ".join(probs))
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
