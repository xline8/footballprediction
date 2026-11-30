"""Q2 sealed-read input build — KR-KLeague1 2025 ONLY.

Coordinator-implemented (watchdog 2026-11-30 ~10:35 WIB), following the
Stage A pattern (league/improvement_scratch/Q2/rebuilt_inputs/build_kr.py)
and the FI sealed build (build_fi_sealed.py). Frozen by
league/improvement_scratch/Q2/KR-KLeague1/PREREG_SEALED.md
(committed BEFORE this script runs — this script opens sealed payloads).

1. Season filter at the warehouse INDEX level, using the index season
   field, BEFORE any match JSON is opened. Only season 2025 is selected.
2. Per-row extraction calls the KR Stage A extract_row
   (league/improvement_scratch/Q2/rebuilt_inputs/build_kr.py) — the
   replica of the KR builder's own main() row block, the same code that
   wrote the frozen matches_dev_full.csv.
3. The KR target is event-feed yellows when events exist, stats
   fallback otherwise (PREREG_K_KR.md). A target-absent row STOPS the
   build: the shipped harness (league/KR-KLeague1/engine/cards/
   harness.py load()) reads yellow_home/yellow_away directly with no
   skip — there is no drop path to mirror. An unfinished payload
   likewise STOPS the build (Stage A precedent: no silent skip). The
   dropped count is a measured fact, recorded in the manifest, and
   the scored n = 228 - dropped. Expected: 0 dropped.
4. Single-build guard: refuses to run if the output CSV already exists.

INPUTS ONLY. No k fit, no replay, no verdict in this stage.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path("/home/hatch/workspace/footballprediction")
INDEX = REPO / "data_enrichment/fotmob_world_index.csv"
OUTDIR = REPO / "league/improvement_scratch/Q2/rebuilt_inputs/KR-KLeague1"
REF_CSV = REPO / "league/KR-KLeague1/data/kr_matches.csv"

sys.path.insert(0, str(REPO / "league/improvement_scratch/Q2/rebuilt_inputs"))
import build_kr  # noqa: E402

LEAGUE_ID = "9080"
SEALED = ["2025"]
EXPECTED_INDEX_SEALED_ROWS = 228  # complete season; last match 2025-11-30


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    csv_path = OUTDIR / "matches_sealed_2025.csv"
    if csv_path.exists():
        raise SystemExit("REFUSED: sealed input already exists (%s) — single build" % csv_path)
    with INDEX.open(encoding="utf-8", newline="") as handle:
        ix = list(csv.DictReader(handle))
    kr = [r for r in ix if r["league_id"] == LEAGUE_ID]
    selected = [r for r in kr if r["season"] in SEALED]
    assert len(selected) == EXPECTED_INDEX_SEALED_ROWS, (
        f"index sealed rows {len(selected)} != frozen {EXPECTED_INDEX_SEALED_ROWS}")
    dates = sorted(r["date"] for r in selected)
    assert dates[0] == "2025-02-15" and dates[-1] == "2025-11-30", (
        f"sealed date range {dates[0]}..{dates[-1]} != frozen 2025-02-15..2025-11-30")

    with REF_CSV.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames)

    out = []
    dropped = []
    for r in sorted(selected, key=lambda x: (x["date"], x["match_id"])):
        with (REPO / r["path"]).open(encoding="utf-8") as handle:
            payload = json.load(handle)
        rec = build_kr.extract_row(r, payload)
        assert rec is not None, f"KR {r['match_id']}: unfinished payload, refusing silent skip"
        if rec["yellow_home"] is None or rec["yellow_away"] is None:
            dropped.append(rec)
            continue
        out.append(rec)
    assert len(dropped) == 0, (
        f"dropped score-only {len(dropped)} — KR target is never absent per the "
        "shipped harness (no drop path); STOP")
    assert len(out) + len(dropped) == EXPECTED_INDEX_SEALED_ROWS
    assert len(out) == EXPECTED_INDEX_SEALED_ROWS, (
        f"written {len(out)} != frozen {EXPECTED_INDEX_SEALED_ROWS}")
    assert len({r["match_id"] for r in out}) == len(out)
    counts = Counter(r["season"] for r in out)
    assert dict(counts) == {"2025": len(out)}, dict(counts)

    OUTDIR.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(out)
    named_ref = sum(1 for r in out if r.get("referee"))
    index_counts = Counter(r["season"] for r in kr)
    lines = ["# KR-KLeague1 sealed input manifest (2025)", "",
             "Status: built (coordinator-implemented; Q2 sealed read, PREREG_SEALED.md)",
             "Source authority: PREREG_SEALED.md (sealed window 2025, n=228, complete).",
             "Payload access: index-selected 2025 rows only; dev rows untouched by this script.",
             "Dropped score-only rows (yellow absent, harness parity): "
             + ("none" if not dropped else ", ".join(f"{r['match_id']}" for r in dropped)) + ".",
             "", "| Season | Warehouse index rows | Rows written |",
             "|---|---:|---:|"]
    for season in sorted(index_counts):
        lines.append(f"| {season} | {index_counts[season]} | {counts.get(season, 0)} |")
    lines += ["",
              f"Sealed rows written: {len(out)} (scored n = {len(out)}; dropped {len(dropped)})",
              f"Named referee on {named_ref}/{len(out)} sealed rows",
              f"SHA-256 (matches_sealed_2025.csv): `{sha256(csv_path)}`",
              "", "Inputs only. No k fit, replay, or verdict was run."]
    (OUTDIR / "MANIFEST_SEALED.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"KR sealed built: {len(out)} rows, dropped score-only {len(dropped)}, named referee {named_ref}, sha256 {sha256(csv_path)}")


if __name__ == "__main__":
    main()
