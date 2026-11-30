"""Q2 Stage A — seal-filtered dev-input rebuild, SE-Superettan ONLY.

Coordinator-implemented (watchdog 2026-11-30 ~08:00 WIB), following the
proven AU/BE/CN/FI/KR/NO pattern (league/improvement_scratch/Q2/
rebuilt_inputs/build_*.py). Same hard rules as
league/improvement_scratch/Q3/REBUILD_BRIEF.md (user-approved 2026-11-29
23:12 WIB, "gas rebuild"):

1. Season filter at the warehouse INDEX level, using the index season
   field, BEFORE any match JSON is opened. The sealed season (2026,
   the virgin window) is never opened.
2. Split authority: league/improvement_scratch/Q2/PREREG_COHORT.md —
   SE dev seasons 2022, 2023, 2024, 2025; warmup 2021 (from the
   original cards prereg, league/SE-Superettan/prereg/PREREG_K_SE2.md
   via results_dev.json protocol: dev_rows_loaded 1200). Never guessed.
3. Assertion enforced in code: sealed-season row count == 0.
4. Manifest records rows per season, index row counts, SHA-256.

Per-row extraction replicates the SE builder's OWN main() row block
(league/SE-Superettan/data/build_data.py — it has no parse_match
function; the block is copied verbatim, with STAT_KEYS / flat_stats /
_num imported from the builder itself) — including the event-derived
unified yellow target (Yellow + YellowRed card events; the stats feed
carries NO card keys in this league) and referee extraction from
matchFacts.infoBox.Referee.text.

KNOWN FACT (frozen in the per-league prereg before this build ran):
referee names are EMPTY in all 1,440 payloads — the builder docstring,
the original prereg ("NO X8 arm: referee names are empty in
1,440/1,440 payloads"), results_dev.json referee_coverage (0.0 in
every season), and the shipped se2_matches.csv (0 named referees in
1,440 rows) all agree. The Q2 referee factor is therefore 1.0 on
every dev row at every k; Stage B will measure exactly that. This
build changes nothing about the fact — it only re-derives the dev
input under seal.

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
OUTDIR = REPO / "league/improvement_scratch/Q2/rebuilt_inputs/SE-Superettan"
REF_CSV = REPO / "league/SE-Superettan/data/se2_matches.csv"

sys.path.insert(0, str(REPO / "league/SE-Superettan/data"))
import build_data  # noqa: E402  (helpers only: STAT_KEYS / flat_stats / _num)

LEAGUE_ID = "168"
WARMUP = ["2021"]
DEV = ["2022", "2023", "2024", "2025"]
SEALED = ["2026"]
# Frozen cross-checks from the shipped cards artefact
# (league/SE-Superettan/engine/cards/results_dev.json):
EXPECTED_INDEX_DEV_ROWS = 1200  # 240 x 5
EXPECTED_WRITTEN = 1200         # event-derived yellow target never absent
EXPECTED_SCORED = 960           # 240 x 4
EXPECTED_PER_SEASON = {"2021": 240, "2022": 240, "2023": 240, "2024": 240, "2025": 240}
EXPECTED_SCORE_ONLY = 0
EXPECTED_UNFINISHED_SKIPPED = 0


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_row(r, d):
    """Verbatim copy of the per-row block of build_data.main()."""
    gen = d.get("general") or {}
    hdr = d.get("header") or {}
    st = hdr.get("status") or {}
    c = d.get("content") or {}
    fs = build_data.flat_stats(c)

    def g(period, key):
        v = fs.get((period, key))
        return v if v else (None, None)

    rec = {"match_id": r["match_id"], "league": "SE-Superettan", "season": r["season"],
           "date": r["date"], "round": str(gen.get("matchRound")),
           "phase": "regular",
           "home_team_id": gen["homeTeam"]["id"], "home_team": gen["homeTeam"]["name"],
           "away_team_id": gen["awayTeam"]["id"], "away_team": gen["awayTeam"]["name"],
           "coverage_level": gen.get("coverageLevel")}
    ss = (st.get("scoreStr") or "0 - 0").split("-")
    rec["home_goals"] = int(ss[0])
    rec["away_goals"] = int(ss[1])
    # HT from events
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
    rec["ev_yellow_home"] = sum(1 for e in evs if e.get("type") == "Card" and e.get("card") in ("Yellow", "YellowRed") and e.get("isHome"))
    rec["ev_yellow_away"] = sum(1 for e in evs if e.get("type") == "Card" and e.get("card") in ("Yellow", "YellowRed") and not e.get("isHome"))
    rec["ev_yellow_1h"] = sum(1 for e in evs if e.get("type") == "Card" and e.get("card") in ("Yellow", "YellowRed") and e.get("time") is not None and e["time"] <= 45)
    rec["goals_1h_total"] = (rec["ht_home_goals"] or 0) + (rec["ht_away_goals"] or 0)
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
    # Superettan stats feed has NO card keys: target is the event feed.
    rec["yellow_home"] = rec["ev_yellow_home"]
    rec["yellow_away"] = rec["ev_yellow_away"]
    rec["red_home"] = sum(1 for e in evs if e.get("type") == "Card" and e.get("card") in ("Red", "YellowRed") and e.get("isHome"))
    rec["red_away"] = sum(1 for e in evs if e.get("type") == "Card" and e.get("card") in ("Red", "YellowRed") and not e.get("isHome"))
    rec["cards_source"] = "events" if evs else "none"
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


def main():
    with INDEX.open(encoding="utf-8", newline="") as handle:
        ix = list(csv.DictReader(handle))
    se = [r for r in ix if r["league_id"] == LEAGUE_ID]
    # --- index-level season filter, BEFORE any payload is opened ---
    selected = [r for r in se if r["season"] in WARMUP + DEV]
    selected_ids = {r["match_id"] for r in selected}
    sealed_rows = [r for r in se if r["match_id"] in selected_ids and r["season"] in SEALED]
    assert not sealed_rows, f"SE: sealed-season row count {len(sealed_rows)}"
    sealed_never_opened = [r for r in se if r["season"] in SEALED]
    assert all(r["match_id"] not in selected_ids for r in sealed_never_opened)
    assert len(selected) == EXPECTED_INDEX_DEV_ROWS, (
        f"index dev rows {len(selected)} != frozen {EXPECTED_INDEX_DEV_ROWS}")

    with REF_CSV.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames)

    out = []
    dropped = []
    skipped_unfinished = []
    for r in sorted(selected, key=lambda x: (x["date"], x["match_id"])):
        d = json.load(open(REPO / r["path"]))
        st = (d.get("header") or {}).get("status") or {}
        if not st.get("finished"):
            skipped_unfinished.append(r["match_id"])
            continue
        rec = parse_row(r, d)
        assert rec["home_goals"] is not None, f"SE {r['match_id']}: unfinished payload, refusing silent skip"
        if rec["yellow_home"] is None or rec["yellow_away"] is None:
            # Score-only row: the shipped harness drops it (target absent).
            dropped.append(rec)
            continue
        out.append(rec)
    assert len(skipped_unfinished) == EXPECTED_UNFINISHED_SKIPPED, (
        f"unfinished skipped {len(skipped_unfinished)}")
    assert len(dropped) == EXPECTED_SCORE_ONLY, f"dropped score-only {len(dropped)}"
    assert len(out) == EXPECTED_WRITTEN, f"written {len(out)} != frozen {EXPECTED_WRITTEN}"
    assert len({r["match_id"] for r in out}) == len(out)
    counts = Counter(r["season"] for r in out)
    assert dict(counts) == EXPECTED_PER_SEASON, dict(counts)
    assert sum(counts[s] for s in DEV) == EXPECTED_SCORED, dict(counts)
    assert list(out[0].keys()) == fields, "field order drift vs shipped CSV"

    OUTDIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUTDIR / "matches_dev_full.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(out)
    index_counts = Counter(r["season"] for r in se)
    named_ref = sum(1 for r in out if r.get("referee"))
    lines = ["# SE-Superettan rebuilt input manifest", "",
             "Status: built (coordinator-implemented; AU/BE/CN/FI/KR/NO pattern, Codex runs 1-5 failed)",
             "Source authority: PREREG_COHORT.md (dev 2022-2025, warmup 2021);",
             "  split cross-checked against league/SE-Superettan/engine/cards/results_dev.json",
             "  (dev_rows_loaded 1200, scored 960).",
             "Payload access: index-selected rows only; sealed-row assertion passed (0).",
             "Sealed season 2026 (240 index rows) never opened.",
             "Per-row extraction: the SE builder's own main() row block (build_data.py) —",
             "  the exact code the shipped se2_matches.csv was built with (STAT_KEYS /",
             "  flat_stats / _num imported from the builder).",
             "Dropped score-only rows (yellow absent, harness parity): "
             + ("none" if not dropped else ", ".join(f"{r['match_id']} ({r['season']})" for r in dropped)) + ".",
             "Unfinished payloads skipped: "
             + ("none" if not skipped_unfinished else ", ".join(skipped_unfinished)) + ".",
             "", "| Season | Warehouse index rows before filter | Rows written |",
             "|---|---:|---:|"]
    for season in sorted(set(index_counts) | set(counts)):
        lines.append(f"| {season} | {index_counts[season]} | {counts[season]} |")
    lines += ["",
              f"Dev rows written: {len(out)} (warmup {counts['2021']}, scored {sum(counts[s] for s in DEV)})",
              f"Prereg count cross-check: expected dev_rows_loaded {EXPECTED_WRITTEN}, observed {len(out)} — match",
              f"Named referee on {named_ref}/{len(out)} dev rows — referee names are EMPTY in",
              "  every payload of this league (builder docstring, original prereg,",
              "  results_dev.json referee_coverage 0.0 in all seasons); the Q2 referee",
              "  factor is therefore 1.0 on every dev row at every k (Stage B measures it).",
              f"SHA-256 (matches_dev_full.csv): `{sha256(csv_path)}`",
              "Field-identical mismatches against se2_matches.csv: pending independent verification",
              "Sealed-season rows in output: 0 (asserted in code before payload access)",
              "", "Inputs only. No k fit, replay, or verdict was run."]
    (OUTDIR / "MANIFEST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"SE built: {len(out)} rows, dropped score-only {len(dropped)}, "
          f"unfinished skipped {len(skipped_unfinished)}, named referee {named_ref}, "
          f"sha256 {sha256(csv_path)}")


if __name__ == "__main__":
    main()
