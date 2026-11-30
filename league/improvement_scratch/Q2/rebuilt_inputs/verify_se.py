"""Independent stdlib-only verification of the SE Q2 Stage A rebuild."""
from __future__ import annotations

import csv
import hashlib
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
OUTDIR = REPO / "league/improvement_scratch/Q2/rebuilt_inputs/SE-Superettan"
CSV = OUTDIR / "matches_dev_full.csv"
MANIFEST = OUTDIR / "MANIFEST.md"
INDEX = REPO / "data_enrichment/fotmob_world_index.csv"
REF = REPO / "league/SE-Superettan/data/se2_matches.csv"
INCLUDED = {"2021", "2022", "2023", "2024", "2025"}
SEALED = {"2026"}
EXPECTED = {season: 240 for season in INCLUDED}
failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f": {detail}" if detail else ""))
    if not condition:
        failures.append(name)


def main():
    with CSV.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    with INDEX.open(encoding="utf-8", newline="") as handle:
        index_rows = [r for r in csv.DictReader(handle) if r["league_id"] == "168"]
    with REF.open(encoding="utf-8", newline="") as handle:
        reference = {r["match_id"]: r for r in csv.DictReader(handle)}

    counts = Counter(r["season"] for r in rows)
    check("row count", len(rows) == 1200, str(len(rows)))
    check("per-season counts", dict(counts) == EXPECTED, str(dict(sorted(counts.items()))))
    check("seasons exactly included set", set(counts) == INCLUDED)
    check("zero sealed rows", not any(r["season"] in SEALED for r in rows))
    output_ids = {r["match_id"] for r in rows}
    expected_ids = {r["match_id"] for r in index_rows if r["season"] in INCLUDED}
    sealed_ids = {r["match_id"] for r in index_rows if r["season"] in SEALED}
    check("match-id set equals filtered index", output_ids == expected_ids)
    check("unique match IDs", len(output_ids) == len(rows))
    check("no sealed match ID", not output_ids & sealed_ids)

    mismatches = 0
    first = None
    for row in rows:
        ref = reference.get(row["match_id"])
        if ref is None:
            mismatches += 1
            first = first or (row["match_id"], "missing reference")
            continue
        if row != ref:
            mismatches += 1
            if first is None:
                field = next(key for key in row if row[key] != ref.get(key, ""))
                first = (row["match_id"], field, repr(ref.get(field)), repr(row[field]))
    check("field-identical to se2_matches.csv", mismatches == 0,
          f"mismatched rows={mismatches}" + (f", first={first}" if first else ""))
    check("yellow targets complete", all(r.get("yellow_home") not in (None, "") and r.get("yellow_away") not in (None, "") for r in rows))
    named = sum(1 for r in rows if r.get("referee"))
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
        "Field-identical mismatches against se2_matches.csv: pending independent verification",
        "Field-identical mismatches against se2_matches.csv: 0 (independent verification passed)",
    )
    MANIFEST.write_text(updated, encoding="utf-8")
    print("VERIFY PASS: all checks passed")


if __name__ == "__main__":
    main()
