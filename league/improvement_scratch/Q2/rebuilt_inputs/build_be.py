"""Q2 Stage A — seal-filtered dev-input rebuild, BE-FirstDivisionA ONLY.

Coordinator-implemented (watchdog 2026-11-30 ~04:30 WIB), following the
proven AU pattern (league/improvement_scratch/Q2/rebuilt_inputs/build_au.py):
Codex runs 1-5 all failed, so the coordinator builds BE's Stage A input
itself instead of launching a sixth Codex session. Same hard rules as
league/improvement_scratch/Q3/REBUILD_BRIEF.md (user-approved 2026-11-29
23:12 WIB, "gas rebuild"):

1. Season filter at the warehouse INDEX level, using the index season
   field, BEFORE any match JSON is opened. Sealed seasons (2025/2026,
   2026/2027) are never opened.
2. Split authority: league/improvement_scratch/Q2/PREREG_COHORT.md —
   BE dev seasons 2022/2023, 2023/2024, 2024/2025; warmup 2021/2022
   (from the original cards prereg, league/BE-FirstDivisionA/prereg/
   PREREG_K_BE.md via results_dev.json protocol). Never guessed.
3. Assertion enforced in code: sealed-season row count == 0.
4. Manifest records rows per season, index row counts, SHA-256.

Per-row extraction replicates the BE builder's own main()
(league/BE-FirstDivisionA/data/build_data.py) exactly — including the
playoff phase rule, league_name_raw, ev_red_/ev_yellowred_ columns, the
events fallback for stats-less yellows, and the score-only nulling rule
(no events + no shotmap -> stats fields nulled, yellow None). Rows with
yellow None are then dropped, mirroring the shipped harness
(league/BE-FirstDivisionA/engine/cards/harness.py load(): skips rows
whose yellow_home/yellow_away is empty — target absent, never imputed).
Frozen cross-check: index dev rows 1286, minus 2 score-only rows
(1 warmup 2021/2022, 1 scored 2023/2024) = 1284 loaded rows, scored 955.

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
OUTDIR = REPO / "league/improvement_scratch/Q2/rebuilt_inputs/BE-FirstDivisionA"
REF_CSV = REPO / "league/BE-FirstDivisionA/data/be_matches.csv"

sys.path.insert(0, str(REPO / "league/BE-FirstDivisionA/data"))
import build_data  # noqa: E402

LEAGUE_ID = "40"
WARMUP = ["2021/2022"]
DEV = ["2022/2023", "2023/2024", "2024/2025"]
SEALED = ["2025/2026", "2026/2027"]
# Frozen cross-checks from the shipped cards artefact
# (league/BE-FirstDivisionA/engine/cards/results_dev.json):
EXPECTED_INDEX_DEV_ROWS = 1286  # 330 + 330 + 313 + 313
EXPECTED_WRITTEN = 1284         # minus 2 score-only rows (yellow absent)
EXPECTED_SCORED = 955           # 330 + 312 + 313
EXPECTED_PER_SEASON = {"2021/2022": 329, "2022/2023": 330,
                       "2023/2024": 312, "2024/2025": 313}
EXPECTED_SCORE_ONLY = 2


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

    league_name = gen.get("leagueName") or ""
    rec = {"match_id": r["match_id"], "league": "BE-FirstDivisionA", "season": r["season"],
           "date": r["date"], "round": str(gen.get("matchRound")),
           "phase": ("playoff_championship" if "Championship" in league_name
                     else "playoff_relegation" if "Relegation" in league_name
                     else "playoff_final" if league_name.rstrip().endswith("ECL Playoff")
                     else "playoff_europe" if ("ECL" in league_name or "Conference League" in league_name)
                     else "regular"),
           "league_name_raw": gen.get("leagueName"),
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
    rec["ev_red_home"] = sum(1 for e in evs if e.get("type") == "Card" and e.get("card") in ("Red", "YellowRed") and e.get("isHome"))
    rec["ev_red_away"] = sum(1 for e in evs if e.get("type") == "Card" and e.get("card") in ("Red", "YellowRed") and not e.get("isHome"))
    rec["ev_yellowred_home"] = sum(1 for e in evs if e.get("type") == "Card" and e.get("card") == "YellowRed" and e.get("isHome"))
    rec["ev_yellowred_away"] = sum(1 for e in evs if e.get("type") == "Card" and e.get("card") == "YellowRed" and not e.get("isHome"))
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
    if rec["yellow_home"] is None:  # stats feed lacks the cards block; events carry the cards
        rec["yellow_home"] = float(rec["ev_yellow_home"])
        rec["yellow_away"] = float(rec["ev_yellow_away"])
        rec["cards_source"] = "events"
    else:
        rec["cards_source"] = "stats"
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
    if not rec["has_events"] and not rec["has_shotmap"]:
        # Score-only match: the stats feed is a stub or null, the event
        # feed is empty and there is no shotmap — only the score is real.
        # Null every stats-derived field; targets are absent, never zero.
        for k in build_data.STAT_KEYS:
            for pfx in ("", "fh_", "sh_"):
                rec[f"{pfx}{k}_home"] = None
                rec[f"{pfx}{k}_away"] = None
        rec["yellow_home"] = None
        rec["yellow_away"] = None
        rec["red_home"] = None
        rec["red_away"] = None
        rec["cards_source"] = "none"
        for side in ("home", "away"):
            for f_ in ("sm_shots_", "sm_sot_", "sm_xg_", "sm_xgot_", "sm_xgot_n_", "sm_shots_fh_"):
                rec[f"{f_}{side}"] = None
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
    be = [r for r in ix if r["league_id"] == LEAGUE_ID]
    # --- index-level season filter, BEFORE any payload is opened ---
    selected = [r for r in be if r["season"] in WARMUP + DEV]
    selected_ids = {r["match_id"] for r in selected}
    sealed_rows = [r for r in be if r["match_id"] in selected_ids and r["season"] in SEALED]
    assert not sealed_rows, f"BE: sealed-season row count {len(sealed_rows)}"
    sealed_never_opened = [r for r in be if r["season"] in SEALED]
    assert all(r["match_id"] not in selected_ids for r in sealed_never_opened)
    assert len(selected) == EXPECTED_INDEX_DEV_ROWS, (
        f"index dev rows {len(selected)} != frozen {EXPECTED_INDEX_DEV_ROWS}")

    with REF_CSV.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames)

    out = []
    dropped = []
    for r in sorted(selected, key=lambda x: (x["date"], int(x["match_id"]))):
        with (REPO / r["path"]).open(encoding="utf-8") as handle:
            payload = json.load(handle)
        rec = extract_row(r, payload)
        assert rec is not None, f"BE {r['match_id']}: unfinished payload, refusing silent skip"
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
    index_counts = Counter(r["season"] for r in be)
    named_ref = sum(1 for r in out if r.get("referee"))
    lines = ["# BE-FirstDivisionA rebuilt input manifest", "",
             "Status: built (coordinator-implemented; AU pattern, Codex runs 1-5 failed)",
             "Source authority: PREREG_COHORT.md (dev 2022/2023-2024/2025, warmup 2021/2022);",
             "  split cross-checked against league/BE-FirstDivisionA/engine/cards/results_dev.json",
             "  (dev_rows_loaded 1284, scored 955).",
             "Payload access: index-selected rows only; sealed-row assertion passed (0).",
             "Sealed seasons 2025/2026 + 2026/2027 never opened (426 index rows untouched).",
             "Dropped score-only rows (yellow absent, harness parity): "
             + ", ".join(f"{r['match_id']} ({r['season']})" for r in dropped) + ".",
             "", "| Season | Warehouse index rows before filter | Rows written |",
             "|---|---:|---:|"]
    for season in sorted(set(index_counts) | set(counts)):
        lines.append(f"| {season} | {index_counts[season]} | {counts[season]} |")
    lines += ["",
              f"Dev rows written: {len(out)} (warmup {counts['2021/2022']}, scored {sum(counts[s] for s in DEV)})",
              f"Prereg count cross-check: expected dev_rows_loaded {EXPECTED_WRITTEN}, observed {len(out)} — match",
              f"Named referee on {named_ref}/{len(out)} dev rows",
              f"SHA-256 (matches_dev_full.csv): `{sha256(csv_path)}`",
              "Sealed-season rows in output: 0 (asserted in code before payload access)",
              "", "Inputs only. No k fit, replay, or verdict was run."]
    (OUTDIR / "MANIFEST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"BE built: {len(out)} rows, dropped score-only {len(dropped)}, named referee {named_ref}, sha256 {sha256(csv_path)}")


if __name__ == "__main__":
    main()
