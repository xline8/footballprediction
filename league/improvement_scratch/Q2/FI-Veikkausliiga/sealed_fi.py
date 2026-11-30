"""Q2 sealed read — FI-Veikkausliiga (coordinator-implemented).

Frozen by league/improvement_scratch/Q2/FI-Veikkausliiga/PREREG_SEALED.md
(committed BEFORE this script runs). Single read, verdict final.

Phase 1 (dev guard, BEFORE any sealed access): re-run the unmodified
shipped gate_zero arm + the frozen k=4 referee-factor candidate on the
rebuilt dev input and assert the frozen dev numbers reproduce within
|dLL| <= 1e-6. If the guard fails, STOP before the sealed CSV is loaded.
Phase 2 (the single sealed read): continue the walk-forward from the
dev run's end state over sealed 2026, score it, judge legs (i)/(ii),
carry leg (iii) from the frozen dev verdict.

Stdlib only. Imports the shipped model (league/FI-Veikkausliiga/engine/
cards/model.py) exactly as the dev replay did.

FI notes vs the CN sealed read: the FI target is event-derived
(yellow_home/yellow_away); the preregistered sensitivity therefore
uses the STATS-feed target (stats_yellow_home/away) as the alternative
— the reverse of CN, whose primary is the stats feed. Ladder 4.5 is
information only, as in the original prereg.
"""
import csv
import hashlib
import json
import math
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]  # ~/workspace/footballprediction
sys.path.insert(0, str(ROOT / "league" / "FI-Veikkausliiga" / "engine" / "cards"))
from model import Online, estimate_r, nb_over  # noqa: E402  (shipped code)

DEV_INPUT = ROOT / "league" / "improvement_scratch" / "Q2" / "rebuilt_inputs" / "FI-Veikkausliiga" / "matches_dev_full.csv"
SEALED_INPUT = ROOT / "league" / "improvement_scratch" / "Q2" / "rebuilt_inputs" / "FI-Veikkausliiga" / "matches_sealed_2026.csv"
PERSISTED = ROOT / "league" / "FI-Veikkausliiga" / "engine" / "cards" / "results_dev.json"
DEV_REPLAY = HERE / "replay_fi_results.json"
OUT = HERE / "sealed_fi_results.json"
PRED_OUT = HERE / "sealed_fi_predictions.json"

DEV_SHA = "4c2bd5ae57db3e6267c713dba8a3d433b7e5e6363fa5189356d67d41a0e940a1"
WARMUP = "2021"
SCORED_DEV = ("2022", "2023", "2024", "2025")
SEALED_SEASON = "2026"
LINE = 3.5
K_FROZEN = 4
LEAGUE_MEAN_FROZEN = 4.135693215339233
CLIP = (0.90, 1.10)
GUARD_TOL = 1e-6
EXPECTED_DEV_ROWS = 840
EXPECTED_DEV_SCORED = 678
EXPECTED_SEALED_INDEX_ROWS = 177


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _num(v):
    if v is None or v == "":
        return None
    return int(float(v))


def load_rows(path, seasons):
    rows = []
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["season"] not in seasons:
                raise SystemExit("unexpected season in %s: %s" % (path.name, r["season"]))
            yh, ya = _num(r["yellow_home"]), _num(r["yellow_away"])
            if yh is None or ya is None:
                raise SystemExit("target-absent row reached the replay: %s" % r["match_id"])
            rows.append({
                "match_id": r["match_id"], "season": r["season"],
                "date": r["date"],
                "key": (r["date"] + "T00:00:00Z", r["match_id"]),
                "kickoff_utc": r["date"] + "T00:00:00Z",
                "day": date.fromisoformat(r["date"]).toordinal(),
                "home_id": int(r["home_team_id"]), "away_id": int(r["away_team_id"]),
                "home": r["home_team"], "away": r["away_team"],
                "yh": yh, "ya": ya, "y": yh + ya,
                "referee": (r.get("referee") or "").strip(),
                "y_stats": (lambda a, b: None if a is None or b is None else a + b)(
                    _num(r.get("stats_yellow_home")), _num(r.get("stats_yellow_away"))),
                "y_ev": (lambda a, b: None if a is None or b is None else a + b)(
                    _num(r.get("ev_yellow_home")), _num(r.get("ev_yellow_away"))),
            })
    rows.sort(key=lambda x: x["key"])
    return rows


def ll_stats(records, r, line=LINE):
    ps = [nb_over(x["lam"], r, line) for x in records]
    ys = [int(x["y"] > line) for x in records]
    n = len(records)
    ll = sum(-(y * math.log(max(p, 1e-12)) + (1 - y) * math.log(max(1 - p, 1e-12)))
             for p, y in zip(ps, ys)) / n
    mean_p = sum(ps) / n
    actual = sum(ys) / n
    dif = mean_p - actual
    se = (sum((p - y - dif) ** 2 for p, y in zip(ps, ys)) / (n - 1)) ** 0.5 / n ** 0.5
    return {"n": n, "ll": ll, "mean_p": mean_p, "actual_rate": actual,
            "cal_diff_pp": dif * 100.0, "cal_se_pp": se * 100.0}


def referee_factors(rows, scored_recs, league_mean, k, hist):
    """Walk dates ascending; factors for scored rows from strictly-earlier
    history; history updated once per date, after that date's rows.
    `hist` carries over across phases (dev -> sealed). Mutates scored_recs
    (adds ref_rate/ref_n) and returns the per-row factor map."""
    by_date = defaultdict(list)
    for row in rows:
        by_date[row["date"]].append(row)
    lookup = {(rec["date"], rec["match_id"]): rec for rec in scored_recs}
    for d in sorted(by_date):
        for row in by_date[d]:
            rec = lookup.get((row["date"], row["match_id"]))
            if rec is None:
                continue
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
    factors = {}
    for rec in scored_recs:
        if rec["ref_n"] == 0:
            f = 1.0
        else:
            shrunk = (rec["ref_n"] * rec["ref_rate"] + k * league_mean) / (rec["ref_n"] + k)
            f = min(max(shrunk / league_mean, CLIP[0]), CLIP[1])
        factors[(rec["date"], rec["match_id"])] = f
        rec["factor"] = f
    return factors


def main():
    if OUT.exists():
        raise SystemExit("REFUSED: sealed results already exist (%s) — single read" % OUT)
    if hashlib.sha256(DEV_INPUT.read_bytes()).hexdigest() != DEV_SHA:
        raise SystemExit("dev input SHA mismatch — STOP, sealed CSV not loaded")
    persisted = json.loads(PERSISTED.read_text())
    dev_replay = json.loads(DEV_REPLAY.read_text())

    # ---------- Phase 1: dev guard (no sealed access) ----------
    dev_rows = load_rows(DEV_INPUT, (WARMUP,) + SCORED_DEV)
    if len(dev_rows) != EXPECTED_DEV_ROWS:
        raise SystemExit("dev rows %d != %d" % (len(dev_rows), EXPECTED_DEV_ROWS))
    online = Online()
    warm, scored_dev = [], []
    scored_dev_by_season = {s: [] for s in SCORED_DEV}
    for row in dev_rows:
        p = online.prediction(row, "gate_zero")
        rec = {"y": row["y"], "model": p["model"], "base": p["base"],
               "naive": p["naive"], "eh": p["eh"], "ea": p["ea"]}
        if row["season"] == WARMUP:
            warm.append(rec)
        else:
            rec.update({"season": row["season"], "date": row["date"],
                        "match_id": row["match_id"], "referee": row["referee"]})
            scored_dev_by_season[row["season"]].append(rec)
            scored_dev.append(rec)
        online.update(row)
    if len(scored_dev) != EXPECTED_DEV_SCORED:
        raise SystemExit("dev scored %d != %d" % (len(scored_dev), EXPECTED_DEV_SCORED))
    rm = {m: estimate_r(warm, m) for m in ("model", "base", "naive")}
    hist = defaultdict(lambda: [0.0, 0])
    referee_factors(dev_rows, scored_dev, LEAGUE_MEAN_FROZEN, K_FROZEN, hist)
    for rec in scored_dev:
        rec["lam_cand"] = (rec["eh"] + rec["ea"]) * rec["factor"]

    guard = {"max_abs_delta_ll": 0.0, "pass": True, "checks": []}
    for scope, recs in list(scored_dev_by_season.items()) + [("pooled", scored_dev)]:
        for method in ("model", "base", "naive"):
            got = ll_stats([{"y": x["y"], "lam": x[method]} for x in recs], rm[method])
            want = persisted["arms"]["gate_zero"]["seasons"][scope][method]["3.5"]["ll"]
            d = abs(got["ll"] - want)
            guard["max_abs_delta_ll"] = max(guard["max_abs_delta_ll"], d)
            guard["checks"].append({"scope": scope, "method": method, "got": got["ll"],
                                    "persisted": want, "delta": got["ll"] - want})
            if d > GUARD_TOL:
                guard["pass"] = False
    cand_dev = ll_stats([{"y": x["y"], "lam": x["lam_cand"]} for x in scored_dev], rm["model"])
    for key, want in (("pooled_ll", dev_replay["candidate_pooled"]["ll"]),
                      ("pooled_cal", dev_replay["candidate_pooled"]["cal_diff_pp"])):
        got = cand_dev["ll"] if key == "pooled_ll" else cand_dev["cal_diff_pp"]
        d = abs(got - want)
        guard["max_abs_delta_ll"] = max(guard["max_abs_delta_ll"], d)
        guard["checks"].append({"scope": "dev-candidate", "method": key, "got": got,
                                "persisted": want, "delta": got - want})
        if d > GUARD_TOL:
            guard["pass"] = False
    for s in SCORED_DEV:
        got = ll_stats([{"y": x["y"], "lam": x["lam_cand"]}
                        for x in scored_dev_by_season[s]], rm["model"])
        want = dev_replay["candidate_per_season"][s]["ll"]
        d = abs(got["ll"] - want)
        guard["max_abs_delta_ll"] = max(guard["max_abs_delta_ll"], d)
        guard["checks"].append({"scope": "dev-candidate", "method": s, "got": got["ll"],
                                "persisted": want, "delta": got["ll"] - want})
        if d > GUARD_TOL:
            guard["pass"] = False
    # leg (iii) re-check on dev (candidate <= shipped per season)
    shipped_dev_season = {s: ll_stats([{"y": x["y"], "lam": x["model"]}
                                       for x in scored_dev_by_season[s]], rm["model"])
                          for s in SCORED_DEV}
    cand_dev_season = {s: ll_stats([{"y": x["y"], "lam": x["lam_cand"]}
                                    for x in scored_dev_by_season[s]], rm["model"])
                       for s in SCORED_DEV}
    leg3 = {s: cand_dev_season[s]["ll"] <= shipped_dev_season[s]["ll"] for s in SCORED_DEV}
    if not all(leg3.values()):
        guard["pass"] = False
    print("dev guard pass:", guard["pass"], "| max |dLL| = %.3g" % guard["max_abs_delta_ll"])
    if not guard["pass"]:
        OUT.write_text(json.dumps({"dev_guard": guard, "verdict": "STOPPED",
                                   "note": "dev guard failed; sealed CSV never loaded"}, indent=2) + "\n")
        raise SystemExit("STOPPED: dev guard failed — sealed CSV not loaded")

    # ---------- Phase 2: the single sealed read ----------
    sealed_rows = load_rows(SEALED_INPUT, (SEALED_SEASON,))
    sealed_sha = sha256(SEALED_INPUT)
    scored_sealed = []
    for row in sealed_rows:
        p = online.prediction(row, "gate_zero")
        rec = {"y": row["y"], "y_stats": row["y_stats"], "y_ev": row["y_ev"],
               "model": p["model"], "base": p["base"],
               "naive": p["naive"], "eh": p["eh"], "ea": p["ea"],
               "season": row["season"], "date": row["date"],
               "match_id": row["match_id"], "referee": row["referee"]}
        scored_sealed.append(rec)
        online.update(row)
    referee_factors(sealed_rows, scored_sealed, LEAGUE_MEAN_FROZEN, K_FROZEN, hist)
    for rec in scored_sealed:
        rec["lam_cand"] = (rec["eh"] + rec["ea"]) * rec["factor"]

    n_sealed = len(scored_sealed)
    sealed_stats = {}
    for method, lam_key in (("model", "model"), ("base", "base"), ("naive", "naive")):
        sealed_stats[method] = ll_stats([{"y": x["y"], "lam": x[lam_key]}
                                         for x in scored_sealed], rm[method])
    sealed_stats["candidate"] = ll_stats([{"y": x["y"], "lam": x["lam_cand"]}
                                          for x in scored_sealed], rm["model"])
    # ladder 4.5, information only
    sealed_stats_45 = {
        "model": ll_stats([{"y": x["y"], "lam": x["model"]} for x in scored_sealed],
                          rm["model"], line=4.5),
        "candidate": ll_stats([{"y": x["y"], "lam": x["lam_cand"]} for x in scored_sealed],
                              rm["model"], line=4.5),
    }
    # preregistered sensitivity: stats-feed target (not a gate leg)
    stats_recs = [x for x in scored_sealed if x["y_stats"] is not None]
    sens = {"n_stats": len(stats_recs), "n_excluded": n_sealed - len(stats_recs)}
    for name, lam_key in (("candidate", "lam_cand"), ("model", "model")):
        sens[name] = ll_stats([{"y": x["y_stats"], "lam": x[lam_key]} for x in stats_recs],
                              rm["model"])

    cand = sealed_stats["candidate"]
    leg1 = (cand["ll"] <= sealed_stats["model"]["ll"]
            and cand["ll"] <= sealed_stats["base"]["ll"]
            and cand["ll"] <= sealed_stats["naive"]["ll"])
    band = 1.0
    if abs(cand["cal_diff_pp"]) <= band:
        leg2 = "CLEAN"
    elif abs(cand["cal_diff_pp"]) <= band + cand["cal_se_pp"]:
        leg2 = "PROVISIONAL"
    else:
        leg2 = "FAIL"
    legs = {"leg1_sealed_ll_le_shipped_and_baselines": leg1,
            "leg2_calibration": leg2,
            "leg3_sign_dev_seasons": leg3,
            "leg3_all": all(leg3.values())}
    verdict = ("CLEAN PASS" if (leg1 and leg2 == "CLEAN" and all(leg3.values()))
               else "PROVISIONAL PASS" if (leg1 and leg2 == "PROVISIONAL" and all(leg3.values()))
               else "FAIL")
    named = sum(1 for x in scored_sealed if x["referee"])
    moved = sum(1 for x in scored_sealed if x["factor"] != 1.0)
    fallback = sum(1 for x in scored_sealed if x["factor"] == 1.0)
    out = {
        "dev_guard": guard,
        "frozen": {"k": K_FROZEN, "league_mean": LEAGUE_MEAN_FROZEN, "r": rm,
                   "line": LINE},
        "sealed": {"window": SEALED_SEASON, "n_index": EXPECTED_SEALED_INDEX_ROWS,
                   "n_loaded": len(sealed_rows), "n_scored": n_sealed,
                   "sha256": sealed_sha,
                   "referee_named": named, "factor_moved": moved,
                   "factor_1.0_fallback": fallback,
                   "stats": sealed_stats, "ladder_4.5": sealed_stats_45,
                   "stats_feed_sensitivity": sens},
        "legs": legs,
        "verdict": verdict,
    }
    OUT.write_text(json.dumps(out, indent=2) + "\n")
    preds = [{"match_id": x["match_id"], "date": x["date"], "referee": x["referee"],
              "ref_n": x["ref_n"], "ref_rate": x["ref_rate"], "factor": x["factor"],
              "eh": x["eh"], "ea": x["ea"],
              "lam_model": x["model"], "lam_base": x["base"], "lam_naive": x["naive"],
              "lam_candidate": x["lam_cand"],
              "p_model": nb_over(x["model"], rm["model"], LINE),
              "p_base": nb_over(x["base"], rm["base"], LINE),
              "p_naive": nb_over(x["naive"], rm["naive"], LINE),
              "p_candidate": nb_over(x["lam_cand"], rm["model"], LINE),
              "y": x["y"], "y_stats": x["y_stats"], "y_ev": x["y_ev"]} for x in scored_sealed]
    PRED_OUT.write_text(json.dumps(preds, indent=2) + "\n")
    print("sealed n=%d referee named %d/%d factor-moved %d fallback(factor 1.0) %d" % (
        n_sealed, named, n_sealed, moved, fallback))
    for m, s in sealed_stats.items():
        print("sealed %-9s LL %.6f cal %+.3fpp (SE %.3fpp) mean_p %.4f actual %.4f" % (
            m, s["ll"], s["cal_diff_pp"], s["cal_se_pp"], s["mean_p"], s["actual_rate"]))
    print("legs:", legs)
    print("VERDICT:", verdict)
    print("sensitivity (stats target): candidate LL %.6f cal %+.3fpp | shipped LL %.6f cal %+.3fpp (n=%d)" % (
        sens["candidate"]["ll"], sens["candidate"]["cal_diff_pp"],
        sens["model"]["ll"], sens["model"]["cal_diff_pp"], sens["n_stats"]))


if __name__ == "__main__":
    main()
