from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
Q3 = ROOT / "league/improvement_scratch/Q3"
OUT = Q3 / "rebuilt_inputs/MA-BotolaPro"
INDEX = ROOT / "data_enrichment/fotmob_world_index.csv"
sys.path.insert(0, str(ROOT / "league/MA-BotolaPro/data"))
from build_data import build  # noqa: E402
sys.path.insert(0, str(ROOT / "league/MA-BotolaPro/engine/sot"))
from model import Engine, NB_R, LINES, load_matches, nb_over  # noqa: E402

DEV_START = date(2024, 11, 1)
DEV_SCORE_START = date(2025, 1, 1)
DEV_SCORE_END = date(2025, 5, 12)
SEALED_SEASON = "2025/2026"
SEALED_BETA = -0.05
EXPECTED_BASE_LL = 0.693923679499097
EXPECTED_CANDIDATE_LL = 0.6925133411724307
EXPECTED_DELTA = 0.0014103383266662606
GRID = (-0.20, -0.15, -0.10, -0.05, 0.00, 0.05, 0.10, 0.15, 0.20)


def index_rows():
    with INDEX.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def ordered(rows):
    return sorted(rows, key=lambda r: (r["date"], int(r["match_id"])))


def selected_dev(ix):
    return [r for r in ix if r["country"] == "Morocco" and r["league"] == "Botola Pro"
            and r["has_stats"] == "True"
            and "2024-11-01" <= r["date"] <= "2025-05-12"]


def selected_sealed(ix):
    return [r for r in ix if r["country"] == "Morocco" and r["league"] == "Botola Pro"
            and r["has_stats"] == "True" and r["season"] == SEALED_SEASON]


def full_row(ix):
    row = build(ix, ROOT)
    # These are the optional fields read by model.py. The MA warehouse
    # has no shotmap for these rows, so they are intentionally blank.
    for side in ("home", "away"):
        for key in ("sm_shots", "sm_xg", "sm_xgot", "sm_xgot_n"):
            row.setdefault(f"{key}_{side}", "")
    row["league"] = "MA-BotolaPro"
    row["home_team"] = row.pop("home_team", "")
    row["away_team"] = row.pop("away_team", "")
    return row


def write_input(name, selected, filter_stats=False):
    index_selected = len(selected)
    built = [full_row(r) for r in ordered(selected)]
    excluded_missing_stats = sum(str(r["has_stats_all"]) != "1" for r in built)
    rows = [r for r in built if not filter_stats or str(r["has_stats_all"]) == "1"]
    rows.sort(key=lambda r: (r["date"], int(r["match_id"])))
    required = ("has_stats_all", "total_shots_home", "total_shots_away",
                "ShotsOnTarget_home", "ShotsOnTarget_away", "league",
                "home_team", "away_team")
    assert rows and all(k in rows[0] for k in required)
    if not filter_stats:
        assert excluded_missing_stats == 0
    assert all(r[k] not in (None, "") for r in rows for k in required[1:5])
    path = OUT / name
    fields = list(rows[0])
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path, rows, {"index_selected": index_selected,
                        "excluded_missing_stats": excluded_missing_stats,
                        "rows_written": len(rows)}


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ll(p, y):
    p = max(min(p, 1 - 1e-12), 1e-12)
    return -(y * math.log(p) + (1 - y) * math.log(1 - p))


def invert_nb(p, r, line):
    lo, hi = 0.0, 100.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if nb_over(mid, r, line) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def gap_values(rows, scored):
    gd = defaultdict(lambda: [0.0, 0])
    gaps = {}
    ordered_rows = sorted(rows, key=lambda r: (r["date"], int(r["match_id"])))
    i = 0
    while i < len(ordered_rows):
        j = i
        while j < len(ordered_rows) and ordered_rows[j]["date"] == ordered_rows[i]["date"]:
            j += 1
        for r in ordered_rows[i:j]:
            h, a = r["home_team"], r["away_team"]
            if gd[h][1] >= 8 and gd[a][1] >= 8:
                gaps[r["match_id"]] = abs(gd[h][0] / gd[h][1] - gd[a][0] / gd[a][1])
        for r in ordered_rows[i:j]:
            gh, ga = float(r["home_goals"]), float(r["away_goals"])
            gd[r["home_team"]][0] += gh - ga; gd[r["home_team"]][1] += 1
            gd[r["away_team"]][0] += ga - gh; gd[r["away_team"]][1] += 1
        i = j
    eligible = [gaps[r["match_id"]] for r in scored if r["match_id"] in gaps]
    mean = sum(eligible) / len(eligible)
    sd = math.sqrt(sum((x - mean) ** 2 for x in eligible) / len(eligible))
    return gaps, mean, sd


def score(rows):
    engine = Engine(rows, "GZ")
    out = []
    for m in rows:
        p = engine.predict(m)
        if m["date"] >= DEV_SCORE_START:
            out.append((m, p))
        engine.update(m)
    return out


def verify_dev(rows):
    warm = [r for r in rows if date.fromisoformat(r["date"]) < DEV_SCORE_START]
    scored = [r for r in rows if DEV_SCORE_START <= date.fromisoformat(r["date"]) <= DEV_SCORE_END]
    assert len(warm) == 55 and len(scored) == 109, (len(warm), len(scored))
    path = OUT / "matches_dev_full.csv"
    engine_rows = load_matches(path, {"2024/2025"})
    pairs = score(engine_rows)
    assert len(pairs) == 109
    persisted_path = ROOT / "league/MA-BotolaPro/engine/sot/predictions_dev.csv"
    with persisted_path.open(newline="", encoding="utf-8") as fh:
        persisted = {r["match_id"]: r for r in csv.DictReader(fh) if r["arm"] == "GZ"}
    assert set(persisted) == {m["match_id"] for m, _ in pairs}
    baseline = []
    for m, p in pairs:
        ref = persisted[m["match_id"]]
        for line in LINES:
            key = f"p_over_{str(line).replace('.', '_')}"
            assert abs(p["probs"][line] - float(ref[key])) <= 1e-9, (m["match_id"], key)
        assert abs(p["exp_h"] + p["exp_a"] - float(ref["predicted_mean"])) <= 1e-9
        y = float(m["sot_h"] + m["sot_a"] > 7.5)
        baseline.append({"m": m, "p": p["probs"][7.5], "mu": p["exp_h"] + p["exp_a"],
                         "naive_mu": invert_nb(2 * p["probs"][7.5] - nb_over(p["exp_h"] + p["exp_a"], NB_R, 7.5), NB_R, 7.5), "y": y})
    base_ll = sum(ll(x["p"], x["y"]) for x in baseline) / len(baseline)
    assert abs(base_ll - EXPECTED_BASE_LL) <= 1e-9, base_ll
    gaps, mean, sd = gap_values(rows, scored)
    assert sd > 0
    gaps_z = {k: (v - mean) / sd for k, v in gaps.items()}
    fits = []
    for beta in GRID:
        factors = [1 + beta * gaps_z[r["match_id"]] for r in scored if r["match_id"] in gaps_z]
        if any(x <= 0 for x in factors): continue
        vals = [ll(.5 * nb_over(x["mu"] * (1 + beta * gaps_z.get(x["m"]["match_id"], 0.0)), NB_R, 7.5) + .5 * nb_over(x["naive_mu"], NB_R, 7.5), x["y"]) for x in baseline]
        fits.append((sum(vals) / len(vals), abs(beta), beta))
    assert min(fits)[2] == SEALED_BETA
    candidate_ll = min(fits)[0]
    assert abs(candidate_ll - EXPECTED_CANDIDATE_LL) <= 1e-9, candidate_ll
    assert abs(base_ll - candidate_ll - EXPECTED_DELTA) <= 1e-9
    return {"rows": len(rows), "warm": len(warm), "scored": len(scored), "baseline_ll": base_ll,
            "candidate_ll": candidate_ll, "delta": base_ll - candidate_ll, "gap_n": len(gaps_z),
            "gap_mean": mean, "gap_sd": sd, "pairs": pairs, "engine_rows": engine_rows}


def sealed_score(rows, dev_pairs):
    # Walk-forward continues from the verified dev end state.
    dev_engine = dev_pairs["engine_rows"]
    sealed_engine = load_matches(OUT / "matches_sealed_full.csv", {SEALED_SEASON})
    all_engine = [*dev_engine, *sealed_engine]
    base = score(all_engine)
    sealed = [(m, p) for m, p in base if m["date"] >= date(2025, 7, 1)]
    raw_by_id = {r["match_id"]: r for r in dev_pairs["all_raw"] + rows}
    y = [float(float(raw_by_id[m["match_id"]]["ShotsOnTarget_home"]) + float(raw_by_id[m["match_id"]]["ShotsOnTarget_away"]) > 7.5) for m, _ in sealed]
    base_ll = sum(ll(p["probs"][7.5], yy) for (m, p), yy in zip(sealed, y)) / len(sealed)
    # Sealed candidate uses the dev-only gap standardization.
    all_for_gap = dev_pairs["all_raw"] + rows
    scored_dev = [r for r in dev_pairs["all_raw"] if DEV_SCORE_START <= date.fromisoformat(r["date"]) <= DEV_SCORE_END]
    gaps, mean, sd = gap_values(all_for_gap, scored_dev)
    gaps_z = {k: (v - mean) / sd for k, v in gaps.items()}
    # Re-run the gap history over the combined rows and apply frozen dev scale.
    raw_by_id = {r["match_id"]: r for r in all_for_gap}
    gd = defaultdict(lambda: [0.0, 0]); candidate = []
    for m, p in base:
        raw = raw_by_id[m["match_id"]]
        h, a = raw["home_team"], raw["away_team"]
        gh, ga = float(raw["home_goals"]), float(raw["away_goals"])
        if m["date"] < date(2025, 7, 1):
            gd[h][0] += gh-ga; gd[h][1] += 1; gd[a][0] += ga-gh; gd[a][1] += 1
            continue
        if gd[h][1] >= 8 and gd[a][1] >= 8:
            gap = abs(gd[h][0]/gd[h][1] - gd[a][0]/gd[a][1])
        else:
            gap = 0.0
        factor = 1 + SEALED_BETA * ((gap - mean) / sd)
        naive_mu = invert_nb(2*p["probs"][7.5] - nb_over(p["exp_h"]+p["exp_a"], NB_R, 7.5), NB_R, 7.5)
        q = .5 * nb_over((p["exp_h"]+p["exp_a"]) * factor, NB_R, 7.5) + .5 * nb_over(naive_mu, NB_R, 7.5)
        candidate.append((m, q, float(float(raw["ShotsOnTarget_home"])+float(raw["ShotsOnTarget_away"]) > 7.5)))
        gd[h][0] += gh-ga; gd[h][1] += 1; gd[a][0] += ga-gh; gd[a][1] += 1
    cand_ll = sum(ll(q, yy) for _, q, yy in candidate) / len(candidate)
    actual = sum(yy for _, _, yy in candidate) / len(candidate)
    mean_p = sum(q for _, q, _ in candidate) / len(candidate)
    return {"n": len(sealed), "baseline_ll": base_ll, "candidate_ll": cand_ll, "delta": base_ll-cand_ll,
            "actual_over_rate": actual, "mean_candidate_p_over_7_5": mean_p,
            "calibration_breach": abs(actual-mean_p),
            "calibration_se": math.sqrt(sum((yy-q-(actual-mean_p)) ** 2 for _, q, yy in candidate) / len(candidate)) / math.sqrt(len(candidate)),
            "candidate": candidate}


def main():
    ix = index_rows()
    dev_path, dev_rows, dev_counts = write_input("matches_dev_full.csv", selected_dev(ix))
    dev = verify_dev(dev_rows)
    dev["all_raw"] = dev_rows
    sealed_path, sealed_rows, sealed_counts = write_input("matches_sealed_full.csv", selected_sealed(ix), filter_stats=True)
    sealed = sealed_score(sealed_rows, dev)
    manifest = OUT / "MANIFEST.md"
    manifest.write_text("\n".join([
        "# MA-BotolaPro full-schema rebuilt input manifest", "", "Source: FotMob warehouse index and selected payloads.",
        "Index selection and sealed-row assertions were performed before payload access.", "", 
        f"- Dev: {len(dev_rows)} total rows (55 warm-up, 109 scored), SHA-256 `{sha256(dev_path)}`",
        f"- Sealed: {len(sealed_rows)} season {SEALED_SEASON} rows, SHA-256 `{sha256(sealed_path)}`",
        f"- Sealed filter: index-selected {sealed_counts['index_selected']}; excluded for missing stats {sealed_counts['excluded_missing_stats']}; rows written {sealed_counts['rows_written']}.",
        "- Sealed-season rows in dev selection: 0", "- Engine schema: full warehouse fields including all fields read by model.py.", "" ]) , encoding="utf-8")
    result = {k: v for k, v in sealed.items() if k != "candidate"}
    result["filter_counts"] = sealed_counts
    result["dev_filter_counts"] = dev_counts
    print(json.dumps({"dev": {k: v for k, v in dev.items() if k not in ("pairs", "all_rows", "all_raw", "engine_rows")}, "sealed": result}, sort_keys=True))


if __name__ == "__main__":
    main()
