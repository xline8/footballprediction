"""Q2 Stage A — seal-filtered dev-input rebuild, CN-SuperLeague ONLY.

Coordinator-implemented (watchdog 2026-11-30 ~05:35 WIB), following the
proven AU/BE pattern (league/improvement_scratch/Q2/rebuilt_inputs/
build_au.py, build_be.py). Same hard rules as
league/improvement_scratch/Q3/REBUILD_BRIEF.md (user-approved 2026-11-29
23:12 WIB, "gas rebuild"):

1. Season filter at the warehouse INDEX level, using the index season
   field, BEFORE any match JSON is opened. Sealed season (2026, the
   virgin window) is never opened. Excluded eras 2021/2022 are never
   opened either (era restriction, PREREG_K_CN.md: fits use 2023+ only).
2. Split authority: league/improvement_scratch/Q2/PREREG_COHORT.md —
   CN dev seasons 2024, 2025; warmup 2023 (from the original cards
   prereg, league/CN-SuperLeague/prereg/PREREG_K_CN.md via
   results_dev.json protocol). Never guessed.
3. Assertion enforced in code: sealed-season row count == 0.
4. Manifest records rows per season, index row counts, SHA-256.

Per-row extraction calls the CN builder's own build()
(league/CN-SuperLeague/data/build_data.py) exactly — the same code
that wrote the frozen cn_matches.csv. Rows whose stats-feed yellow
target is absent are dropped, mirroring the shipped harness
(league/CN-SuperLeague/engine/cards/harness.py load(): skips rows
whose yellow_cards_home/away is empty — target absent, never imputed).
Frozen cross-check: index dev rows 720, scored 480.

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
WARMUP = ["2023"]
DEV = ["2024", "2025"]
SEALED = ["2026"]
# Frozen cross-checks from the shipped cards artefact
# (league/CN-SuperLeague/engine/cards/results_dev.json):
EXPECTED_INDEX_DEV_ROWS = 720   # 240 + 240 + 240
EXPECTED_WRITTEN = 720          # no score-only rows (yellow target present on all dev rows)
EXPECTED_SCORED = 480           # 240 + 240
EXPECTED_PER_SEASON = {"2023": 240, "2024": 240, "2025": 240}
EXPECTED_SCORE_ONLY = 0


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    with INDEX.open(encoding="utf-8", newline="") as handle:
        ix = list(csv.DictReader(handle))
    cn = [r for r in ix if r["league_id"] == LEAGUE_ID]
    # --- index-level season filter, BEFORE any payload is opened ---
    selected = [r for r in cn if r["season"] in WARMUP + DEV]
    selected_ids = {r["match_id"] for r in selected}
    sealed_rows = [r for r in cn if r["match_id"] in selected_ids and r["season"] in SEALED]
    assert not sealed_rows, f"CN: sealed-season row count {len(sealed_rows)}"
    sealed_never_opened = [r for r in cn if r["season"] in SEALED]
    assert all(r["match_id"] not in selected_ids for r in sealed_never_opened)
    assert len(selected) == EXPECTED_INDEX_DEV_ROWS, (
        f"index dev rows {len(selected)} != frozen {EXPECTED_INDEX_DEV_ROWS}")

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
            # Score-only row: the shipped harness drops it (target absent).
            dropped.append(rec)
            continue
        out.append(rec)
    assert len(dropped) == EXPECTED_SCORE_ONLY, f"dropped score-only {len(dropped)}"
    assert len(out) == EXPECTED_WRITTEN, f"written {len(out)} != frozen {EXPECTED_WRITTEN}"
    assert len({r["match_id"] for r in out}) == len(out)
    counts = Counter(r["season"] for r in out)
    assert dict(counts) == EXPECTED_PER_SEASON, dict(counts)
    assert sum(counts[s] for s in DEV) == EXPECTED_SCORED, dict(counts)

    OUTDIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUTDIR / "matches_dev_full.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(out)
    index_counts = Counter(r["season"] for r in cn)
    named_ref = sum(1 for r in out if r.get("referee"))
    lines = ["# CN-SuperLeague rebuilt input manifest", "",
             "Status: built (coordinator-implemented; AU/BE pattern, Codex runs 1-5 failed)",
             "Source authority: PREREG_COHORT.md (dev 2024-2025, warmup 2023);",
             "  split cross-checked against league/CN-SuperLeague/engine/cards/results_dev.json",
             "  (dev_rows_loaded 720, scored 480).",
             "Payload access: index-selected rows only; sealed-row assertion passed (0).",
             "Sealed season 2026 never opened (240 index rows untouched).",
             "Excluded eras 2021/2022 never opened (482 index rows untouched).",
             "Dropped score-only rows (yellow absent, harness parity): "
             + ("none" if not dropped else ", ".join(f"{r['match_id']} ({r['season']})" for r in dropped)) + ".",
             "", "| Season | Warehouse index rows before filter | Rows written |",
             "|---|---:|---:|"]
    for season in sorted(set(index_counts) | set(counts)):
        lines.append(f"| {season} | {index_counts[season]} | {counts[season]} |")
    lines += ["",
              f"Dev rows written: {len(out)} (warmup {counts['2023']}, scored {sum(counts[s] for s in DEV)})",
              f"Prereg count cross-check: expected dev_rows_loaded {EXPECTED_WRITTEN}, observed {len(out)} — match",
              f"Named referee on {named_ref}/{len(out)} dev rows",
              f"SHA-256 (matches_dev_full.csv): `{sha256(csv_path)}`",
              "Sealed-season rows in output: 0 (asserted in code before payload access)",
              "", "Inputs only. No k fit, replay, or verdict was run."]
    (OUTDIR / "MANIFEST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"CN built: {len(out)} rows, dropped score-only {len(dropped)}, named referee {named_ref}, sha256 {sha256(csv_path)}")


if __name__ == "__main__":
    main()
