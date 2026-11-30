"""Independent verification of the Q2 KR sealed read.

No shared code with sealed_kr.py: own CSV load, own online state
machine (re-implemented from the shipped model.py spec, as in
verify_kr_stageb.py), own NB over-probability via the lgamma pmf
form (not the recurrence), own referee-prior walk over the full
2021-2025 history, own LL/calibration arithmetic. Compares its
results against sealed_kr_results.json and sealed_kr_predictions.json,
re-checks the dev guard, the frozen k, the input SHAs, the
virgin-consistency guard (recomputed shipped sealed LL vs
results_virgin.json), the sealed CSV's field-identity against the
frozen kr_matches.csv 2025 rows, the stats-feed sensitivity, and runs
the design-seal scan (no sealed match_id in any Q2 output except this
read's own artefacts). Exits non-zero on any mismatch beyond tolerance.

The verdict is NOT hardcoded: the expected verdict is derived from
the sealed results' own legs (and the virgin-consistency guard) and
compared.
"""
import csv
import hashlib
import json
import math
import re
import sys
from collections import defaultdict, deque
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
Q2 = ROOT / "league" / "improvement_scratch" / "Q2"
DEV_INPUT = Q2 / "rebuilt_inputs" / "KR-KLeague1" / "matches_dev_full.csv"
SEALED_INPUT = Q2 / "rebuilt_inputs" / "KR-KLeague1" / "matches_sealed_2025.csv"
SEALED_MANIFEST = Q2 / "rebuilt_inputs" / "KR-KLeague1" / "MANIFEST_SEALED.md"
REF_CSV = ROOT / "league" / "KR-KLeague1" / "data" / "kr_matches.csv"
PERSISTED = ROOT / "league" / "KR-KLeague1" / "engine" / "cards" / "results_dev.json"
VIRGIN = ROOT / "league" / "KR-KLeague1" / "engine" / "cards" / "results_virgin.json"
DEV_REPLAY = HERE / "replay_kr_results.json"
SEALED_RESULTS = HERE / "sealed_kr_results.json"
SEALED_PREDS = HERE / "sealed_kr_predictions.json"
TOL = 1e-9

WARMUP = "2021"
SCORED_DEV = ("2022", "2023", "2024")
SEALED_SEASON = "2025"
LINE = 3.5
K_FROZEN = 1
LEAGUE_MEAN_FROZEN = 3.3991228070175437
DEV_SHA = "1a44cba9b137604e13102da5d588b3e43a5b747d57864608cab3964fc58b2ace"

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


def stats(recs, r, line=LINE):
    ps = [nb_over(x["lam"], r, line) for x in recs]
    ys = [int(x["y"] > line) for x in recs]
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


def _num(v):
    if v is None or v == "":
        return None
    return int(float(v))


def main():
    if hashlib.sha256(DEV_INPUT.read_bytes()).hexdigest() != DEV_SHA:
        fail("dev input SHA mismatch")
    sealed_sha = hashlib.sha256(SEALED_INPUT.read_bytes()).hexdigest()
    manifest = SEALED_MANIFEST.read_text()
    m = re.search(r"SHA-256 \(matches_sealed_2025\.csv\): `([0-9a-f]{64})`", manifest)
    if not m or m.group(1) != sealed_sha:
        fail("sealed SHA mismatch vs manifest")

    rows = []
    for path, seasons in ((DEV_INPUT, (WARMUP,) + SCORED_DEV), (SEALED_INPUT, (SEALED_SEASON,))):
        with path.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["season"] not in seasons:
                    fail("unexpected season in %s: %s" % (path.name, r["season"]))
                yh, ya = _num(r["yellow_home"]), _num(r["yellow_away"])
                if yh is None or ya is None:
                    fail("target-absent row in input: %s" % r["match_id"])
                rows.append({"mid": r["match_id"], "season": r["season"], "date": r["date"],
                             "day": date.fromisoformat(r["date"]).toordinal(),
                             "hid": int(r["home_team_id"]), "aid": int(r["away_team_id"]),
                             "yh": yh, "ya": ya, "y": yh + ya,
                             "ref": (r.get("referee") or "").strip(),
                             "y_stats": (lambda a, b: None if a is None or b is None else a + b)(
                                 _num(r.get("yellow_cards_home")), _num(r.get("yellow_cards_away"))),
                             "y_ev": (lambda a, b: None if a is None or b is None else a + b)(
                                 _num(r.get("ev_yellow_home")), _num(r.get("ev_yellow_away")))})
    rows.sort(key=lambda x: (x["date"], x["mid"]))
    if len(rows) != 1140:
        fail("row count %d != 1140 (912 dev + 228 sealed)" % len(rows))

    # Sealed CSV field-identity vs the frozen kr_matches.csv 2025 rows
    # (Stage A verify_kr.py pattern): the shipped engine must read exactly
    # its own 2025 rows from the sealed CSV.
    with REF_CSV.open(newline="", encoding="utf-8") as f:
        ref_rows = {r["match_id"]: r for r in csv.DictReader(f) if r["season"] == SEALED_SEASON}
    if len(ref_rows) != 228:
        fail("kr_matches.csv 2025 rows %d != 228" % len(ref_rows))
    with SEALED_INPUT.open(newline="", encoding="utf-8") as f:
        sealed_csv_rows = list(csv.DictReader(f))
    if len(sealed_csv_rows) != 228:
        fail("sealed CSV rows %d != 228" % len(sealed_csv_rows))
    mismatches = 0
    for r in sealed_csv_rows:
        ref = ref_rows.get(r["match_id"])
        if ref is None:
            fail("sealed row %s not in kr_matches.csv" % r["match_id"])
        for k, v in r.items():
            if ref.get(k) != v:
                mismatches += 1
                if mismatches <= 3:
                    print("field mismatch %s %s: sealed %r vs ref %r" % (r["match_id"], k, v, ref.get(k)))
    if mismatches:
        fail("sealed CSV field mismatches vs kr_matches.csv: %d" % mismatches)

    st = State()
    naive = defaultdict(lambda: deque(maxlen=10))
    warm, scored_dev, scored_sealed = [], [], []
    for row in rows:
        eh, ea = st.predict(row["hid"], row["aid"], row["day"])
        mh, ma = st.means(row["day"])
        hh, ha = naive[row["hid"]], naive[row["aid"]]
        if hh and ha:
            nh = ((sum(x[0] for x in hh) / len(hh)) + (sum(x[1] for x in ha) / len(ha))) / 2
            na = ((sum(x[0] for x in ha) / len(ha)) + (sum(x[1] for x in hh) / len(hh))) / 2
        else:
            nh, na = mh, ma
        rec = {"y": row["y"], "y_stats": row["y_stats"], "y_ev": row["y_ev"],
               "model": eh + ea, "base": mh + ma,
               "naive": nh + na, "eh": eh, "ea": ea, "season": row["season"],
               "date": row["date"], "mid": row["mid"], "ref": row["ref"]}
        if row["season"] == WARMUP:
            warm.append(rec)
        elif row["season"] in SCORED_DEV:
            scored_dev.append(rec)
        else:
            scored_sealed.append(rec)
        st.update(row["hid"], row["aid"], row["day"], row["yh"], row["ya"])
        naive[row["hid"]].append((row["yh"], row["ya"]))
        naive[row["aid"]].append((row["ya"], row["yh"]))
    if len(scored_dev) != 684 or len(scored_sealed) != 228:
        fail("scored counts dev %d / sealed %d != 684 / 228" % (len(scored_dev), len(scored_sealed)))

    rm = {m: est_r(warm, m) for m in ("model", "base", "naive")}
    persisted = json.loads(PERSISTED.read_text())
    virgin = json.loads(VIRGIN.read_text())
    dev_replay = json.loads(DEV_REPLAY.read_text())
    sealed = json.loads(SEALED_RESULTS.read_text())
    preds = json.loads(SEALED_PREDS.read_text())

    # frozen parameters
    if sealed["frozen"]["k"] != K_FROZEN:
        fail("frozen k %s != %s" % (sealed["frozen"]["k"], K_FROZEN))
    if abs(sealed["frozen"]["league_mean"] - LEAGUE_MEAN_FROZEN) > TOL:
        fail("frozen league_mean mismatch")
    for m in ("model", "base", "naive"):
        if abs(rm[m] - sealed["frozen"]["r"][m]) > TOL:
            fail("r[%s] mismatch: got %.12f sealed %.12f" % (m, rm[m], sealed["frozen"]["r"][m]))

    # dev guard re-check (shipped vs persisted; candidate vs dev replay)
    for scope, recs in [("pooled", scored_dev)] + [(s, [x for x in scored_dev if x["season"] == s]) for s in SCORED_DEV]:
        for m in ("model", "base", "naive"):
            got, _, _ = stats([{"y": x["y"], "lam": x[m]} for x in recs], rm[m])
            want = persisted["arms"]["gate_zero"]["seasons"][scope][m]["3.5"]["ll"]
            if abs(got - want) > TOL:
                fail("dev guard replication %s %s: got %.12f want %.12f" % (scope, m, got, want))

    # referee walk over the FULL history (dev + sealed), k frozen
    by_date = defaultdict(list)
    for row in rows:
        by_date[row["date"]].append(row)
    hist = defaultdict(lambda: [0.0, 0])
    lookup = {(x["date"], x["mid"]): x for x in scored_dev + scored_sealed}
    lm = sum(x["y"] for x in scored_dev) / len(scored_dev)
    if abs(lm - LEAGUE_MEAN_FROZEN) > TOL:
        fail("league_mean recomputed from dev != frozen")
    for d in sorted(by_date):
        for row in by_date[d]:
            rec = lookup.get((row["date"], row["mid"]))
            if rec is None:
                continue
            ref = row["ref"]
            if ref and hist[ref][1] > 0:
                s, n = hist[ref]
                shrunk = (n * (s / n) + K_FROZEN * lm) / (n + K_FROZEN)
                f = min(max(shrunk / lm, 0.90), 1.10)
            else:
                f = 1.0
            rec["lam_c"] = (rec["eh"] + rec["ea"]) * f
            rec["factor"] = f
            rec["ref_n"] = hist[ref][1] if ref else 0
            rec["ref_rate"] = (hist[ref][0] / hist[ref][1]) if ref and hist[ref][1] > 0 else None
        for row in by_date[d]:
            if row["ref"]:
                hist[row["ref"]][0] += row["y"]
                hist[row["ref"]][1] += 1

    # candidate dev numbers vs the frozen dev replay
    ll, cal, _ = stats([{"y": x["y"], "lam": x["lam_c"]} for x in scored_dev], rm["model"])
    if abs(ll - dev_replay["candidate_pooled"]["ll"]) > TOL:
        fail("candidate dev pooled LL: got %.12f replay %.12f" % (ll, dev_replay["candidate_pooled"]["ll"]))
    if abs(cal - dev_replay["candidate_pooled"]["cal_diff_pp"]) > TOL:
        fail("candidate dev calibration mismatch")
    for s in SCORED_DEV:
        ll_s, _, _ = stats([{"y": x["y"], "lam": x["lam_c"]} for x in scored_dev if x["season"] == s],
                           rm["model"])
        if abs(ll_s - dev_replay["candidate_per_season"][s]["ll"]) > TOL:
            fail("candidate dev season %s LL mismatch" % s)

    # sealed numbers vs the sealed results
    sealed_stats = sealed["sealed"]["stats"]
    for method, key in (("model", "model"), ("base", "base"), ("naive", "naive"),
                        ("candidate", "lam_c")):
        got_ll, got_cal, got_se = stats([{"y": x["y"], "lam": x[key]} for x in scored_sealed],
                                        rm["model"] if method in ("model", "candidate") else rm[method])
        want = sealed_stats[method]
        if abs(got_ll - want["ll"]) > TOL:
            fail("sealed %s LL: got %.12f sealed %.12f" % (method, got_ll, want["ll"]))
        if abs(got_cal - want["cal_diff_pp"]) > TOL or abs(got_se - want["cal_se_pp"]) > TOL:
            fail("sealed %s calibration mismatch" % method)
    # virgin-consistency re-check: recomputed shipped sealed LL must
    # reproduce results_virgin.json (the shipped arm's own virgin read)
    vc = sealed["virgin_consistency"]
    if not vc["pass"]:
        fail("sealed results record virgin_consistency pass=false")
    for method in ("model", "base", "naive"):
        got_ll, _, _ = stats([{"y": x["y"], "lam": x[method]} for x in scored_sealed], rm[method])
        want = virgin["arms"]["gate_zero"]["metrics"][method]["3.5"]["ll"]
        if abs(got_ll - want) > TOL:
            fail("virgin-consistency %s: recomputed %.12f virgin %.12f" % (method, got_ll, want))
    # ladder 2.5 / 4.5 (information only)
    for line in ("2.5", "4.5"):
        for method, key in (("model", "model"), ("candidate", "lam_c")):
            got_ll, _, _ = stats([{"y": x["y"], "lam": x[key]} for x in scored_sealed],
                                 rm["model"], line=float(line))
            want = sealed["sealed"]["ladder"][line][method]["ll"]
            if abs(got_ll - want) > TOL:
                fail("sealed %s %s LL mismatch" % (line, method))
    # stats-feed sensitivity
    stats_recs = [x for x in scored_sealed if x["y_stats"] is not None]
    sens = sealed["sealed"]["stats_feed_sensitivity"]
    if len(stats_recs) != sens["n_stats"]:
        fail("sensitivity n_stats %d != %d" % (len(stats_recs), sens["n_stats"]))
    if len(scored_sealed) - len(stats_recs) != sens["n_excluded"]:
        fail("sensitivity n_excluded mismatch")
    for name, key in (("candidate", "lam_c"), ("model", "model")):
        got_ll, got_cal, _ = stats([{"y": x["y_stats"], "lam": x[key]} for x in stats_recs], rm["model"])
        if abs(got_ll - sens[name]["ll"]) > TOL or abs(got_cal - sens[name]["cal_diff_pp"]) > TOL:
            fail("sensitivity %s mismatch" % name)

    # per-match predictions cross-check (factors + probabilities)
    if len(preds) != 228:
        fail("predictions rows %d != 228" % len(preds))
    pred_lookup = {(p["date"], p["match_id"]): p for p in preds}
    for rec in scored_sealed:
        p = pred_lookup.get((rec["date"], rec["mid"]))
        if p is None:
            fail("predictions missing %s %s" % (rec["date"], rec["mid"]))
        if abs(p["factor"] - rec["factor"]) > 1e-12:
            fail("factor mismatch %s" % rec["mid"])
        if p["ref_n"] != rec["ref_n"]:
            fail("ref_n mismatch %s" % rec["mid"])
        for pk, rk in (("p_model", "model"), ("p_base", "base"), ("p_naive", "naive"),
                       ("p_candidate", "lam_c")):
            want_p = nb_over(rec[rk], rm["model"] if rk in ("model", "lam_c") else rm[rk], LINE)
            if abs(p[pk] - want_p) > TOL:
                fail("%s mismatch %s" % (pk, rec["mid"]))
        if p["y"] != rec["y"] or p["y_stats"] != rec["y_stats"] or p["y_ev"] != rec["y_ev"]:
            fail("target mismatch %s" % rec["mid"])

    # verdict derived from the sealed results' own legs (not hardcoded)
    legs = sealed["legs"]
    if not vc["pass"]:
        expected = "STOPPED"
    elif legs["leg1_sealed_ll_le_shipped_and_baselines"] and legs["leg3_all"]:
        expected = "CLEAN PASS" if legs["leg2_calibration"] == "CLEAN" else "PROVISIONAL PASS"
    else:
        expected = "FAIL"
    if legs["leg2_calibration"] == "FAIL":
        expected = "FAIL"
    if sealed["verdict"] != expected:
        fail("verdict %s != legs-derived %s" % (sealed["verdict"], expected))

    # design-seal scan: no sealed match_id in any Q2 output except this read's own artefacts.
    # NOTE (2026-11-30 ~10:40 WIB, coordinator fix): the first run of this
    # scan used raw substring matching and FALSE-POSITIVED on float digits
    # — "4708364" inside CN's ea value 2.375143470836444 and "4708333"
    # inside SE's actual_rate 0.4708333333333333. Neither file holds a KR
    # match_id (both ids absent from cn_matches.csv / se2_matches.csv).
    # The scan now requires a non-digit boundary on both sides, which a
    # genuine match_id occurrence (quoted JSON string, CSV field) always
    # has and a float-embedded digit run never does. No numbers were
    # touched; only the scan predicate changed.
    sealed_ids = {r["mid"] for r in rows if r["season"] == SEALED_SEASON}
    own = {"matches_sealed_2025.csv", "MANIFEST_SEALED.md", "sealed_kr_results.json",
           "sealed_kr_predictions.json", "VERDICT_SEALED.md", "PREREG_SEALED.md",
           "sealed_kr.py", "verify_kr_sealed.py", "build_kr_sealed.py"}
    hits = []
    for path in sorted(Q2.rglob("*")):
        if not path.is_file() or path.name in own or path.suffix in {".pyc"}:
            continue
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue
        for mid in sealed_ids:
            if re.search(r"(?<![0-9])" + re.escape(mid) + r"(?![0-9])", text):
                hits.append((str(path.relative_to(ROOT)), mid))
                break
    if hits:
        fail("design-seal scan: sealed match_id in %s" % hits[:5])

    print("VERIFY PASS: dev guard exact; sealed LL/calibration agree to <=1e-9;")
    print("  factors agree to <=1e-12 on 228 sealed rows; virgin-consistency vs")
    print("  results_virgin.json exact; sensitivity + verdict %s confirmed;" % sealed["verdict"])
    print("  sealed CSV field-identical to kr_matches.csv 2025 rows; design-seal scan clean")
    print("  (sealed ids only in this read's own artefacts).")


if __name__ == "__main__":
    main()
