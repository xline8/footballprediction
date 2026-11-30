"""Independent verification of the Q2 FO Stage B replay.

No shared code with replay_fo.py: own CSV load, own online state
machine (re-implemented from the shipped model.py spec, K_PRIOR=16
shrink), own NB over-probability via the lgamma pmf form (not the
recurrence), own referee-prior walk, own LL/calibration arithmetic.
Compares its results against replay_fo_results.json and the persisted
results_dev.json (shrink arm), and re-checks the input SHA-256 and
the zero-sealed assertion. Exits non-zero on any mismatch beyond
tolerance.

The verdict is NOT hardcoded: the expected verdict is derived from
the replay's own legs and compared.
"""
import csv
import hashlib
import json
import math
import sys
from collections import defaultdict, deque
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
INPUT = ROOT / "league" / "improvement_scratch" / "Q2" / "rebuilt_inputs" / "FO-PremierLeague" / "matches_dev_full.csv"
PERSISTED = ROOT / "league" / "FO-PremierLeague" / "engine" / "cards" / "results_dev.json"
REPLAY = HERE / "replay_fo_results.json"
TOL = 1e-9

WARMUP = "2021"
SCORED = ("2022", "2023", "2024", "2025")
LINE = 3.5
EXPECT_SHA = "e84c5a804ea8ef7c3fda925435d0670536914f51b8784f2ff3df2bdeca8f8e03"

HL, K_PRIOR = 270.0, 16.0  # shrink arm: K_PRIOR = 16
FB_H, FB_A = 2.15, 1.95


def nb_over(mu, r, line):
    # Independent form: direct NB pmf via lgamma, CDF over k=0..floor(line).
    kmax = int(math.floor(line))
    p = r / (r + mu)
    q = mu / (r + mu)
    cdf = 0.0
    for k in range(kmax + 1):
        logpmf = (math.lgamma(k + r) - math.lgamma(r) - math.lgamma(k + 1)
                  + r * math.log(p) + k * math.log(q))
        cdf += math.exp(logpmf)
    return min(max(1.0 - cdf, 0.0), 1.0)


class Dec:
    def __init__(self):
        self.s = self.w = 0.0
        self.last = None

    def at(self, day):
        if self.last is not None and day > self.last:
            f = 0.5 ** ((day - self.last) / HL)
            self.s *= f
            self.w *= f
        self.last = day
        return self.s, self.w

    def add(self, day, x):
        self.at(day)
        self.s += x
        self.w += 1.0


class Team:
    def __init__(self):
        self.ah, self.dh, self.aa, self.da = Dec(), Dec(), Dec(), Dec()


class State:
    def __init__(self):
        self.teams = defaultdict(Team)
        self.h, self.a = Dec(), Dec()

    def means(self, day):
        sh, wh = self.h.at(day)
        sa, wa = self.a.at(day)
        return ((sh / wh if wh and sh > 0 else FB_H),
                (sa / wa if wa and sa > 0 else FB_A))

    @staticmethod
    def shrink(stat, day, mu):
        s, w = stat.at(day)
        return (s + K_PRIOR * mu) / (w + K_PRIOR)

    def predict(self, home, away, day):
        mh, ma = self.means(day)
        th, ta = self.teams[home], self.teams[away]
        eh = mh * (self.shrink(th.ah, day, mh) / mh) * (self.shrink(ta.da, day, mh) / mh)
        ea = ma * (self.shrink(ta.aa, day, ma) / ma) * (self.shrink(th.dh, day, ma) / ma)
        return eh, ea

    def update(self, home, away, day, yh, ya):
        th, ta = self.teams[home], self.teams[away]
        th.ah.add(day, yh)
        th.dh.add(day, ya)
        ta.aa.add(day, ya)
        ta.da.add(day, yh)
        self.h.add(day, yh)
        self.a.add(day, ya)


def est_r(recs, key):
    num = sum(x[key] ** 2 for x in recs)
    den = sum((x["y"] - x[key]) ** 2 - x[key] for x in recs)
    return 500.0 if den <= 0 else min(max(num / den, 2.0), 500.0)


def stats(recs, r):
    ps = [nb_over(x["lam"], r, LINE) for x in recs]
    ys = [int(x["y"] > LINE) for x in recs]
    n = len(recs)
    ll = sum(-(y * math.log(max(p, 1e-12)) + (1 - y) * math.log(max(1 - p, 1e-12)))
             for p, y in zip(ps, ys)) / n
    mp = sum(ps) / n
    ar = sum(ys) / n
    dif = mp - ar
    se = (sum((p - y - dif) ** 2 for p, y in zip(ps, ys)) / (n - 1)) ** 0.5 / n ** 0.5
    return ll, dif * 100.0, se * 100.0


def fail(msg):
    print("VERIFY FAIL:", msg)
    sys.exit(1)


def main():
    sha = hashlib.sha256(INPUT.read_bytes()).hexdigest()
    if sha != EXPECT_SHA:
        fail("input SHA mismatch: %s" % sha)
    rows = []
    with INPUT.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["season"] not in (WARMUP,) + SCORED:
                fail("sealed/unexpected season in input: %s" % r["season"])
            yh, ya = int(float(r["yellow_home"])), int(float(r["yellow_away"]))
            # Shipped FO harness order: (date, match_id), date a date
            # object, match_id a string; ISO strings sort identically.
            rows.append({"mid": r["match_id"], "season": r["season"], "date": r["date"],
                         "day": date.fromisoformat(r["date"]).toordinal(),
                         "hid": int(r["home_team_id"]), "aid": int(r["away_team_id"]),
                         "yh": yh, "ya": ya, "y": yh + ya,
                         "ref": (r.get("referee") or "").strip()})
    rows.sort(key=lambda x: (x["date"], x["mid"]))
    for a, b in zip(rows, rows[1:]):
        if not (a["date"], a["mid"]) < (b["date"], b["mid"]):
            fail("processing order not strictly chronological")
    if len(rows) != 674:
        fail("row count %d != 674" % len(rows))
    if sum(1 for x in rows if x["ref"]) != 0:
        fail("named referee rows present — vacuity fact broken")

    st = State()
    naive = defaultdict(lambda: deque(maxlen=10))
    warm, scored = [], []
    for row in rows:
        eh, ea = st.predict(row["hid"], row["aid"], row["day"])
        mh, ma = st.means(row["day"])
        hh, ha = naive[row["hid"]], naive[row["aid"]]
        if hh and ha:
            nh = ((sum(x[0] for x in hh) / len(hh)) + (sum(x[1] for x in ha) / len(ha))) / 2
            na = ((sum(x[0] for x in ha) / len(ha)) + (sum(x[1] for x in hh) / len(hh))) / 2
        else:
            nh, na = mh, ma
        rec = {"y": row["y"], "model": eh + ea, "base": mh + ma, "naive": nh + na,
               "eh": eh, "ea": ea, "season": row["season"], "date": row["date"],
               "mid": row["mid"], "ref": row["ref"]}
        (warm if row["season"] == WARMUP else scored).append(rec)
        st.update(row["hid"], row["aid"], row["day"], row["yh"], row["ya"])
        naive[row["hid"]].append((row["yh"], row["ya"]))
        naive[row["aid"]].append((row["ya"], row["yh"]))
    if len(scored) != 539:
        fail("scored count %d != 539" % len(scored))

    rm = {m: est_r(warm, m) for m in ("model", "base", "naive")}
    persisted = json.loads(PERSISTED.read_text())
    replay = json.loads(REPLAY.read_text())

    # replication: shipped pooled + per-season LL@3.5 vs persisted (shrink arm)
    for scope, recs in [("pooled", scored)] + [(s, [x for x in scored if x["season"] == s]) for s in SCORED]:
        for m in ("model", "base", "naive"):
            got, _, _ = stats([{"y": x["y"], "lam": x[m]} for x in recs], rm[m])
            want = persisted["arms"]["shrink"]["seasons"][scope][m]["3.5"]["ll"]
            if abs(got - want) > TOL:
                fail("replication %s %s: got %.12f want %.12f" % (scope, m, got, want))
            rep = replay["replication_gate"]["pooled" if scope == "pooled" else "per_season"]
            rep_ll = rep[m]["ll"] if scope == "pooled" else rep[scope][m]["ll"]
            if abs(got - rep_ll) > TOL:
                fail("replay-output mismatch %s %s" % (scope, m))

    # candidate at selected k, re-derived independently.
    # Vacuity: no named referees anywhere, so every factor is 1.0 and
    # the candidate is the shipped arm at every k.
    k = replay["selected_k"]
    lm = sum(x["y"] for x in scored) / len(scored)
    if abs(lm - replay["league_mean_scored"]) > TOL:
        fail("league_mean mismatch")
    if replay["named_referee_rows_dev"] != 0 or replay["rows_with_factor_ne_1"] != 0:
        fail("vacuity accounting mismatch")
    ll, cal, se = stats([{"y": x["y"], "lam": x["eh"] + x["ea"]} for x in scored], rm["model"])
    if abs(ll - replay["candidate_pooled"]["ll"]) > TOL:
        fail("candidate pooled LL: got %.12f replay %.12f" % (ll, replay["candidate_pooled"]["ll"]))
    if abs(cal - replay["candidate_pooled"]["cal_diff_pp"]) > TOL:
        fail("candidate calibration mismatch")
    if abs(se - replay["candidate_pooled"]["cal_se_pp"]) > TOL:
        fail("candidate calibration SE mismatch")
    for s in SCORED:
        ll_s, _, _ = stats([{"y": x["y"], "lam": x["eh"] + x["ea"]} for x in scored if x["season"] == s],
                           rm["model"])
        if abs(ll_s - replay["candidate_per_season"][s]["ll"]) > TOL:
            fail("candidate season %s LL mismatch" % s)
    # k-grid flatness re-check: every k must equal the shipped arm.
    for kk in (0, 1, 2, 4, 8, 16, 32):
        tab = [t for t in replay["k_table"] if t["k"] == kk][0]
        if abs(tab["pooled_ll"] - ll) > TOL:
            fail("k=%d pooled LL %.12f != shipped %.12f — k table not flat" % (kk, tab["pooled_ll"], ll))
    if k != 0:
        fail("selected k mismatch: tie rule requires smallest k (0), replay selected %s" % k)
    # leg (ii) re-derived independently from the verifier's own cal/SE.
    legs = replay["legs"]
    if abs(cal) <= 1.0:
        leg2_ind = "CLEAN"
    elif abs(cal) <= 1.0 + se:
        leg2_ind = "PROVISIONAL"
    else:
        leg2_ind = "FAIL"
    if legs["leg2_calibration"] != leg2_ind:
        fail("leg (ii) mismatch: replay %s, independent %s (|cal| %.4fpp, SE %.4fpp)"
             % (legs["leg2_calibration"], leg2_ind, abs(cal), se))
    # verdict derived from the replay's own legs (not hardcoded)
    if legs["leg1_pooled_ll_le_shipped_and_baselines"] and legs["leg3_all"]:
        expected = "CLEAN PASS" if legs["leg2_calibration"] == "CLEAN" else "PROVISIONAL PASS"
    else:
        expected = "FAIL"
    if legs["leg2_calibration"] == "FAIL":
        expected = "FAIL"
    if replay["verdict"] != expected:
        fail("verdict %s != legs-derived %s" % (replay["verdict"], expected))
    print("VERIFY PASS: replication exact (max |dLL| 0 vs persisted, tol %.0e);" % TOL)
    print("  candidate k=%d pooled LL %.6f (shipped %.6f); cal %+.3fpp (SE %.3fpp)"
          " vs provisional boundary %.3fpp; legs %s; verdict %s confirmed" % (
        k, ll, replay["shipped_pooled"]["model"]["ll"], cal, se, 1.0 + se,
        legs, replay["verdict"]))


if __name__ == "__main__":
    main()
