"""Q2 sealed-read input build — CN-SuperLeague 2026 ONLY.

Coordinator-implemented (watchdog 2026-11-30 ~09:35 WIB), following the
Stage A pattern (league/improvement_scratch/Q2/rebuilt_inputs/build_cn.py).
Frozen by league/improvement_scratch/Q2/CN-SuperLeague/PREREG_SEALED.md
(committed BEFORE this script runs — this script opens sealed payloads).

1. Season filter at the warehouse INDEX level, using the index season
   field, BEFORE any match JSON is opened. Only season 2026 is selected.
2. Per-row extraction calls the CN builder's own build()
   (league/CN-SuperLeague/data/build_data.py) exactly — the same code
   that wrote the frozen cn_matches.csv.
3. Rows whose stats-feed yellow target is absent are dropped, mirroring
   the shipped harness (league/CN-SuperLeague/engine/cards/harness.py
   load(): skips rows whose yellow_cards_home/away is empty — target
   absent, never imputed). The dropped count is a measured fact,
   recorded in the manifest; scored n = 240 - dropped.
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
OUTDIR = REPO / "league/improvement_scratch/Q2/rebuilt_inputs/CN-SuperLeague"
REF_CSV = REPO / "league/CN-SuperLeague/data/cn_matches.csv"

sys.path.insert(0, str(REPO / "league/CN-SuperLeague/data"))
import build_data  # noqa: E402

LEAGUE_ID = "120"
SEALED = ["2026"]
EXPECTED_INDEX_SEALED_ROWS = 240  # 30 rounds x 8 matches; last match 2026-11-08


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    csv_path = OUTDIR / "matches_sealed_2026.csv"
    if csv_path.exists():
        raise SystemExit("REFUSED: sealed input already exists (%s) — single build" % csv_path)
    with INDEX.open(encoding="utf-8", newline="") as handle:
        ix = list(csv.DictReader(handle))
    cn = [r for r in ix if r["league_id"] == LEAGUE_ID]
    selected = [r for r in cn if r["season"] in SEALED]
    assert len(selected) == EXPECTED_INDEX_SEALED_ROWS, (
        f"index sealed rows {len(selected)} != frozen {EXPECTED_INDEX_SEALED_ROWS}")
    dates = sorted(r["date"] for r in selected)
    assert dates[0] == "2026-03-06" and dates[-1] == "2026-11-08", (
        f"sealed date range {dates[0]}..{dates[-1]} != frozen 2026-03-06..2026-11-08")

    with REF_CSV.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames)

    out = []
    dropped = []
    for r in sorted(selected, key=lambda x: (x["date"], x["match_id"])):
        with (REPO / r["path"]).open(encoding="utf-8") as handle:
            payload = json.load(handle)
        rec = build_data.build(r, REPO)
        if rec["yellow_cards_home"] is None or rec["yellow_cards_away"] is None:
            dropped.append(rec)
            continue
        out.append(rec)
    assert len(out) + len(dropped) == EXPECTED_INDEX_SEALED_ROWS
    assert len({r["match_id"] for r in out}) == len(out)
    counts = Counter(r["season"] for r in out)
    assert dict(counts) == {"2026": len(out)}, dict(counts)

    OUTDIR.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(out)
    named_ref = sum(1 for r in out if r.get("referee"))
    index_counts = Counter(r["season"] for r in cn)
    lines = ["# CN-SuperLeague sealed input manifest (2026)", "",
             "Status: built (coordinator-implemented; Q2 sealed read, PREREG_SEALED.md)",
             "Source authority: PREREG_SEALED.md (sealed window 2026, n=240, complete).",
             "Payload access: index-selected 2026 rows only; dev rows untouched by this script.",
             "Dropped score-only rows (yellow absent, harness parity): "
             + ("none" if not dropped else ", ".join(f"{r['match_id']}" for r in dropped)) + ".",
             "", "| Season | Warehouse index rows | Rows written |",
             "|---|---:|---:|"]
    for season in sorted(index_counts):
        lines.append(f"| {season} | {index_counts[season]} | {counts.get(season, 0)} |")
    lines += ["",
              f"Sealed rows written: {len(out)} (scored n = {len(out)}; dropped {len(dropped)})",
              f"Named referee on {named_ref}/{len(out)} sealed rows",
              f"SHA-256 (matches_sealed_2026.csv): `{sha256(csv_path)}`",
              "", "Inputs only. No k fit, replay, or verdict was run."]
    (OUTDIR / "MANIFEST_SEALED.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"CN sealed built: {len(out)} rows, dropped score-only {len(dropped)}, named referee {named_ref}, sha256 {sha256(csv_path)}")


if __name__ == "__main__":
    main()
