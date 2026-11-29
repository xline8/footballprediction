"""Build the seal-filtered Q2 Stage A input for KR-KLeague1 only."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
INDEX = REPO / "data_enrichment/fotmob_world_index.csv"
OUTDIR = REPO / "league/improvement_scratch/Q2/rebuilt_inputs/KR-KLeague1"
REF_CSV = REPO / "league/KR-KLeague1/data/kr_matches.csv"
sys.path.insert(0, str(REPO / "league/KR-KLeague1/data"))
import build_data  # noqa: E402

LEAGUE_ID = "9080"
WARMUP = ["2021"]
DEV = ["2022", "2023", "2024"]
SEALED = ["2025", "2026"]
EXPECTED = {"2021": 228, "2022": 228, "2023": 228, "2024": 228}


def extract_row(index_row, payload):
    gen = payload.get("general") or {}
    status = (payload.get("header") or {}).get("status") or {}
    if not status.get("finished"):
        return None
    content = payload.get("content") or {}
    stats = build_data.flat_stats(content)

    def get_stat(period, key):
        return stats.get((period, key)) or (None, None)

    match_round = str(gen.get("matchRound"))
    rec = {
        "match_id": index_row["match_id"], "league": "KR-KLeague1",
        "season": index_row["season"], "date": index_row["date"],
        "round": match_round,
        "phase": "split" if match_round.isdigit() and int(match_round) >= 34 else "regular",
        "home_team_id": gen["homeTeam"]["id"], "home_team": gen["homeTeam"]["name"],
        "away_team_id": gen["awayTeam"]["id"], "away_team": gen["awayTeam"]["name"],
        "coverage_level": gen.get("coverageLevel"),
    }
    score = (status.get("scoreStr") or "0 - 0").split("-")
    rec["home_goals"], rec["away_goals"] = int(score[0]), int(score[1])
    events = (((content.get("matchFacts") or {}).get("events") or {}).get("events") or [])
    goals = [e for e in events if e.get("type") == "Goal"]
    if events:
        rec["ht_home_goals"] = sum(1 for e in goals if e.get("time") is not None and e["time"] <= 45 and e.get("isHome"))
        rec["ht_away_goals"] = sum(1 for e in goals if e.get("time") is not None and e["time"] <= 45 and not e.get("isHome"))
        rec["ht_source"] = "events"
    else:
        rec["ht_home_goals"] = rec["ht_away_goals"] = None
        rec["ht_source"] = "none"
    rec["ev_yellow_home"] = sum(1 for e in events if e.get("type") == "Card" and e.get("card") == "Yellow" and e.get("isHome"))
    rec["ev_yellow_away"] = sum(1 for e in events if e.get("type") == "Card" and e.get("card") == "Yellow" and not e.get("isHome"))
    for key in build_data.STAT_KEYS:
        for period, prefix in (("All", ""), ("FirstHalf", "fh_"), ("SecondHalf", "sh_")):
            home, away = get_stat(period, key)
            rec[f"{prefix}{key}_home"] = home
            rec[f"{prefix}{key}_away"] = away
    rec["yellow_home"] = rec["ev_yellow_home"] if events else rec["yellow_cards_home"]
    rec["yellow_away"] = rec["ev_yellow_away"] if events else rec["yellow_cards_away"]
    rec["red_home"], rec["red_away"] = rec["red_cards_home"], rec["red_cards_away"]
    rec["cards_source"] = "events" if events else ("stats" if rec["yellow_cards_home"] is not None else "none")
    rec["referee"] = ((((content.get("matchFacts") or {}).get("infoBox") or {}).get("Referee") or {}).get("text"))
    period_blocks = ((content.get("stats") or {}).get("Periods") or {})
    rec["has_stats_all"] = int("All" in period_blocks)
    rec["has_stats_half"] = int("FirstHalf" in period_blocks and period_blocks.get("FirstHalf") is not None)
    rec["has_extra_time"] = int(any("Extra" in p for p in period_blocks))
    shots = ((content.get("shotmap") or {}).get("shots") or [])
    regulation = [s for s in shots if s.get("period") != "PenaltyShootout"]
    rec["has_shotmap"] = int(bool(regulation))
    rec["n_shootout_shots"] = len(shots) - len(regulation)
    for side, team_id in (("home", rec["home_team_id"]), ("away", rec["away_team_id"])):
        side_shots = [s for s in regulation if s.get("teamId") == team_id]
        rec[f"sm_shots_{side}"] = len(side_shots)
        rec[f"sm_sot_{side}"] = sum(1 for s in side_shots if s.get("isOnTarget") and not s.get("isBlocked"))
        rec[f"sm_xg_{side}"] = round(sum(s.get("expectedGoals") or 0 for s in side_shots), 4)
        xgots = [s.get("expectedGoalsOnTarget") for s in side_shots if s.get("expectedGoalsOnTarget") is not None]
        rec[f"sm_xgot_{side}"] = round(sum(xgots), 4)
        rec[f"sm_xgot_n_{side}"] = len(xgots)
        rec[f"sm_shots_fh_{side}"] = sum(1 for s in side_shots if s.get("period") == "FirstHalf")
    rec["has_events"] = int(bool(events))
    return rec


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    with INDEX.open(encoding="utf-8", newline="") as handle:
        league_rows = [r for r in csv.DictReader(handle) if r["league_id"] == LEAGUE_ID]
    selected = [r for r in league_rows if r["season"] in WARMUP + DEV]
    selected_ids = {r["match_id"] for r in selected}
    sealed_ids = {r["match_id"] for r in league_rows if r["season"] in SEALED}
    assert not selected_ids & sealed_ids
    assert Counter(r["season"] for r in selected) == Counter(EXPECTED)

    with REF_CSV.open(encoding="utf-8", newline="") as handle:
        fields = list(csv.DictReader(handle).fieldnames or [])
    output = []
    for index_row in sorted(selected, key=lambda r: (r["date"], r["match_id"])):
        with (REPO / index_row["path"]).open(encoding="utf-8") as handle:
            rec = extract_row(index_row, json.load(handle))
        assert rec is not None, f"unfinished selected payload {index_row['match_id']}"
        output.append(rec)
    counts = Counter(r["season"] for r in output)
    assert dict(counts) == EXPECTED
    assert len(output) == 912 and len({r["match_id"] for r in output}) == 912
    assert not any(r["season"] in SEALED for r in output)

    OUTDIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUTDIR / "matches_dev_full.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output)
    named = sum(1 for r in output if r.get("referee"))
    manifest = [
        "# KR-KLeague1 rebuilt input manifest", "",
        "Source authority: PREREG_COHORT.md and PREREG_K_KR.md.",
        "Payload access: index-selected 2021-2024 rows only; sealed seasons 2025 and 2026 never opened.", "",
        "| Season | Rows written | Role |", "|---|---:|---|",
        "| 2021 | 228 | warmup |", "| 2022 | 228 | scored |",
        "| 2023 | 228 | scored |", "| 2024 | 228 | scored |", "",
        "Total rows: 912", "Warmup rows: 228", "Scored rows: 684",
        f"Referee-named rows: {named}",
        f"SHA-256 (matches_dev_full.csv): `{sha256(csv_path)}`",
        "Field-identical mismatches against kr_matches.csv: pending independent verification",
        "Sealed-season rows in output: 0", "",
        "Inputs only. No fitting, replay, or verdict was run.",
    ]
    (OUTDIR / "MANIFEST.md").write_text("\n".join(manifest) + "\n", encoding="utf-8")
    print(f"KR built: rows={len(output)} warmup=228 scored=684 named_referee={named} sha256={sha256(csv_path)}")


if __name__ == "__main__":
    main()
