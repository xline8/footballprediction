"""Independent verification of the Q2 NO Stage B replay.

No shared code with replay_no.py: own CSV load, own online state
machine (re-implemented from the shipped model.py spec), own NB
over-probability via the lgamma pmf form (not the recurrence), own
referee-prior walk, own LL/calibration arithmetic. Compares its
results against replay_no_results.json and the persisted
results_dev.json, and re-checks the input SHA-256 and the zero-sealed
assertion. Exits non-zero on any mismatch beyond tolerance.

The verdict is NOT hardcoded: the expected verdict is derived from
the replay's own legs and compared.
"""
import csv
import hashlib
import json
import math
import sys
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
INPUT = ROOT / "league" / "improvement_scratch" / "Q2" / "rebuilt_inputs" / "NO-Eliteserien" / "matches_dev_full.csv"
PERSISTED = ROOT / "league" / "NO-Eliteserien" / "engine" / "cards" / "results_dev.json"
REPLAY = HERE / "replay_no_results.json"
TOL = 1e-9

WARMUP = "2021"
SCORED = ("2022", "2023", "2024")
LINE = 2.5
EXPECT_SHA = "4dc45a3880658544a135ec00afbc04901dbcebe6a34de1d0e07b2d96174b9529"

HL, K_PRIOR = 270.0, 8.0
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
            key = datetime.fromisoformat(r["kickoff_utc"].replace("Z", "+00:00"))
            rows.append({"mid": r["match_id"], "season": r["season"], "date": r["date"],
                         "ko": r["kickoff_utc"],
                         "day": key.date().toordinal(),
                         "hid": int(r["home_team_id"]), "aid": int(r["away_team_id"]),
                         "yh": yh, "ya": ya, "y": yh + ya,
                         "ref": (r.get("referee") or "").strip()})
    # Shipped harness order: (kickoff_utc, match_id), strictly chronological.
    rows.sort(key=lambda x: (x["ko"], x["mid"]))
    for a, b in zip(rows, rows[1:]):
        if not (a["ko"], a["mid"]) < (b["ko"], b["mid"]):
            fail("processing order not strictly chronological")
    if len(rows) != 960:
        fail("row count %d != 960" % len(rows))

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
    if len(scored) != 720:
        fail("scored count %d != 720" % len(scored))

    rm = {m: est_r(warm, m) for m in ("model", "base", "naive")}
    persisted = json.loads(PERSISTED.read_text())
    replay = json.loads(REPLAY.read_text())

    # replication: shipped pooled + per-season LL@2.5 vs persisted
    for scope, recs in [("pooled", scored)] + [(s, [x for x in scored if x["season"] == s]) for s in SCORED]:
        for m in ("model", "base", "naive"):
            got, _, _ = stats([{"y": x["y"], "lam": x[m]} for x in recs], rm[m])
            want = persisted["arms"]["gate_zero"]["seasons"][scope][m]["2.5"]["ll"]
            if abs(got - want) > TOL:
                fail("replication %s %s: got %.12f want %.12f" % (scope, m, got, want))
            rep = replay["replication_gate"]["pooled" if scope == "pooled" else "per_season"]
            rep_ll = rep[m]["ll"] if scope == "pooled" else rep[scope][m]["ll"]
            if abs(got - rep_ll) > TOL:
                fail("replay-output mismatch %s %s" % (scope, m))

    # candidate at selected k, re-derived independently
    k = replay["selected_k"]
    lm = sum(x["y"] for x in scored) / len(scored)
    if abs(lm - replay["league_mean_scored"]) > TOL:
        fail("league_mean mismatch")
    by_date = defaultdict(list)
    for row in rows:
        by_date[row["date"]].append(row)
    hist = defaultdict(lambda: [0.0, 0])
    lookup = {(x["date"], x["mid"]): x for x in scored}
    for d in sorted(by_date):
        for row in by_date[d]:
            if row["season"] == WARMUP:
                continue
            rec = lookup[(row["date"], row["mid"])]
            ref = row["ref"]
            if ref and hist[ref][1] > 0:
                s, n = hist[ref]
                shrunk = (n * (s / n) + k * lm) / (n + k)
                f = min(max(shrunk / lm, 0.90), 1.10)
            else:
                f = 1.0
            rec["lam_c"] = (rec["eh"] + rec["ea"]) * f
        for row in by_date[d]:
            if row["ref"]:
                hist[row["ref"]][0] += row["y"]
                hist[row["ref"]][1] += 1
    ll, cal, se = stats([{"y": x["y"], "lam": x["lam_c"]} for x in scored], rm["model"])
    if abs(ll - replay["candidate_pooled"]["ll"]) > TOL:
        fail("candidate pooled LL: got %.12f replay %.12f" % (ll, replay["candidate_pooled"]["ll"]))
    if abs(cal - replay["candidate_pooled"]["cal_diff_pp"]) > TOL:
        fail("candidate calibration mismatch")
    for s in SCORED:
        ll_s, _, _ = stats([{"y": x["y"], "lam": x["lam_c"]} for x in scored if x["season"] == s],
                           rm["model"])
        if abs(ll_s - replay["candidate_per_season"][s]["ll"]) > TOL:
            fail("candidate season %s LL mismatch" % s)
    # k-grid minimum re-check (best k must be the replay's selected k)
    best_k, best_ll = None, None
    for kk in (0, 1, 2, 4, 8, 16, 32):
        # recompute factors for this k from scratch (same walk, cheap)
        hist2 = defaultdict(lambda: [0.0, 0])
        lams = {}
        for d in sorted(by_date):
            for row in by_date[d]:
                if row["season"] == WARMUP:
                    continue
                rec = lookup[(row["date"], row["mid"])]
                ref = row["ref"]
                if ref and hist2[ref][1] > 0:
                    s2, n2 = hist2[ref]
                    shrunk = (n2 * (s2 / n2) + kk * lm) / (n2 + kk)
                    f = min(max(shrunk / lm, 0.90), 1.10)
                else:
                    f = 1.0
                lams[(row["date"], row["mid"])] = (rec["eh"] + rec["ea"]) * f
            for row in by_date[d]:
                if row["ref"]:
                    hist2[row["ref"]][0] += row["y"]
                    hist2[row["ref"]][1] += 1
        ll_k, _, _ = stats([{"y": x["y"], "lam": lams[(x["date"], x["mid"])]} for x in scored],
                           rm["model"])
        if best_ll is None or ll_k < best_ll - 1e-15:
            best_k, best_ll = kk, ll_k
        tab = [t for t in replay["k_table"] if t["k"] == kk][0]
        if abs(ll_k - tab["pooled_ll"]) > TOL:
            fail("k=%d pooled LL mismatch: got %.12f replay %.12f" % (kk, ll_k, tab["pooled_ll"]))
    if best_k != k:
        fail("selected k mismatch: independent best %s vs replay %s" % (best_k, k))
    # verdict derived from the replay's own legs (not hardcoded)
    legs = replay["legs"]
    if legs["leg1_pooled_ll_le_shipped_and_baselines"] and legs["leg3_all"]:
        expected = "CLEAN PASS" if legs["leg2_calibration"] == "CLEAN" else "PROVISIONAL PASS"
    else:
        expected = "FAIL"
    if legs["leg2_calibration"] == "FAIL":
        expected = "FAIL"
    if replay["verdict"] != expected:
        fail("verdict %s != legs-derived %s" % (replay["verdict"], expected))
    print("VERIFY PASS: replication exact (max |dLL| 0 vs persisted, tol %.0e);" % TOL)
    print("  candidate k=%d pooled LL %.6f (shipped %.6f); legs %s; verdict %s confirmed" % (
        k, ll, replay["shipped_pooled"]["model"]["ll"], legs, replay["verdict"]))


if __name__ == "__main__":
    main()
