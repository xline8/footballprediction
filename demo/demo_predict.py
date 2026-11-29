#!/usr/bin/env python3
"""Fit the production Dixon-Coles model on the bundled sample."""

import csv
import os
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from model_v2 import DC


def main():
    sample_path = os.path.join(os.path.dirname(__file__), "sample_matches.csv")
    with open(sample_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    fixture = next(row for row in rows if row["Season"] == "2026/27")
    fixture_date = date.fromisoformat(fixture["Date"])
    games = [
        (row["HomeTeam"], row["AwayTeam"], int(row["FTHG"]), int(row["FTAG"]),
         date.fromisoformat(row["Date"]))
        for row in rows
        if date.fromisoformat(row["Date"]) < fixture_date
    ]
    if not games:
        raise RuntimeError("sample has no historical matches before the fixture")

    model = DC()
    model.fit(games, fixture_date, hl=270.0)
    home, away = fixture["HomeTeam"], fixture["AwayTeam"]
    probabilities = model.probs(*model._lam(home, away))
    total = sum(probabilities[key] for key in ("ph", "pd", "pa"))
    assert abs(total - 1.0) <= 1e-6, total

    print(f"Fixture: {home} vs {away} ({fixture['Date']}, first 2026/27 fixture)")
    print(f"Home: {probabilities['ph']:.6f}")
    print(f"Draw: {probabilities['pd']:.6f}")
    print(f"Away: {probabilities['pa']:.6f}")
    print(f"Sum: {total:.6f}")


if __name__ == "__main__":
    main()
