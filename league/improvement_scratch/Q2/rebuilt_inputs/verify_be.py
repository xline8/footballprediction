"""Independent verification of the Q2 Stage A BE rebuild.

Shares NO code with build_be.py (stdlib csv/hashlib only). Re-reads the
output CSV, the warehouse index, and the frozen be_matches.csv built by
the original BE builder, and asserts:

1. Row count == 1284 (warmup 329 + scored 955), seasons exactly the dev set.
2. Zero sealed-season rows (2025/2026, 2026/2027).
3. match_id set == index dev-season set minus the 2 score-only rows
   (yellow absent in be_matches.csv — the shipped harness drops them).
4. Every output row is field-identical to the same match_id's row in
   be_matches.csv (the shipped engine's input) — so the shipped cards
   engine will read exactly its own dev rows from this file.
5. SHA-256 in MANIFEST.md matches the file on disk.
6. Yellow-card fields complete; referee coverage reported (not asserted).

Exit 0 + "VERIFY PASS" only if every check passes.
"""
from __future__ import annotations

import csv
import hashlib
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path("/home/hatch/workspace/footballprediction")
OUTDIR = REPO / "league/improvement_scratch/Q2/rebuilt_inputs/BE-FirstDivisionA"
CSV = OUTDIR / "matches_dev_full.csv"
MANIFEST = OUTDIR / "MANIFEST.md"
INDEX = REPO / "data_enrichment/fotmob_world_index.csv"
REF = REPO / "league/BE-FirstDivisionA/data/be_matches.csv"

DEV = {"2021/2022", "2022/2023", "2023/2024", "2024/2025"}
SEALED = {"2025/2026", "2026/2027"}
EXPECTED = {"2021/2022": 329, "2022/2023": 330, "2023/2024": 312, "2024/2025": 313}

failures = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""))
    if not cond:
        failures.append(name)


def main():
    with CSV.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    with INDEX.open(encoding="utf-8", newline="") as fh:
        ix = [r for r in csv.DictReader(fh) if r["league_id"] == "40"]
    with REF.open(encoding="utf-8", newline="") as fh:
        ref_rows = {r["match_id"]: r for r in csv.DictReader(fh)}

    counts = Counter(r["season"] for r in rows)
    check("row count 1284", len(rows) == 1284, f"observed {len(rows)}")
    check("per-season counts", dict(counts) == EXPECTED, str(dict(counts)))
    check("seasons exactly dev set", set(counts) == DEV, str(sorted(counts)))
    check("zero sealed rows", not any(r["season"] in SEALED for r in rows))
    idx_dev = {r["match_id"] for r in ix if r["season"] in DEV}
    score_only = {mid for mid, r in ref_rows.items()
                  if r["season"] in DEV and (r.get("yellow_home") in (None, "")
                                             or r.get("yellow_away") in (None, ""))}
    check("score-only rows in reference == 2", len(score_only) == 2, str(sorted(score_only)))
    out_ids = {r["match_id"] for r in rows}
    check("match_id set == index dev set minus score-only", out_ids == idx_dev - score_only,
          f"missing {len((idx_dev - score_only) - out_ids)}, extra {len(out_ids - (idx_dev - score_only))}")
    check("unique match_ids", len(out_ids) == len(rows))
    check("no sealed match_id present",
          not (out_ids & {r["match_id"] for r in ix if r["season"] in SEALED}))

    # Field-by-field identity vs the frozen be_matches.csv.
    mismatches = 0
    first = None
    for r in rows:
        ref = ref_rows.get(r["match_id"])
        if ref is None:
            mismatches += 1
            first = first or (r["match_id"], "absent from be_matches.csv")
            continue
        for k, v in r.items():
            if str(ref.get(k, "")) != str(v):
                mismatches += 1
                if first is None:
                    first = (r["match_id"], k, repr(ref.get(k)), repr(v))
                break
    check("field-identical to be_matches.csv dev rows", mismatches == 0,
          f"mismatched rows {mismatches}" + (f"; first {first}" if first else ""))

    check("yellow fields complete",
          all(r.get("yellow_home") not in (None, "") and r.get("yellow_away") not in (None, "")
              for r in rows))
    named = sum(1 for r in rows if r.get("referee"))
    print(f"INFO named referee {named}/{len(rows)} dev rows")

    h = hashlib.sha256()
    with CSV.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    manifest = MANIFEST.read_text(encoding="utf-8")
    m = re.search(r"SHA-256 \(matches_dev_full\.csv\): `([0-9a-f]{64})`", manifest)
    check("manifest SHA-256 matches file", bool(m) and m.group(1) == h.hexdigest(),
          h.hexdigest()[:16] + "...")

    if failures:
        print(f"VERIFY FAIL: {len(failures)} check(s) failed: {failures}")
        sys.exit(1)
    print("VERIFY PASS: all checks passed")


if __name__ == "__main__":
    main()
