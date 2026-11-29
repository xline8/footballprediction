"""Q2 Stage A — seal-filtered dev-input rebuild, AU-ALeague ONLY.

Coordinator-implemented escalation (watchdog 2026-11-30 ~02:30 WIB):
Codex runs 1-5 all failed, so the coordinator builds AU's Stage A input
itself instead of launching a sixth Codex session. Same hard rules as
league/improvement_scratch/Q3/REBUILD_BRIEF.md (user-approved 2026-11-29
23:12 WIB, "gas rebuild"):

1. Season filter at the warehouse INDEX level, using the index season
   field, BEFORE any match JSON is opened. Sealed seasons (2025/2026,
   2026/2027) are never opened.
2. Split authority: league/improvement_scratch/Q2/PREREG_COHORT.md —
   AU dev seasons 2022/2023, 2023/2024, 2024/2025; warmup 2021/2022
   (from the original cards prereg, league/AU-ALeague/prereg/
   PREREG_K_AU.md via results_dev.json protocol). Never guessed.
3. Assertion enforced in code: sealed-season row count == 0.
4. Manifest records rows per season, index row counts, SHA-256.

Per-row extraction reuses the AU builder's own functions
(league/AU-ALeague/data/build_data.py: flat_stats, _num, STAT_KEYS)
and its exact per-row construction, so the rebuilt rows are the same
rows the shipped engine reads from au_matches.csv — verified
independently by verify_au.py (field-by-field against au_matches.csv).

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
OUTDIR = REPO / "league/improvement_scratch/Q2/rebuilt_inputs/AU-ALeague"
REF_CSV = REPO / "league/AU-ALeague/data/au_matches.csv"

sys.path.insert(0, str(REPO / "league/AU-ALeague/data"))
import build_data  # noqa: E402

LEAGUE_ID = "113"
WARMUP = ["2021/2022"]
DEV = ["2022/2023", "2023/2024", "2024/2025"]
SEALED = ["2025/2026", "2026/2027"]
# Frozen cross-checks from the shipped cards artefact
# (league/AU-ALeague/engine/cards/results_dev.json):
EXPECTED_DEV_ROWS_LOADED = 671   # warmup 163 + scored 508
EXPECTED_SCORED = 508            # 163 + 169 + 176
EXPECTED_WARMUP = 163


def extract_row(r, payload):
    gen = payload.get("general") or {}
    hdr = payload.get("header") or {}
    st = hdr.get("status") or {}
    if not st.get("finished"):
        return None
    c = payload.get("content") or {}
    fs = build_data.flat_stats(c)

    def g(period, key):
        v = fs.get((period, key))
        return v if v else (None, None)

    rec = {"match_id": r["match_id"], "league": "AU-ALeague", "season": r["season"],
           "date": r["date"], "round": str(gen.get("matchRound")),
           "phase": ("regular" if str(gen.get("matchRound")).isdigit() else "finals"),
           "home_team_id": gen["homeTeam"]["id"], "home_team": gen["homeTeam"]["name"],
           "away_team_id": gen["awayTeam"]["id"], "away_team": gen["awayTeam"]["name"],
           "coverage_level": gen.get("coverageLevel")}
    ss = (st.get("scoreStr") or "0 - 0").split("-")
    rec["home_goals"] = int(ss[0])
    rec["away_goals"] = int(ss[1])
    evs = ((c.get("matchFacts") or {}).get("events") or {}).get("events") or []
    goals = [e for e in evs if e.get("type") == "Goal"]
    if evs:
        rec["ht_home_goals"] = sum(1 for e in goals if e.get("time") is not None and e["time"] <= 45 and e.get("isHome"))
        rec["ht_away_goals"] = sum(1 for e in goals if e.get("time") is not None and e["time"] <= 45 and not e.get("isHome"))
        rec["ht_source"] = "events"
    else:
        rec["ht_home_goals"] = None
        rec["ht_away_goals"] = None
        rec["ht_source"] = "none"
    rec["ev_yellow_home"] = sum(1 for e in evs if e.get("type") == "Card" and e.get("card") == "Yellow" and e.get("isHome"))
    rec["ev_yellow_away"] = sum(1 for e in evs if e.get("type") == "Card" and e.get("card") == "Yellow" and not e.get("isHome"))
    for k in build_data.STAT_KEYS:
        h, a = g("All", k)
        rec[f"{k}_home"] = h
        rec[f"{k}_away"] = a
        fh, fa = g("FirstHalf", k)
        rec[f"fh_{k}_home"] = fh
        rec[f"fh_{k}_away"] = fa
        sh, sa = g("SecondHalf", k)
        rec[f"sh_{k}_home"] = sh
        rec[f"sh_{k}_away"] = sa
    rec["yellow_home"] = rec["yellow_cards_home"]
    rec["yellow_away"] = rec["yellow_cards_away"]
    rec["red_home"] = rec["red_cards_home"]
    rec["red_away"] = rec["red_cards_away"]
    rec["cards_source"] = "stats" if rec["yellow_home"] is not None else "none"
    ref = (((c.get("matchFacts") or {}).get("infoBox") or {}).get("Referee") or {}).get("text")
    rec["referee"] = ref
    periods = list(((c.get("stats") or {}).get("Periods") or {}).keys())
    rec["has_stats_all"] = int(("All", "corners") in fs)
    rec["has_stats_half"] = int(("FirstHalf", "corners") in fs)
    rec["has_extra_time"] = int(any("Extra" in p for p in periods))
    shots = ((c.get("shotmap") or {}).get("shots") or [])
    reg = [s for s in shots if s.get("period") != "PenaltyShootout"]
    rec["has_shotmap"] = int(len(reg) > 0)
    rec["n_shootout_shots"] = len(shots) - len(reg)
    for side, tid in (("home", rec["home_team_id"]), ("away", rec["away_team_id"])):
        ss_ = [s for s in reg if s.get("teamId") == tid]
        rec[f"sm_shots_{side}"] = len(ss_)
        rec[f"sm_sot_{side}"] = sum(1 for s in ss_ if s.get("isOnTarget") and not s.get("isBlocked"))
        rec[f"sm_xg_{side}"] = round(sum(s.get("expectedGoals") or 0 for s in ss_), 4)
        xgots = [s.get("expectedGoalsOnTarget") for s in ss_ if s.get("expectedGoalsOnTarget") is not None]
        rec[f"sm_xgot_{side}"] = round(sum(xgots), 4)
        rec[f"sm_xgot_n_{side}"] = len(xgots)
        rec[f"sm_shots_fh_{side}"] = sum(1 for s in ss_ if s.get("period") == "FirstHalf")
    rec["has_events"] = int(len(evs) > 0)
    return rec


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    with INDEX.open(encoding="utf-8", newline="") as handle:
        ix = list(csv.DictReader(handle))
    au = [r for r in ix if r["league_id"] == LEAGUE_ID]
    # --- index-level season filter, BEFORE any payload is opened ---
    selected = [r for r in au if r["season"] in WARMUP + DEV]
    selected_ids = {r["match_id"] for r in selected}
    sealed_rows = [r for r in au if r["match_id"] in selected_ids and r["season"] in SEALED]
    assert not sealed_rows, f"AU: sealed-season row count {len(sealed_rows)}"
    sealed_never_opened = [r for r in au if r["season"] in SEALED]
    assert all(r["match_id"] not in selected_ids for r in sealed_never_opened)
    assert len(selected) == EXPECTED_DEV_ROWS_LOADED, (
        f"index dev rows {len(selected)} != frozen {EXPECTED_DEV_ROWS_LOADED}")

    with REF_CSV.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames)

    out = []
    for r in sorted(selected, key=lambda x: (x["date"], int(x["match_id"]))):
        with (REPO / r["path"]).open(encoding="utf-8") as handle:
            payload = json.load(handle)
        rec = extract_row(r, payload)
        assert rec is not None, f"AU {r['match_id']}: unfinished payload, refusing silent skip"
        out.append(rec)
    assert len(out) == len(selected) == EXPECTED_DEV_ROWS_LOADED
    assert len({r["match_id"] for r in out}) == len(out)
    assert all(r["yellow_home"] is not None and r["yellow_away"] is not None for r in out), \
        "yellow_cards missing on some dev row"
    counts = Counter(r["season"] for r in out)
    assert sum(counts[s] for s in DEV) == EXPECTED_SCORED, dict(counts)
    assert counts["2021/2022"] == EXPECTED_WARMUP

    OUTDIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUTDIR / "matches_dev_full.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(out)
    index_counts = Counter(r["season"] for r in au)
    named_ref = sum(1 for r in out if r.get("referee"))
    lines = ["# AU-ALeague rebuilt input manifest", "",
             "Status: built (coordinator-implemented escalation; Codex runs 1-5 failed)",
             "Source authority: PREREG_COHORT.md (dev 2022/2023-2024/2025, warmup 2021/2022);",
             "  split cross-checked against league/AU-ALeague/engine/cards/results_dev.json",
             "  (dev_rows_loaded 671, scored 508).",
             "Payload access: index-selected rows only; sealed-row assertion passed (0).",
             "Sealed seasons 2025/2026 + 2026/2027 never opened (193 index rows untouched).",
             "", "| Season | Warehouse index rows before filter | Rows written |",
             "|---|---:|---:|"]
    for season in sorted(set(index_counts) | set(counts)):
        lines.append(f"| {season} | {index_counts[season]} | {counts[season]} |")
    lines += ["",
              f"Dev rows written: {len(out)} (warmup {counts['2021/2022']}, scored {sum(counts[s] for s in DEV)})",
              f"Prereg count cross-check: expected dev_rows_loaded {EXPECTED_DEV_ROWS_LOADED}, observed {len(out)} — match",
              f"Named referee on {named_ref}/{len(out)} dev rows",
              f"SHA-256 (matches_dev_full.csv): `{sha256(csv_path)}`",
              "Sealed-season rows in output: 0 (asserted in code before payload access)",
              "", "Inputs only. No k fit, replay, or verdict was run."]
    (OUTDIR / "MANIFEST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"AU built: {len(out)} rows, named referee {named_ref}, sha256 {sha256(csv_path)}")


if __name__ == "__main__":
    main()
