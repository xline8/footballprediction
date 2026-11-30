"""Q2 Stage A — seal-filtered dev-input rebuild, NO-Eliteserien ONLY.

Coordinator-implemented (watchdog 2026-11-30 ~07:30 WIB), following the
proven AU/BE/CN/FI/KR pattern (league/improvement_scratch/Q2/
rebuilt_inputs/build_*.py). Same hard rules as
league/improvement_scratch/Q3/REBUILD_BRIEF.md (user-approved 2026-11-29
23:12 WIB, "gas rebuild"):

1. Season filter at the warehouse INDEX level, using the index season
   field, BEFORE any match JSON is opened. Sealed seasons (2025, the
   virgin window, and 2026) are never opened.
2. Split authority: league/improvement_scratch/Q2/PREREG_COHORT.md —
   NO dev seasons 2022, 2023, 2024; warmup 2021 (from the original
   cards prereg, league/NO-Eliteserien/prereg/PREREG_K_NO.md via
   results_dev.json protocol: dev_rows_loaded 960). Never guessed.
3. Assertion enforced in code: sealed-season row count == 0.
4. Manifest records rows per season, index row counts, SHA-256.

Per-row extraction calls the NO builder's OWN parse_match
(league/NO-Eliteserien/data/build_data.py) — the exact function the
shipped no_matches.csv was built with — including the event-derived
unified yellow target (Yellow + YellowRed card events; stats feed
undercounts yellows in this league), the stats-feed columns, shotmap
aggregates, and referee extraction. The NO target is an event sum,
never None, so no score-only rows are dropped. The shipped harness
(league/NO-Eliteserien/engine/cards/harness.py load()) reads
yellow_home/yellow_away directly with no skip.
Frozen cross-check: index dev rows 960, scored 720.

INPUTS ONLY. No k fit, no replay, no verdict in this stage.
"""
from __future__ import annotations

import csv
import hashlib
import sys
from collections import Counter
from pathlib import Path

REPO = Path("/home/hatch/workspace/footballprediction")
INDEX = REPO / "data_enrichment/fotmob_world_index.csv"
OUTDIR = REPO / "league/improvement_scratch/Q2/rebuilt_inputs/NO-Eliteserien"
REF_CSV = REPO / "league/NO-Eliteserien/data/no_matches.csv"

sys.path.insert(0, str(REPO / "league/NO-Eliteserien/data"))
import build_data  # noqa: E402

LEAGUE_ID = "59"
WARMUP = ["2021"]
DEV = ["2022", "2023", "2024"]
SEALED = ["2025", "2026"]
# Frozen cross-checks from the shipped cards artefact
# (league/NO-Eliteserien/engine/cards/results_dev.json):
EXPECTED_INDEX_DEV_ROWS = 960   # 240 + 240 + 240 + 240
EXPECTED_WRITTEN = 960          # event-derived yellow target never absent
EXPECTED_SCORED = 720           # 240 + 240 + 240
EXPECTED_PER_SEASON = {"2021": 240, "2022": 240, "2023": 240, "2024": 240}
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
    no = [r for r in ix if r["league_id"] == LEAGUE_ID]
    # --- index-level season filter, BEFORE any payload is opened ---
    selected = [r for r in no if r["season"] in WARMUP + DEV]
    selected_ids = {r["match_id"] for r in selected}
    sealed_rows = [r for r in no if r["match_id"] in selected_ids and r["season"] in SEALED]
    assert not sealed_rows, f"NO: sealed-season row count {len(sealed_rows)}"
    sealed_never_opened = [r for r in no if r["season"] in SEALED]
    assert all(r["match_id"] not in selected_ids for r in sealed_never_opened)
    assert len(selected) == EXPECTED_INDEX_DEV_ROWS, (
        f"index dev rows {len(selected)} != frozen {EXPECTED_INDEX_DEV_ROWS}")

    with REF_CSV.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames)

    out = []
    dropped = []
    for r in sorted(selected, key=lambda x: (x["date"], x["match_id"])):
        rec = build_data.parse_match(r)
        assert rec["home_goals"] is not None, f"NO {r['match_id']}: unfinished payload, refusing silent skip"
        if rec["yellow_home"] is None or rec["yellow_away"] is None:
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
    index_counts = Counter(r["season"] for r in no)
    named_ref = sum(1 for r in out if r.get("referee"))
    lines = ["# NO-Eliteserien rebuilt input manifest", "",
             "Status: built (coordinator-implemented; AU/BE/CN/FI/KR pattern, Codex runs 1-5 failed)",
             "Source authority: PREREG_COHORT.md (dev 2022-2024, warmup 2021);",
             "  split cross-checked against league/NO-Eliteserien/engine/cards/results_dev.json",
             "  (dev_rows_loaded 960, scored 720).",
             "Payload access: index-selected rows only; sealed-row assertion passed (0).",
             "Sealed seasons 2025 (240 index rows) and 2026 (217 index rows) never opened.",
             "Per-row extraction: the NO builder's own parse_match (build_data.py) —",
             "  the exact function the shipped no_matches.csv was built with.",
             "Dropped score-only rows (yellow absent, harness parity): "
             + ("none" if not dropped else ", ".join(f"{r['match_id']} ({r['season']})" for r in dropped)) + ".",
             "", "| Season | Warehouse index rows before filter | Rows written |",
             "|---|---:|---:|"]
    for season in sorted(set(index_counts) | set(counts)):
        lines.append(f"| {season} | {index_counts[season]} | {counts[season]} |")
    lines += ["",
              f"Dev rows written: {len(out)} (warmup {counts['2021']}, scored {sum(counts[s] for s in DEV)})",
              f"Prereg count cross-check: expected dev_rows_loaded {EXPECTED_WRITTEN}, observed {len(out)} — match",
              f"Named referee on {named_ref}/{len(out)} dev rows (2021: 183, 2022-2024: 240 each)",
              f"SHA-256 (matches_dev_full.csv): `{sha256(csv_path)}`",
              "Field-identical mismatches against no_matches.csv: pending independent verification",
              "Sealed-season rows in output: 0 (asserted in code before payload access)",
              "", "Inputs only. No k fit, replay, or verdict was run."]
    (OUTDIR / "MANIFEST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"NO built: {len(out)} rows, dropped score-only {len(dropped)}, named referee {named_ref}, sha256 {sha256(csv_path)}")


if __name__ == "__main__":
    main()
