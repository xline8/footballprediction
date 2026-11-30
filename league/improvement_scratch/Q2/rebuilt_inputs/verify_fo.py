"""Independent stdlib-only verification of the FO Q2 Stage A rebuild."""
from __future__ import annotations

import csv
import hashlib
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
OUTDIR = REPO / "league/improvement_scratch/Q2/rebuilt_inputs/FO-PremierLeague"
CSV = OUTDIR / "matches_dev_full.csv"
MANIFEST = OUTDIR / "MANIFEST.md"
INDEX = REPO / "data_enrichment/fotmob_world_index.csv"
REF = REPO / "league/FO-PremierLeague/data/fo_premier_league_matches.csv"
INCLUDED = {"2021", "2022", "2023", "2024", "2025"}
SEALED = {"2026"}
EXPECTED = {"2021": 135, "2022": 134, "2023": 135, "2024": 135, "2025": 135}
AWARDED_ID = "3822183"
SHIPPED_FIELDS = [
    "match_id", "season", "date", "round", "home_team_id", "away_team_id",
    "home", "away", "home_goals", "away_goals", "ht_home_goals",
    "ht_away_goals", "yellow_home", "yellow_away", "yellowred_home",
    "yellowred_away", "red_home", "red_away", "cards_source", "awarded",
    "excluded",
]
failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f": {detail}" if detail else ""))
    if not condition:
        failures.append(name)


def main():
    with CSV.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    with INDEX.open(encoding="utf-8", newline="") as handle:
        index_rows = [r for r in csv.DictReader(handle) if r["league_id"] == "250"]
    with REF.open(encoding="utf-8", newline="") as handle:
        reference = {r["match_id"]: r for r in csv.DictReader(handle)}

    counts = Counter(r["season"] for r in rows)
    check("row count", len(rows) == 674, str(len(rows)))
    check("per-season counts", dict(counts) == EXPECTED, str(dict(sorted(counts.items()))))
    check("seasons exactly included set", set(counts) == INCLUDED)
    check("zero sealed rows", not any(r["season"] in SEALED for r in rows))
    output_ids = {r["match_id"] for r in rows}
    expected_ids = {r["match_id"] for r in index_rows if r["season"] in INCLUDED} - {AWARDED_ID}
    sealed_ids = {r["match_id"] for r in index_rows if r["season"] in SEALED}
    check("match-id set equals filtered index minus awarded", output_ids == expected_ids)
    check("unique match IDs", len(output_ids) == len(rows))
    check("no sealed match ID", not output_ids & sealed_ids)
    check("awarded match absent (harness parity)", AWARDED_ID not in output_ids)

    mismatches = 0
    first = None
    for row in rows:
        ref = reference.get(row["match_id"])
        if ref is None:
            mismatches += 1
            first = first or (row["match_id"], "missing reference")
            continue
        for key in SHIPPED_FIELDS:
            if str(row[key]) != str(ref[key]):
                mismatches += 1
                if first is None:
                    first = (row["match_id"], key, repr(ref[key]), repr(row[key]))
                break
    check("21 shipped fields identical to fo_premier_league_matches.csv", mismatches == 0,
          f"mismatched rows={mismatches}" + (f", first={first}" if first else ""))
    check("yellow targets complete", all(r.get("yellow_home") not in (None, "") and r.get("yellow_away") not in (None, "") for r in rows))
    named = sum(1 for r in rows if (r.get("referee") or "").strip())
    print(f"INFO named referee {named}/{len(rows)} (expected 0 — this league carries no referee names)")
    check("zero named referees (vacuity fact)", named == 0, str(named))

    digest = hashlib.sha256(CSV.read_bytes()).hexdigest()
    text = MANIFEST.read_text(encoding="utf-8")
    match = re.search(r"SHA-256 \(matches_dev_full\.csv\): `([0-9a-f]{64})`", text)
    check("manifest SHA-256", bool(match) and match.group(1) == digest, digest[:16])
    if failures:
        print(f"VERIFY FAIL: {len(failures)} checks failed")
        sys.exit(1)
    updated = text.replace(
        "Field-identical mismatches against fo_premier_league_matches.csv: pending independent verification",
        "Field-identical mismatches against fo_premier_league_matches.csv: 0 (independent verification passed)",
    )
    MANIFEST.write_text(updated, encoding="utf-8")
    print("VERIFY PASS: all checks passed")


if __name__ == "__main__":
    main()
