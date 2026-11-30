"""Q2 Stage B replay — FO-PremierLeague (coordinator-implemented).

Replication gate: re-run the UNMODIFIED shipped shrink arm (imported
from league/FO-PremierLeague/engine/cards/model.py, Online(16)) on
the rebuilt dev input and reproduce persisted results_dev.json
(shrink arm). Then the Q2 referee-factor candidate: k grid
{0,1,2,4,8,16,32}, factor clipped [0.90, 1.10], referee priors from
dev history with strictly-earlier dates only (same-date rows do not
update one another).

Stdlib only. DEV ONLY — the rebuilt input carries zero sealed rows
(asserted in Stage A); this script opens no other match data.

NOTE — the vacuity fact (frozen in the per-league prereg BEFORE any
fit): referee names are EMPTY in all 810 FO payloads (0/674 dev
rows carry one). The referee factor is therefore 1.0 on every dev row
at every k, and the candidate is identical to the shipped arm. This
script measures exactly that: the k table must be flat, the selected
k the smallest (tie rule), and every leg decided by the shipped arm's
own dev numbers. No sealed read follows whatever the verdict (the
2026 window was already read once by the identical shipped arm in
Lane 1, K-FO CLEAN PASS).
"""
import csv
import json
import math
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]  # ~/workspace/footballprediction
sys.path.insert(0, str(ROOT / "league" / "FO-PremierLeague" / "engine" / "cards"))
from model import Online, estimate_r, nb_over  # noqa: E402  (shipped code)

INPUT = ROOT / "league" / "improvement_scratch" / "Q2" / "rebuilt_inputs" / "FO-PremierLeague" / "matches_dev_full.csv"
PERSISTED = ROOT / "league" / "FO-PremierLeague" / "engine" / "cards" / "results_dev.json"
OUT = HERE / "replay_fo_results.json"

WARMUP = "2021"
SCORED = ("2022", "2023", "2024", "2025")
LINE = 3.5
K_GRID = (0, 1, 2, 4, 8, 16, 32)
CLIP = (0.90, 1.10)
REPL_TOL = 1e-6
EXPECTED_ROWS = 674
EXPECTED_SCORED = 539
EXPECTED_PER_SEASON = {"2022": 134, "2023": 135, "2024": 135, "2025": 135}


def load():
    rows = []
    with INPUT.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["season"] not in (WARMUP,) + SCORED:
                raise SystemExit("unexpected season in rebuilt input: %s" % r["season"])
            yh = int(float(r["yellow_home"]))
            ya = int(float(r["yellow_away"]))
            # The shipped FO harness sorts by (date, match_id) with
            # date a date object and match_id a string; ISO date
            # strings sort identically, and all match_ids are 7-digit.
            rows.append({
                "match_id": r["match_id"], "season": r["season"],
                "date": r["date"],
                "key": (r["date"], r["match_id"]),
                "day": date.fromisoformat(r["date"]).toordinal(),
                "home_id": int(r["home_team_id"]), "away_id": int(r["away_team_id"]),
                "home": r["home"], "away": r["away"],
                "yh": yh, "ya": ya, "y": yh + ya,
                "referee": (r.get("referee") or "").strip(),
            })
    rows.sort(key=lambda x: x["key"])
    for a, b in zip(rows, rows[1:]):
        assert a["key"] < b["key"], "processing order is not strictly chronological"
    return rows


def ll_stats(records, r):
    """records: list of dicts with 'y' and 'lam'. Returns LL/mean_p/actual."""
    ps = [nb_over(x["lam"], r, LINE) for x in records]
    ys = [int(x["y"] > LINE) for x in records]
    n = len(records)
    # The shipped FO harness clips at 1e-15 in its score(); mirror it.
    ll = sum(-(y * math.log(max(p, 1e-15)) + (1 - y) * math.log(max(1 - p, 1e-15)))
             for p, y in zip(ps, ys)) / n
    mean_p = sum(ps) / n
    actual = sum(ys) / n
    dif = mean_p - actual
    se = (sum((p - y - dif) ** 2 for p, y in zip(ps, ys)) / (n - 1)) ** 0.5 / n ** 0.5
    return {"n": n, "ll": ll, "mean_p": mean_p, "actual_rate": actual,
            "cal_diff_pp": dif * 100.0, "cal_se_pp": se * 100.0}


def main():
    rows = load()
    persisted = json.loads(PERSISTED.read_text())
    online = Online(16)  # shrink: K_PRIOR = 16 (the shipped arm)
    warm = []                       # warmup recs for r estimation
    scored_by_season = {s: [] for s in SCORED}
    all_scored = []
    for row in rows:
        p = online.predict(row)
        rec = {"y": row["y"], "model": p["model"], "base": p["base"],
               "naive": p["naive"], "eh": p["eh"], "ea": p["ea"]}
        if row["season"] == WARMUP:
            warm.append(rec)
        else:
            rec.update({"season": row["season"], "date": row["date"],
                        "match_id": row["match_id"],
                        "referee": row["referee"]})
            scored_by_season[row["season"]].append(rec)
            all_scored.append(rec)
        online.update(row)

    # ---- replication gate ----
    rm = {m: estimate_r(warm, m) for m in ("model", "base", "naive")}
    repl = {"coverage": {"rows_loaded": len(rows), "scored": len(all_scored),
                         "per_season": {s: len(scored_by_season[s]) for s in SCORED}},
            "r": rm, "max_abs_delta_ll": 0.0, "per_season": {}, "pooled": {}}
    ok = True
    for scope, recs in list(scored_by_season.items()) + [("pooled", all_scored)]:
        for method in ("model", "base", "naive"):
            got = ll_stats([{"y": x["y"], "lam": x[method]} for x in recs], rm[method])
            want = persisted["arms"]["shrink"]["seasons"][scope][method]["3.5"]
            d = abs(got["ll"] - want["ll"])
            repl["max_abs_delta_ll"] = max(repl["max_abs_delta_ll"], d)
            if scope == "pooled":
                repl["pooled"][method] = {"ll": got["ll"], "persisted_ll": want["ll"],
                                          "delta": got["ll"] - want["ll"]}
            else:
                repl["per_season"].setdefault(scope, {})[method] = {
                    "ll": got["ll"], "persisted_ll": want["ll"],
                    "delta": got["ll"] - want["ll"]}
            if d > REPL_TOL:
                ok = False
            if got["n"] != want["n"]:
                ok = False
    cov = repl["coverage"]
    if cov["rows_loaded"] != EXPECTED_ROWS or cov["scored"] != EXPECTED_SCORED or \
            cov["per_season"] != EXPECTED_PER_SEASON:
        ok = False
    repl["pass"] = ok

    # ---- referee priors (date-grouped; strictly-earlier dates only) ----
    by_date = defaultdict(list)
    for row in rows:
        by_date[row["date"]].append(row)
    league_mean = sum(x["y"] for x in all_scored) / len(all_scored)
    hist = defaultdict(lambda: [0.0, 0])  # referee -> [sum_total_yellows, count]
    named_ref_rows = sum(1 for row in rows if row["referee"])
    # Factor inputs per scored row, walking dates in ascending order.
    rec_lookup = {(rec["date"], rec["match_id"]): rec for rec in all_scored}
    for d in sorted(by_date):
        for row in by_date[d]:
            if row["season"] == WARMUP:
                continue
            rec = rec_lookup[(row["date"], row["match_id"])]
            ref = row["referee"]
            if ref and hist[ref][1] > 0:
                s, n = hist[ref]
                rec["ref_rate"] = s / n
                rec["ref_n"] = n
            else:
                rec["ref_rate"] = None
                rec["ref_n"] = 0
        for row in by_date[d]:
            ref = row["referee"]
            if ref:
                hist[ref][0] += row["y"]
                hist[ref][1] += 1

    # ---- k grid fit (dev only) ----
    r_model = rm["model"]
    k_table = []
    for k in K_GRID:
        for rec in all_scored:
            if rec["ref_n"] == 0:
                f = 1.0
            else:
                shrunk = (rec["ref_n"] * rec["ref_rate"] + k * league_mean) / (rec["ref_n"] + k)
                f = min(max(shrunk / league_mean, CLIP[0]), CLIP[1])
            rec["lam_k%d" % k] = (rec["eh"] + rec["ea"]) * f
            rec["factor_k%d" % k] = f
        stats = ll_stats([{"y": x["y"], "lam": x["lam_k%d" % k]} for x in all_scored], r_model)
        per_season = {s: ll_stats([{"y": x["y"], "lam": x["lam_k%d" % k]}
                                   for x in scored_by_season[s]], r_model)
                      for s in SCORED}
        k_table.append({"k": k, "pooled": stats, "per_season": per_season})
    best = min(k_table, key=lambda t: (t["pooled"]["ll"], t["k"]))
    k_sel = best["k"]

    shipped_pooled = {m: ll_stats([{"y": x["y"], "lam": x[m]} for x in all_scored], rm[m])
                      for m in ("model", "base", "naive")}
    shipped_season = {s: ll_stats([{"y": x["y"], "lam": x["model"]}
                                   for x in scored_by_season[s]], r_model) for s in SCORED}

    # ---- legs ----
    cand = best["pooled"]
    leg1 = (cand["ll"] <= shipped_pooled["model"]["ll"]
            and cand["ll"] <= shipped_pooled["base"]["ll"]
            and cand["ll"] <= shipped_pooled["naive"]["ll"])
    band = 1.0
    if abs(cand["cal_diff_pp"]) <= band:
        leg2 = "CLEAN"
    elif abs(cand["cal_diff_pp"]) <= band + cand["cal_se_pp"]:
        leg2 = "PROVISIONAL"
    else:
        leg2 = "FAIL"
    leg3 = {s: best["per_season"][s]["ll"] <= shipped_season[s]["ll"] for s in SCORED}
    worst = max(SCORED, key=lambda s: best["per_season"][s]["ll"])
    # Vacuity accounting: rows whose referee factor differs from 1.0.
    moved = sum(1 for rec in all_scored
                if rec.get("factor_k%d" % k_sel, 1.0) != 1.0)

    out = {
        "replication_gate": repl,
        "league_mean_scored": league_mean,
        "named_referee_rows_dev": named_ref_rows,
        "rows_with_factor_ne_1": moved,
        "r": rm,
        "shipped_pooled": shipped_pooled,
        "shipped_per_season": shipped_season,
        "k_table": [{"k": t["k"], "pooled_ll": t["pooled"]["ll"],
                     "pooled_cal_diff_pp": t["pooled"]["cal_diff_pp"],
                     "pooled_cal_se_pp": t["pooled"]["cal_se_pp"],
                     "per_season_ll": {s: t["per_season"][s]["ll"] for s in SCORED}}
                    for t in k_table],
        "selected_k": k_sel,
        "candidate_pooled": cand,
        "candidate_per_season": best["per_season"],
        "legs": {"leg1_pooled_ll_le_shipped_and_baselines": leg1,
                 "leg2_calibration": leg2,
                 "leg3_sign_per_season": leg3,
                 "leg3_all": all(leg3.values())},
        "p6_worst_fold": {"season": worst,
                          "candidate_ll": best["per_season"][worst]["ll"],
                          "shipped_ll": shipped_season[worst]["ll"]},
        "verdict": ("CLEAN PASS" if (leg1 and leg2 == "CLEAN" and all(leg3.values()))
                    else "PROVISIONAL PASS" if (leg1 and leg2 == "PROVISIONAL" and all(leg3.values()))
                    else "FAIL"),
    }
    OUT.write_text(json.dumps(out, indent=2) + "\n")
    print("replication pass:", repl["pass"], "| max |dLL| = %.3g" % repl["max_abs_delta_ll"])
    print("league_mean (scored): %.6f | named referee rows: %d | rows with factor != 1.0: %d"
          % (league_mean, named_ref_rows, moved))
    for t in out["k_table"]:
        print("k=%2d pooled LL %.6f cal %+.3fpp (SE %.3fpp) seasons %s" % (
            t["k"], t["pooled_ll"], t["pooled_cal_diff_pp"], t["pooled_cal_se_pp"],
            {s: round(v, 6) for s, v in t["per_season_ll"].items()}))
    print("shipped pooled LL model %.6f base %.6f naive %.6f" % (
        shipped_pooled["model"]["ll"], shipped_pooled["base"]["ll"], shipped_pooled["naive"]["ll"]))
    print("selected k:", k_sel, "| verdict:", out["verdict"])
    print("legs:", out["legs"])
    print("P6 worst fold:", out["p6_worst_fold"])


if __name__ == "__main__":
    main()
