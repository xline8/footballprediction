"""FIRST-HALF (1H) corner model — production (prediction only).

Adopted from experiment C-2 (experiments/half_corners/, audit
2026-11-07 §2C): a venue-split rating model for first-half corners
per team (the corner/SOT clone recipe), the total distributed as a Negative
Binomial. The pre-registration gate PASSED formally — pooled log loss
on the 4.5 line in the 2024/25+2025/26 test (n=3.503): model 0.6885 vs
division base-rate 0.6901 vs the naive baseline 0.472 x FT corner model
0.6886, calibration -0.36pp (<= 1pp). HONESTY NOTE: the margin over the
naive baseline is only 0.0001 — practically a tie; the gate simply did not
require a minimum margin. Parameters frozen from tuning on the 2023/24
season only (the only honest tuning season; 2022/23 labels are
only 35,6% complete, so that season is trailing history only):
HL=180 days, K=24, NB r=43.03.

1H labels come from the FotMob response warehouse (stats Periods.FirstHalf)
and are cached incrementally in data_enrichment/labels_1h_corners.csv
(new rows are parsed from the JSON store; the rest are read from cache).
Rating keys use normalised names (football_etl.normalize_name)
to bridge FotMob names (labels) and football-data names
(fixtures); teams without history degrade smoothly to the league average
by the shrinkage construction.

There is no first-half corner odds source in the system yet — this output is
probability prediction only, not a value assessment.

Output: predictions_corners_1h_upcoming.csv (its own file; it does not
overwrite any model output).
"""
import csv
import json
import math
import os
from collections import defaultdict
from datetime import date, datetime, timezone

try:
    from paths import BASE
except Exception:
    BASE = os.path.join(os.path.expanduser("~"), "football-data")

import model_sot as _msot  # shared _atomic_text_write
from football_etl import normalize_name


def _load_upcoming():
    """Upcoming fixtures from the xg_raw dump (the same pattern as
    model_sot/model_cards: UTC kickoff still in the future, team names
    mapped into the football-data name space)."""
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    name_maps = {}
    for fn in ("map_full.json", "map_ext.json"):
        p = os.path.join(BASE, "xg_raw", fn)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                name_maps.update(json.load(fh))
    upcoming = []
    for div, slug in FIX_MAP.items():
        p = os.path.join(BASE, "xg_raw", f"{slug}_2026_fixtures.json")
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
        for d in data:
            if d.get("isResult"):
                continue
            dtf = datetime.strptime(d["datetime"], "%Y-%m-%d %H:%M:%S")
            if dtf <= now_naive:
                continue
            home = name_maps.get(f"{div}|{d['h']['title']}", d["h"]["title"])
            away = name_maps.get(f"{div}|{d['a']['title']}", d["a"]["title"])
            upcoming.append({"div": div, "date": dtf.date().isoformat(),
                             "home": home, "away": away})
    return upcoming

OUT = os.path.join(BASE, "predictions_corners_1h_upcoming.csv")
INDEX = os.path.join(BASE, "data_enrichment", "fotmob_full_index.csv")
LABELS_CACHE = os.path.join(BASE, "data_enrichment", "labels_1h_corners.csv")
FIX_MAP = _msot.FIX_MAP  # div -> fixture dump slug (same source)

TOP5 = ["E0", "D1", "I1", "SP1", "F1"]
HL = 180.0
K_PRIOR = 24.0
NB_R = 43.03
FALLBACK_1H = (2.7, 2.1)
LINES = [2.5, 3.5, 4.5, 5.5, 6.5]
REC_LINES = [3.5, 4.5, 5.5]   # lines that passed gate verification
CACHE_COLS = ["div", "season", "date", "home", "away", "fotmob_match_id",
              "corners_1h_h", "corners_1h_a", "corners_1h_total",
              "has_1h_corners"]


# ------------------------------------------------------------------ labels
def _period_corners(period):
    """[home, away] corners from one Periods entry, or None.
    Exactly the audit/experiment probe: match on the key/title 'corners'."""
    if not period:
        return None
    for grp in period.get("stats", []) or []:
        for st in grp.get("stats", []) or []:
            name = st.get("key") or st.get("title") or st.get("name")
            if name in ("corners", "Corners"):
                vals = st.get("stats") or []
                if len(vals) >= 2 and vals[0] is not None and vals[1] is not None:
                    return int(vals[0]), int(vals[1])
    return None


def refresh_labels():
    """Incremental 1H label cache from the FotMob warehouse index.

    Returns a list of labelled matches (dicts) for the top-5 divisions.
    Index rows already in the cache are not re-parsed.
    """
    cached = {}
    if os.path.exists(LABELS_CACHE):
        with open(LABELS_CACHE, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                cached[r["fotmob_match_id"]] = r
    if not os.path.exists(INDEX):
        print(f"  ! warehouse index does not exist: {INDEX}")
        return []
    new_rows = []
    with open(INDEX, newline="", encoding="utf-8") as fh:
        index_rows = list(csv.DictReader(fh))
    for r in index_rows:
        if r["div"] not in TOP5 or r["fotmob_match_id"] in cached:
            continue
        out = {"div": r["div"], "season": r["season"], "date": r["date"],
               "home": r["home"], "away": r["away"],
               "fotmob_match_id": r["fotmob_match_id"],
               "corners_1h_h": "", "corners_1h_a": "",
               "corners_1h_total": "", "has_1h_corners": 0}
        try:
            with open(os.path.join(BASE, r["path"]), encoding="utf-8") as fh:
                doc = json.load(fh)
            periods = ((doc.get("content", {}).get("stats") or {})
                       .get("Periods") or {})
            c1 = _period_corners(periods.get("FirstHalf"))
            if c1 is not None:
                out["corners_1h_h"], out["corners_1h_a"] = c1
                out["corners_1h_total"] = c1[0] + c1[1]
                out["has_1h_corners"] = 1
        except Exception:
            pass
        cached[r["fotmob_match_id"]] = out
        new_rows.append(out)
    if new_rows:
        all_rows = sorted(cached.values(),
                          key=lambda x: (x["date"], x["div"], x["home"]))

        def _write(f):
            w = csv.DictWriter(f, fieldnames=CACHE_COLS)
            w.writeheader()
            w.writerows(all_rows)
        _msot._atomic_text_write(LABELS_CACHE, _write)
        print(f"  1H labels: +{len(new_rows)} new rows parsed from the warehouse")
    labelled = []
    for r in cached.values():
        if r["div"] in TOP5 and int(r["has_1h_corners"] or 0):
            labelled.append({
                "div": r["div"], "date": r["date"],
                "day": date.fromisoformat(r["date"]).toordinal(),
                "home": normalize_name(r["home"]),
                "away": normalize_name(r["away"]),
                "c1h": int(r["corners_1h_h"]), "c1a": int(r["corners_1h_a"]),
            })
    labelled.sort(key=lambda m: (m["date"], m["div"], m["home"]))
    return labelled


# ------------------------------------------------------- decayed ratings
# Exact port from experiments/half_corners (Decayed + Ratings).
class Decayed:
    __slots__ = ("s", "w", "last", "hl")

    def __init__(self, hl):
        self.s = 0.0
        self.w = 0.0
        self.last = None
        self.hl = hl

    def _decay(self, day):
        if self.last is not None and day > self.last:
            f = 0.5 ** ((day - self.last) / self.hl)
            self.s *= f
            self.w *= f
        self.last = day

    def value_at(self, day):
        self._decay(day)
        return self.s, self.w

    def add(self, day, x):
        self._decay(day)
        self.s += x
        self.w += 1.0


class Ratings:
    """Venue-split 1H corner for/against ratings (the SOT clone recipe)."""

    def __init__(self, hl, k):
        self.hl, self.k = hl, k
        self.lg_h = defaultdict(lambda: Decayed(hl))
        self.lg_a = defaultdict(lambda: Decayed(hl))
        self.att_h = defaultdict(lambda: Decayed(hl))
        self.def_h = defaultdict(lambda: Decayed(hl))
        self.att_a = defaultdict(lambda: Decayed(hl))
        self.def_a = defaultdict(lambda: Decayed(hl))

    def league_mu(self, div, day):
        s_h, w_h = self.lg_h[div].value_at(day)
        s_a, w_a = self.lg_a[div].value_at(day)
        mu_h = s_h / w_h if w_h > 0 else FALLBACK_1H[0]
        mu_a = s_a / w_a if w_a > 0 else FALLBACK_1H[1]
        return mu_h, mu_a

    def _shrunk(self, obj, day, mu):
        s, w = obj.value_at(day)
        return (s + self.k * mu) / (w + self.k)

    def predict(self, div, home, away, day):
        mu_h, mu_a = self.league_mu(div, day)
        exp_h = mu_h * (self._shrunk(self.att_h[(div, home)], day, mu_h) / mu_h) \
                     * (self._shrunk(self.def_a[(div, away)], day, mu_h) / mu_h)
        exp_a = mu_a * (self._shrunk(self.att_a[(div, away)], day, mu_a) / mu_a) \
                     * (self._shrunk(self.def_h[(div, home)], day, mu_a) / mu_a)
        return exp_h, exp_a

    def update(self, div, home, away, day, v_h, v_a):
        self.att_h[(div, home)].add(day, v_h)
        self.def_h[(div, home)].add(day, v_a)
        self.att_a[(div, away)].add(day, v_a)
        self.def_a[(div, away)].add(day, v_h)
        self.lg_h[div].add(day, v_h)
        self.lg_a[div].add(day, v_a)


def nb_over(lam, r, line):
    """P(X > line), X ~ NegBin(mean=lam, size=r) — experiment port."""
    k_max = int(math.floor(line))
    q = lam / (r + lam)
    term = (r / (r + lam)) ** r
    cdf = term
    for k in range(1, k_max + 1):
        term *= (k - 1 + r) / k * q
        cdf += term
    return min(max(1.0 - cdf, 0.0), 1.0)


# -------------------------------------------------------------------- main
def predict_upcoming():
    labelled = refresh_labels()
    if not labelled:
        print("  ! no 1H corner labels — prediction skipped")
        return 0
    rt = Ratings(HL, K_PRIOR)
    for m in labelled:
        rt.update(m["div"], m["home"], m["away"], m["day"], m["c1h"], m["c1a"])
    print(f"  rating state built from {len(labelled):,} 1H-labelled matches")

    upcoming = _load_upcoming()
    if not upcoming:
        print("  ! no upcoming fixtures")
        return 0

    rows = []
    # Chronological: the Decayed state is lazy & order-sensitive across dates.
    for fx in sorted(upcoming, key=lambda x: x["date"]):
        day = date.fromisoformat(fx["date"]).toordinal()
        exp_h, exp_a = rt.predict(fx["div"], normalize_name(fx["home"]),
                                  normalize_name(fx["away"]), day)
        exp_t = exp_h + exp_a
        probs = {ln: nb_over(exp_t, NB_R, ln) for ln in LINES}
        best = None
        for ln in REC_LINES:
            p_over = probs[ln]
            for side, p in (("Over", p_over), ("Under", 1.0 - p_over)):
                if best is None or p > best[2]:
                    best = (ln, side, p)
        rec_line, rec_side, rec_p = best
        rows.append({
            "div": fx["div"], "date": fx["date"], "home": fx["home"],
            "away": fx["away"],
            "exp_corners_1h_home": round(exp_h, 3),
            "exp_corners_1h_away": round(exp_a, 3),
            "exp_corners_1h_total": round(exp_t, 3),
            "rec_line": rec_line, "rec_side": rec_side,
            "recommendation": f"{rec_side} {rec_line}",
            "rec_prob": round(rec_p, 4),
            **{f"p_over_{ln}": round(probs[ln], 4) for ln in LINES},
        })

    cols = ["div", "date", "home", "away", "exp_corners_1h_home",
            "exp_corners_1h_away", "exp_corners_1h_total", "rec_line",
            "rec_side", "recommendation", "rec_prob"] + \
           [f"p_over_{ln}" for ln in LINES]

    def _write(f):
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    _msot._atomic_text_write(OUT, _write)
    print(f"  {len(rows)} upcoming 1H-corner predictions -> {OUT}")
    return len(rows)


if __name__ == "__main__":
    print("=== predict upcoming first-half corner fixtures ===")
    predict_upcoming()
