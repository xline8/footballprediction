"""Q2 Stage A — seal-filtered dev-input rebuild, FO-PremierLeague ONLY.

Coordinator-implemented (watchdog 2026-11-30 ~08:30 WIB), following the
proven AU/BE/CN/FI/KR/NO/SE pattern (league/improvement_scratch/Q2/
rebuilt_inputs/build_*.py). Same hard rules as
league/improvement_scratch/Q3/REBUILD_BRIEF.md (user-approved 2026-11-29
23:12 WIB, "gas rebuild"):

1. Season filter at the warehouse INDEX level, using the index season
   field, BEFORE any match JSON is opened. The sealed season (2026,
   the Lane-1 virgin window, already read once by the shipped SHRINK
   arm) is never opened.
2. Split authority: league/improvement_scratch/Q2/PREREG_COHORT.md —
   FO dev seasons 2022, 2023, 2024, 2025; warmup 2021 (from the
   original cards prereg, league/FO-PremierLeague/prereg/PREREG_K_FO.md
   via results_dev.json protocol: loaded_rows 674, scored 539).
   Never guessed.
3. Assertion enforced in code: sealed-season row count == 0.
4. Manifest records rows per season, index row counts, SHA-256.

Per-row extraction replicates the FO builder's OWN main() row block
(league/FO-PremierLeague/data/build_data.py) — including the
event-derived unified yellow target (Yellow + YellowRed events),
the explicit time-45 Half event for HT goals, the awarded-match
rule (match 3822183, 2022, official 0-3/AW vs played 3-1: retained
with excluded=1, dropped from the harness input exactly as the
shipped harness does), and the canonical team-name vote.

ONE seal-driven deviation from the builder, recorded here: the
builder votes canonical team names over ALL 810 index rows, which
would require opening sealed 2026 payloads. This rebuild votes
over the selected dev rows only (2021-2025, 675 rows). The
independent verification (verify_fo.py) arbitrates: it compares
every rebuilt field against the shipped CSV, so any name that
depended on a sealed row shows up as a mismatch and fails the
build. No sealed payload is opened for any reason.

The rebuilt CSV carries the shipped 21 fields PLUS a trailing
"referee" column (matchFacts.infoBox.Referee.text), which the
shipped CSV does not have — the Q2 referee factor needs it, and
the original prereg records referee text empty in 810/810
payloads. The verify script compares the 21 shipped fields
field-identically and checks referee coverage separately.

INPUTS ONLY. No k fit, no replay, no verdict in this stage.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path("/home/hatch/workspace/footballprediction")
INDEX = REPO / "data_enrichment/fotmob_world_index.csv"
OUTDIR = REPO / "league/improvement_scratch/Q2/rebuilt_inputs/FO-PremierLeague"
REF_CSV = REPO / "league/FO-PremierLeague/data/fo_premier_league_matches.csv"

LEAGUE_ID = "250"
WARMUP = ["2021"]
DEV = ["2022", "2023", "2024", "2025"]
SEALED = ["2026"]
AWARDED_ID = "3822183"
# Frozen cross-checks from the shipped cards artefact
# (league/FO-PremierLeague/engine/cards/results_dev.json):
EXPECTED_INDEX_DEV_ROWS = 675  # 135 x 5
EXPECTED_WRITTEN = 674         # awarded match 3822183 excluded (harness parity)
EXPECTED_SCORED = 539          # 134 + 135 + 135 + 135
EXPECTED_PER_SEASON = {"2021": 135, "2022": 134, "2023": 135, "2024": 135, "2025": 135}
EXPECTED_EXCLUDED = 1
FIELDS = [
    "match_id", "season", "date", "round", "home_team_id", "away_team_id",
    "home", "away", "home_goals", "away_goals", "ht_home_goals",
    "ht_away_goals", "yellow_home", "yellow_away", "yellowred_home",
    "yellowred_away", "red_home", "red_away", "cards_source", "awarded",
    "excluded", "referee",
]


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def events(content):
    return (((content or {}).get("matchFacts") or {}).get("events") or {}).get("events") or []


def parse_row(r, d, canonical):
    """Verbatim copy of the per-row block of build_data.main()."""
    g = d.get("general") or {}
    status = (d.get("header") or {}).get("status") or {}
    content = d.get("content") or {}
    hs, as_ = g.get("homeTeam") or {}, g.get("awayTeam") or {}
    ev = events(content)
    goals = [e for e in ev if e.get("type") == "Goal"]
    cards = [e for e in ev if e.get("type") == "Card"]
    halfs = [e for e in ev if e.get("type") == "Half" and e.get("time") == 45]
    assert len(halfs) == 1, (r["match_id"], len(halfs))
    ht = halfs[0]
    official_h, official_a = (int(x.strip()) for x in r["score"].split("-"))
    event_h = sum(1 for e in goals if e.get("isHome") is True)
    event_a = sum(1 for e in goals if e.get("isHome") is False)
    awarded = (status.get("reason") or {}).get("short") == "AW"
    if not awarded:
        assert (event_h, event_a) == (official_h, official_a), (
            r["match_id"], event_h, event_a, official_h, official_a)

    def count(kind, home):
        return sum(1 for e in cards if e.get("card") == kind and e.get("isHome") is home)

    def unified_yellows(home):
        return count("Yellow", home) + count("YellowRed", home)

    ref = (((content.get("matchFacts") or {}).get("infoBox") or {}).get("Referee") or {}).get("text")
    return {
        "match_id": r["match_id"], "season": r["season"], "date": r["date"],
        "round": g.get("leagueRoundName") or g.get("matchRound") or "",
        "home_team_id": hs.get("id"), "away_team_id": as_.get("id"),
        "home": canonical[str(hs.get("id"))], "away": canonical[str(as_.get("id"))],
        "home_goals": event_h, "away_goals": event_a,
        "ht_home_goals": ht.get("homeScore"), "ht_away_goals": ht.get("awayScore"),
        "yellow_home": unified_yellows(True), "yellow_away": unified_yellows(False),
        "yellowred_home": count("YellowRed", True), "yellowred_away": count("YellowRed", False),
        "red_home": count("Red", True), "red_away": count("Red", False),
        "cards_source": "events", "awarded": int(awarded), "excluded": int(awarded),
        "referee": ref,
    }


def main():
    with INDEX.open(encoding="utf-8", newline="") as handle:
        ix = list(csv.DictReader(handle))
    fo = [r for r in ix if r["league_id"] == LEAGUE_ID]
    # --- index-level season filter, BEFORE any payload is opened ---
    selected = [r for r in fo if r["season"] in WARMUP + DEV]
    selected_ids = {r["match_id"] for r in selected}
    sealed_rows = [r for r in fo if r["match_id"] in selected_ids and r["season"] in SEALED]
    assert not sealed_rows, f"FO: sealed-season row count {len(sealed_rows)}"
    sealed_never_opened = [r for r in fo if r["season"] in SEALED]
    assert all(r["match_id"] not in selected_ids for r in sealed_never_opened)
    assert len(selected) == EXPECTED_INDEX_DEV_ROWS, (
        f"index dev rows {len(selected)} != frozen {EXPECTED_INDEX_DEV_ROWS}")

    # Load selected payloads (dev only) and vote canonical team names
    # over the selected rows ONLY (sealed payloads never opened).
    loaded = []
    names = defaultdict(Counter)
    for r in selected:
        d = json.loads((REPO / r["path"]).read_text())
        g = d.get("general") or {}
        h, a = g.get("homeTeam") or {}, g.get("awayTeam") or {}
        names[str(h.get("id"))][h.get("name", "")] += 1
        names[str(a.get("id"))][a.get("name", "")] += 1
        loaded.append((r, d))
    canonical = {tid: counts.most_common(1)[0][0] for tid, counts in names.items()}

    out = []
    excluded = []
    for r, d in loaded:
        rec = parse_row(r, d, canonical)
        if rec["excluded"]:
            excluded.append(rec)
            continue
        out.append(rec)
    assert len(excluded) == EXPECTED_EXCLUDED, f"excluded {len(excluded)}"
    assert len(excluded) == 1 and excluded[0]["match_id"] == AWARDED_ID
    out.sort(key=lambda r: (r["date"], int(r["match_id"])))
    assert len(out) == EXPECTED_WRITTEN, f"written {len(out)} != frozen {EXPECTED_WRITTEN}"
    assert len({r["match_id"] for r in out}) == len(out)
    counts = Counter(r["season"] for r in out)
    assert dict(counts) == EXPECTED_PER_SEASON, dict(counts)
    assert sum(counts[s] for s in DEV) == EXPECTED_SCORED, dict(counts)
    assert list(out[0].keys()) == FIELDS, "field order drift vs frozen FIELDS"

    OUTDIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUTDIR / "matches_dev_full.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(out)
    index_counts = Counter(r["season"] for r in fo)
    named_ref = sum(1 for r in out if r.get("referee"))
    lines = ["# FO-PremierLeague rebuilt input manifest", "",
             "Status: built (coordinator-implemented; AU/BE/CN/FI/KR/NO/SE pattern, Codex runs 1-5 failed)",
             "Source authority: PREREG_COHORT.md (dev 2022-2025, warmup 2021);",
             "  split cross-checked against league/FO-PremierLeague/engine/cards/results_dev.json",
             "  (loaded_rows 674, scored 539).",
             "Payload access: index-selected rows only; sealed-row assertion passed (0).",
             "Sealed season 2026 (135 index rows) never opened.",
             "Per-row extraction: the FO builder's own main() row block (build_data.py) —",
             "  event-derived unified yellows, time-45 Half event for HT goals,",
             "  awarded-match rule (3822183 excluded, harness parity).",
             "Seal-driven deviation (recorded): canonical team names voted over the",
             "  selected dev rows only, NOT over all 810 index rows as the builder",
             "  does — voting over all rows would require opening sealed 2026",
             "  payloads. Independent verification arbitrates (field-identical",
             "  check vs the shipped CSV).",
             "Extra column: 'referee' (infoBox.Referee.text) appended after the 21",
             "  shipped fields — the shipped CSV carries no referee field; the Q2",
             "  referee factor needs it. Verified separately from the 21 fields.",
             "Excluded (awarded) row dropped, harness parity: 3822183 (2022).",
             "", "| Season | Warehouse index rows before filter | Rows written |",
             "|---|---:|---:|"]
    for season in sorted(set(index_counts) | set(counts)):
        lines.append(f"| {season} | {index_counts[season]} | {counts[season]} |")
    lines += ["",
              f"Dev rows written: {len(out)} (warmup {counts['2021']}, scored {sum(counts[s] for s in DEV)})",
              f"Prereg count cross-check: expected loaded_rows {EXPECTED_WRITTEN}, observed {len(out)} — match",
              f"Named referee on {named_ref}/{len(out)} dev rows — the original cards prereg",
              "  records referee text empty in 810/810 payloads; the Q2 referee",
              "  factor is therefore 1.0 on every dev row at every k (Stage B measures it).",
              f"SHA-256 (matches_dev_full.csv): `{sha256(csv_path)}`",
              "Field-identical mismatches against fo_premier_league_matches.csv: pending independent verification",
              "Sealed-season rows in output: 0 (asserted in code before payload access)",
              "", "Inputs only. No k fit, replay, or verdict was run."]
    (OUTDIR / "MANIFEST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"FO built: {len(out)} rows, excluded {len(excluded)}, named referee {named_ref}, "
          f"sha256 {sha256(csv_path)}")


if __name__ == "__main__":
    main()
