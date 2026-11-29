import csv
import json
import math
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
Q3 = ROOT / "league" / "improvement_scratch" / "Q3"
GRID = (-0.20, -0.15, -0.10, -0.05, 0.00, 0.05, 0.10, 0.15, 0.20)
CONFIG = {
    "AT-2Liga": {"line": 8.5, "scored": lambda r: r["season"] in {"2022/2023", "2023/2024", "2024/2025"}},
    "CH-ChallengeLeague": {"line": 8.5, "scored": lambda r: r["season"] == "2024/2025"},
    "DK-Superligaen": {"line": 9.5, "scored": lambda r: r["season"] in {"2022/2023", "2023/2024", "2024/2025"}},
    "HU-NBI": {"line": 8.5, "scored": lambda r: r["season"] in {"2022/2023", "2023/2024", "2024/2025"}},
    "IE-PremierDivision": {"line": 7.5, "scored": lambda r: r["season"] in {"2023", "2024", "2025"}},
    "IT-SerieB": {"line": 7.5, "scored": lambda r: r["season"] in {"2022/2023", "2023/2024", "2024/2025"}},
    "KR-KLeague1": {"line": 8.5, "scored": lambda r: r["season"] in {"2021", "2022", "2023", "2024"}},
    "KR-KLeague2": {"line": 8.5, "scored": lambda r: r["season"] in {"2023", "2024"}},
    "MA-BotolaPro": {"line": 7.5, "scored": lambda r: "2025-01-01" <= r["date"] <= "2025-05-12"},
    "QA-SecondDivision": {"line": 8.5, "scored": lambda r: r["season"] == "2024/2025"},
    "TH-ThaiLeague": {"line": 9.5, "scored": lambda r: r["season"] in {"2023/2024", "2024/2025"}},
    "VE-PrimeraDivision": {"line": 8.5, "scored": lambda r: r["season"] == "2026"},
    "ZA-PSL": {"line": 6.5, "scored": lambda r: r["season"] in {"2023/2024", "2024/2025"}},
}


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def ll(p, y):
    p = min(max(p, 1e-12), 1 - 1e-12)
    return -(y * math.log(p) + (1 - y) * math.log(1 - p))


def nb_over(lam, r, line):
    kmax = int(math.floor(line))
    q = lam / (r + lam)
    term = (r / (r + lam)) ** r
    cdf = term
    for k in range(1, kmax + 1):
        term *= (k - 1 + r) / k * q
        cdf += term
    return min(max(1 - cdf, 0), 1)


def invert_nb(p, r, line):
    lo, hi = 0.0, 40.0
    while nb_over(hi, r, line) < p:
        hi *= 2
    for _ in range(80):
        mid = (lo + hi) / 2
        if nb_over(mid, r, line) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def gap_values(rows, scored):
    ordered = sorted(rows, key=lambda r: (r["date"], int(r["match_id"])))
    gd = defaultdict(lambda: [0.0, 0])
    gaps = {}
    i = 0
    while i < len(ordered):
        j = i
        while j < len(ordered) and ordered[j]["date"] == ordered[i]["date"]:
            j += 1
        for r in ordered[i:j]:
            h, a = r["home"], r["away"]
            if gd[h][1] >= 8 and gd[a][1] >= 8:
                gaps[r["match_id"]] = abs(gd[h][0] / gd[h][1] - gd[a][0] / gd[a][1])
        for r in ordered[i:j]:
            gh, ga = float(r["goals_h"]), float(r["goals_a"])
            gd[r["home"]][0] += gh - ga; gd[r["home"]][1] += 1
            gd[r["away"]][0] += ga - gh; gd[r["away"]][1] += 1
        i = j
    eligible = [gaps[r["match_id"]] for r in scored if r["match_id"] in gaps]
    if not eligible:
        return gaps, None, None
    mean = sum(eligible) / len(eligible)
    sd = math.sqrt(sum((x - mean) ** 2 for x in eligible) / len(eligible))
    return gaps, mean, sd


def persisted(league, line, rows):
    if league == "HU-NBI":
        path = Q3.parents[1] / "HU-NBI" / "engine" / "sot" / "dev_predictions_GZ.csv"
        pred = read_csv(path)
        by_id = {r["match_id"]: {"p": float(r["p_over"]), "mu": float(r["expected"]), "season": r["season"]} for r in pred}
    elif league == "MA-BotolaPro":
        path = Q3.parents[1] / "MA-BotolaPro" / "engine" / "sot" / "predictions_dev.csv"
        pred = [r for r in read_csv(path) if r["arm"] == "GZ"]
        by_id = {r["match_id"]: {"p": float(r[f"p_over_{str(line).replace('.', '_')}"]), "mu": float(r["predicted_mean"]), "season": r["season"]} for r in pred}
    else:
        return None, "no persisted per-match GZ prediction artifact"
    scored = [r for r in rows if CONFIG[league]["scored"](r)]
    if len(by_id) != len(scored) or {r["match_id"] for r in scored} != set(by_id):
        return None, f"persisted GZ rows do not exactly cover rebuilt scored rows (persisted={len(by_id)}, rebuilt={len(scored)})"
    return by_id, None


def evaluate(league):
    cfg = CONFIG[league]
    rows = read_csv(Q3 / "rebuilt_inputs" / league / "matches_dev.csv")
    scored = [r for r in rows if cfg["scored"](r)]
    pred, reason = persisted(league, cfg["line"], rows)
    if reason:
        return {"league": league, "status": "FAIL / blocked", "reason": reason, "n": len(scored)}
    gaps, mean, sd = gap_values(rows, scored)
    if sd is None or sd == 0:
        return {"league": league, "status": "FAIL / blocked", "reason": "no eligible dev gap rows or zero dev gap standard deviation", "n": len(scored)}
    baseline = []
    for r in scored:
        p = pred[r["match_id"]]["p"]
        y = float(float(r["sot_h"]) + float(r["sot_a"]) > cfg["line"])
        mu = pred[r["match_id"]]["mu"]
        naive_mu = invert_nb(2 * p - nb_over(mu, 79.94, cfg["line"],), 79.94, cfg["line"]) if 2 * p - nb_over(mu, 79.94, cfg["line"]) > 0 else 0.0
        baseline.append({"row": r, "p": p, "mu": mu, "naive_mu": naive_mu, "y": y})
    base_ll = sum(ll(x["p"], x["y"]) for x in baseline) / len(baseline)
    gaps_z = {k: (v - mean) / sd for k, v in gaps.items()}
    fits = []
    for beta in GRID:
        factors = [1 + beta * gaps_z[r["match_id"]] for r in scored if r["match_id"] in gaps_z]
        if any(x <= 0 for x in factors):
            continue
        vals = []
        for x in baseline:
            factor = 1 + beta * gaps_z.get(x["row"]["match_id"], 0.0)
            q = 0.5 * nb_over(x["mu"] * factor, 79.94, cfg["line"]) + 0.5 * nb_over(x["naive_mu"], 79.94, cfg["line"])
            vals.append(ll(q, x["y"]))
        fits.append((sum(vals) / len(vals), abs(beta), beta))
    if not fits:
        return {"league": league, "status": "FAIL / blocked", "reason": "all frozen beta values failed positivity", "n": len(scored)}
    _, _, beta = min(fits)
    candidate = []
    for x in baseline:
        factor = 1 + beta * gaps_z.get(x["row"]["match_id"], 0.0)
        q = 0.5 * nb_over(x["mu"] * factor, 79.94, cfg["line"]) + 0.5 * nb_over(x["naive_mu"], 79.94, cfg["line"])
        candidate.append({"row": x["row"], "y": x["y"], "p": q, "factor": factor})
    by_season = {}
    for season in sorted({x["row"]["season"] for x in baseline}):
        b = [x for x in baseline if x["row"]["season"] == season]
        c = [x for x in candidate if x["row"]["season"] == season]
        bll = sum(ll(x["p"], x["y"]) for x in b) / len(b)
        cll = sum(ll(x["p"], x["y"]) for x in c) / len(c)
        by_season[season] = {"n": len(b), "baseline_ll": bll, "candidate_ll": cll, "delta_baseline_minus_candidate": bll - cll}
    pooled_delta = base_ll - sum(ll(x["p"], x["y"]) for x in candidate) / len(candidate)
    worst = max(by_season.items(), key=lambda kv: kv[1]["baseline_ll"])
    gates = {
        "pooled_improves": pooled_delta > 0,
        "no_season_worse_by_gt_0.002": all(v["delta_baseline_minus_candidate"] >= -0.002 for v in by_season.values()),
        "sign_nonnegative_each_season": all(v["delta_baseline_minus_candidate"] >= 0 for v in by_season.values()),
    }
    return {"league": league, "status": "PASS" if all(gates.values()) else "FAIL", "reason": "frozen beta fit completed", "n": len(scored), "baseline_ll": base_ll, "candidate_ll": base_ll - pooled_delta, "pooled_delta": pooled_delta, "beta": beta, "eligible_gap_n": len(gaps_z), "gap_mean": mean, "gap_sd": sd, "seasons": by_season, "worst_fold": {"season": worst[0], **worst[1]}, "gates": gates}


def main():
    out = [evaluate(league) for league in CONFIG]
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
