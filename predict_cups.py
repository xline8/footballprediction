#!/usr/bin/env python3
"""predict_cups.py — cup prediction (EFL Cup + DFB Pokal), including corners.

Data source: the tipsterarea scrape (ta/fixtures.csv, ta/odds_1x2_snapshots.csv)
— WITHOUT API-Football. Cup results do NOT enter the league model training data and
cup rows are NOT mixed into predictions_upcoming.csv (pure league).

Rules:
  - Only matches between teams mapped to league data (E0/E1/E2/E3,
    D1/D2) are predicted; the rest are recorded as skipped.
  - Goals model: model_v2.DC fitted per division from all_matches_clean.csv.
    Cross-division matches: the home lambda uses the home attack from the home
    team's division fit vs the away defence from the away team's division fit, and vice versa for
    away. The total lambda is anchored: by default to the average total goals of the two
    divisions; for cups, blended with the measured cup goal rate from
    ta/results.csv (linear ramp weight n/100, full when n FT >= 100). The home:away lambda
    ratio is preserved. This is a
    deliberate simplification: cross-division calibration is not modelled
    (separate grading will show its quality).
  - Corners: rolling shots from the last 5 league matches per team (home division) +
    the league base-rate of the home team's division. If either team has < 3 recent
    league matches with shots data, corners are skipped (goals still run).

Output:
  predictions_cups_upcoming.csv      — goals/1X2/DC/O-U/BTTS predictions
  predictions_corners_cups.csv       — corner predictions
"""
import os
import sys
import csv
import json
import math
from collections import defaultdict, deque
from datetime import datetime, date, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from football_etl import normalize_name
from model_v2 import DC, xg_key
from features import _load_xg_map

CUP_LEAGUES = {"England - EFL Cup": "EFL Cup", "Germany - Cup Germany": "DFB Pokal"}
DIVS = ("E0", "E1", "E2", "E3", "D1", "D2")
DIV_ORDER = {"E0": 0, "E1": 1, "E2": 2, "E3": 3, "D1": 0, "D2": 1}
# Cup name -> league name aliases (normalize_name), for spelling deviations.
CUP_ALIAS = {
    "dynamo dresden": "dresden",
    "borussia m gladbach": "monchengladbach",
    "karlsruher": "karlsruhe",
    "fleetwood": "fleetwood town",
    "peterborough": "peterboro",
}

DATA = os.path.join(BASE_DIR, "all_matches_clean.csv")
FIX = os.path.join(BASE_DIR, "ta", "fixtures.csv")
ODDS1x2 = os.path.join(BASE_DIR, "ta", "odds_1x2_snapshots.csv")
PARAMS = os.path.join(BASE_DIR, "ta", "corner_params.json")
RESULTS = os.path.join(BASE_DIR, "ta", "results.csv")
OUT_GOL = os.path.join(BASE_DIR, "predictions_cups_upcoming.csv")
OUT_CORNER = os.path.join(BASE_DIR, "predictions_corners_cups.csv")

HALF_LIFE = 270.0
MAX_TRAIN = 4000
LINES = (6.5, 7.5, 8.5, 9.5, 10.5, 11.5)
CORNER_BAND = (8.5, 9.5, 10.5)

# Cup total-goals anchor configuration (P3). The match total lambda is anchored to
# a blend of the rating total (the average total goals of the two divisions) with the measured cup
# goal rate from ta/results.csv. When n FT >= MIN_N_FULL, use the full cup
# rate; below that blend 50/50. The home:away lambda ratio does not change
# (both lambdas are scaled by the same factor).
CUP_CONF = {"min_n_full": 100}


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _norm(x):
    a = CUP_ALIAS.get(x.lower())
    return normalize_name(a if a else x)


# --- loading all_matches (all divisions needed) ---
def _load_matches():
    matches = []
    xg_map = _load_xg_map()
    with open(DATA, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["Div"] not in DIVS or not r["Date"] or r["FTR"] not in ("H", "D", "A"):
                continue
            yh, ya = _num(r["FTHG"]), _num(r["FTAG"])
            hs, as_ = _num(r["HS"]), _num(r["AS"])
            hc, ac = _num(r["HC"]), _num(r["AC"])
            if yh is None or ya is None:
                continue
            xgh, xga = xg_map.get(xg_key(r["Div"], r["Date"],
                                         _norm(r["HomeTeam"]), _norm(r["AwayTeam"])),
                                  (None, None))
            matches.append({
                "div": r["Div"],
                "date": datetime.strptime(r["Date"], "%Y-%m-%d").date(),
                "season": r["Season"],
                "home": _norm(r["HomeTeam"]), "away": _norm(r["AwayTeam"]),
                "yh": int(yh), "ya": int(ya), "xgh": xgh, "xga": xga,
                "hs": int(hs) if hs is not None else None,
                "as": int(as_) if as_ is not None else None,
                "hc": int(hc) if hc is not None else None,
                "ac": int(ac) if ac is not None else None,
            })
    matches.sort(key=lambda m: m["date"])
    return matches


def _team_div_map(matches):
    """team (normalised) -> home division (latest division, high-tier preference)."""
    best = {}
    for m in matches:
        key = (m["home"], m["div"])
        if key not in best or m["season"] > best[key]:
            best[key] = m["season"]
    teamdiv = defaultdict(list)
    for (t, d), s in best.items():
        teamdiv[t].append((d, s))
    out = {}
    for t, opts in teamdiv.items():
        maxs = max(s for d, s in opts)
        divs = sorted([d for d, s in opts if s == maxs], key=lambda d: DIV_ORDER[d])
        out[t] = divs[0]
    return out


def _division_games(matches, div):
    return [(m["home"], m["away"], m["yh"], m["ya"],
             m["xgh"], m["xga"], m["date"])
            for m in matches if m["div"] == div]


def _avg_total(matches, div):
    g = [m for m in matches if m["div"] == div]
    if not g:
        return 2.7
    return sum(m["yh"] + m["ya"] for m in g) / len(g)


_cup_rate_cache = None


def _cup_goal_rate():
    """Measured cup goal rate per competition from ta/results.csv.

    Return {comp: (avg_total_goals, n_ft)} for competitions that have
    FT results. Cached per run.
    """
    global _cup_rate_cache
    if _cup_rate_cache is None:
        agg = {}
        with open(RESULTS, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                comp = CUP_LEAGUES.get(r.get("league", ""))
                if not comp or r.get("status") != "FT":
                    continue
                try:
                    sh, sa = int(r["score_h"]), int(r["score_a"])
                except (TypeError, ValueError):
                    continue
                agg.setdefault(comp, []).append(sh + sa)
        _cup_rate_cache = {c: (sum(v) / len(v), len(v))
                           for c, v in agg.items()}
    return _cup_rate_cache


# --- per-division goals model (cached per run) ---
_model_cache = {}
_avg_cache = {}


def _get_model(matches, div, cutoff):
    if div in _model_cache:
        return _model_cache[div]
    games = _division_games(matches, div)
    dc = DC()
    if len(games) >= 50:
        dc.fit(games[-MAX_TRAIN:], cutoff, HALF_LIFE)
    _model_cache[div] = dc
    _avg_cache[div] = _avg_total(matches, div)
    return dc


def cross_lambdas(matches, dh, da, home, away, cutoff, cup_comp=None):
    """Cross-division lambdas, scaled to the total-goals anchor.

    Default anchor = the average total goals of the two divisions. If cup_comp is given
    (a cup), the anchor is blended with the measured cup goal rate (see CUP_CONF).
    The home:away lambda ratio is preserved (both lambdas are scaled by the
    same factor s).
    """
    mh = _get_model(matches, dh, cutoff)
    ma = _get_model(matches, da, cutoff)
    # the fitted rho of both divisions is returned too: the caller used to
    # discard it and compute probabilities with a fresh DC()
    # (default rho -0.07) whatever the per-division fit produced.
    rho = (mh.rho + ma.rho) / 2.0
    avg_h = _avg_cache[dh]
    avg_a = _avg_cache[da]
    lh_raw = math.exp(mh.a.get(home, 0.0) + ma.d.get(away, 0.0) + mh.h)
    la_raw = math.exp(ma.a.get(away, 0.0) + mh.d.get(home, 0.0))
    tot = lh_raw + la_raw
    rating_total = (avg_h + avg_a) / 2.0
    target = rating_total
    if cup_comp:
        rate, n = _cup_goal_rate().get(cup_comp, (None, 0))
        if rate is not None:
            # Linear ramp weight w = n/min_n_full (full at n >= 100).
            # The old version had a cliff at n=100: w jumped 0.5 -> 1.0
            # overnight and shifted all lambdas for that competition.
            w = min(1.0, n / CUP_CONF["min_n_full"])
            target = w * rate + (1.0 - w) * rating_total
    if tot <= 0:
        s = 1.0
    else:
        s = target / tot
    return lh_raw * s, la_raw * s, rho


# --- corners (code equivalent to model_corners_v3, read from all_matches) ---
def _rolling_shots(matches, team, cutoff):
    """The team's last 5 league matches before the cutoff, from that team's viewpoint:
    a list of (this_team_shots, opponent_shots). Matches without shots data are skipped."""
    out = []
    for m in reversed(matches):
        if m["date"] >= cutoff:
            continue
        if m["home"] == team:
            own, opp = m["hs"], m["as"]
        elif m["away"] == team:
            own, opp = m["as"], m["hs"]
        else:
            continue
        if own is None or opp is None:
            continue
        out.append((own, opp))
        if len(out) >= 5:
            break
    return out


def _stats_window(matches, div, cutoff):
    """Division corner base-rate (HC/AC) + L (average shots per team per match),
    equivalent to model_corners_v3 stats_window."""
    gh = ga = gsum = nry = dmu = 0.0
    ws = wsum_shots = 0.0
    for m in matches:
        if m["div"] != div or m["date"] >= cutoff:
            continue
        hc = m["hc"] if m["hc"] is not None else 0
        ac = m["ac"] if m["ac"] is not None else 0
        w = 0.5 ** ((cutoff - m["date"]).days / HALF_LIFE)
        gh += w * hc
        ga += w * ac
        gsum += 2 * w
        nry += w * (hc + ac) ** 2
        if m["hs"] is not None and m["as"] is not None:
            ws += w * (m["hs"] + m["as"])
            wsum_shots += 2 * w
    # The same as model_corners_v3: dmu is the final weighted corner total,
    # not an accumulation of a running cumulative sum (order-dependent).
    dmu = gh + ga
    if gsum <= 0 or dmu <= 0:
        return 5.0, 5.0, 10.0, 1.18, 12.0
    base_h = gh * 2 / gsum
    base_a = ga * 2 / gsum
    r_base = nry / dmu
    L = ws / wsum_shots if wsum_shots > 0 else 12.0
    return base_h, base_a, base_h + base_a, r_base, L


REL_LO, REL_HI = 0.6, 1.7


def _rel_factor(shots, idx, L):
    """One-direction relative factor (equivalent to model_corners_v3 rel_factors):
    idx 0 = shots created by that team, idx 1 = shots allowed,
    normalised to L = average shots per team per match in the reference division."""
    if not shots or L is None or L <= 0:
        return 1.0
    vals = [x[idx] for x in shots if x[0] is not None and x[1] is not None]
    if not vals:
        return 1.0
    avg = sum(vals) / len(vals)
    return _clamp(avg / L, REL_LO, REL_HI)


def corner_mu(matches, home, away, dh, da, cutoff):
    """Match corner mu (equivalent to model_corners_v3 mu_cs): the home division base-rate
    multiplied by both teams' relative shots factors; L from the home division data."""
    bh, ba, bmu, r_base, L = _stats_window(matches, dh, cutoff)
    shots_h = _rolling_shots(matches, home, cutoff)
    shots_a = _rolling_shots(matches, away, cutoff)
    fhp = _rel_factor(shots_h, 0, L)
    fhc = _rel_factor(shots_h, 1, L)
    fap = _rel_factor(shots_a, 0, L)
    fac = _rel_factor(shots_a, 1, L)
    gamma = _corner_gamma()
    return (bh * (fhp * fac) ** gamma + ba * (fap * fhc) ** gamma)


_gamma_cache = None


def _corner_gamma():
    global _gamma_cache
    if _gamma_cache is None:
        try:
            with open(PARAMS) as f:
                _gamma_cache = json.load(f).get("gamma", 0.15)
        except Exception:
            _gamma_cache = 0.15
    return _gamma_cache


_r_star_cache = None


def _corner_r_star():
    """Corner dispersion from corner_params.json (key 'r').

    main() used to use a hard-coded 1.1868 constant — the params value
    when that constant was written — so a params refit never
    changed the cup corner probabilities.
    """
    global _r_star_cache
    if _r_star_cache is None:
        try:
            with open(PARAMS) as f:
                _r_star_cache = json.load(f).get("r", 1.1868)
        except Exception:
            _r_star_cache = 1.1868
    return _r_star_cache


# --- output ---
GOL_COLS = ["div", "date", "time", "home", "away", "game_id", "competition",
            "div_home", "div_away", "lam_h", "lam_a",
            "ph_dc", "pd_dc", "pa_dc",
            "p_over_dc", "p_over15_dc", "p_over35_dc", "p_btts",
            "p_dc_1x", "p_dc_x2", "p_dc_12",
            "p_adv_h", "p_adv_a",
            "b365h", "b365d", "b365a"]

CORNER_COLS = ["div", "date", "home", "away", "game_id", "competition", "div_home", "div_away",
               "mu_shots_cs", "r_cs", "rec_line", "rec_side", "recommendation",
               "rec_prob"] + [f"p_gt_{ln}" for ln in LINES]


def pmf_k(mu, k):
    tot = []
    for x in range(51):
        logc = math.lgamma(x + k) - math.lgamma(k) - math.lgamma(x + 1)
        tot.append(math.exp(logc + k * math.log(k / (k + mu)) + x * math.log(mu / (k + mu))))
    s = sum(tot)
    return [p / s for p in tot]


def p_gt_frame(mu, r, ln):
    k = mu / (r - 1.0) if r > 1.02 else 1e9
    pmf = pmf_k(mu, k)
    return sum(pmf[int(ln) + 1:])


def p_adv(ph, pd, pa, lh, la, rho=None):
    """Advance probability for a SINGLE-leg tie from the 90-minute probs.

    - ph/pd/pa = the current 90-minute probabilities (home/draw/away).
    - q_h = the chance the home side advances if 90 minutes are drawn:
        λ_ET = λ × 30/90, the same DC/Poisson distribution; if ET is drawn, a
        strength-weighted penalty shootout q_pens_h = ph/(ph+pa) (fallback 0.5).
    - p_adv_h = ph + pd·q_h ; p_adv_a = pa + pd·(1−q_h).
    Only meaningful for a single-leg format (EFL Cup & DFB Pokal are now that);
    a two-leg/replay format -> the columns are emptied, not forced.
    """
    if lh <= 0 or la <= 0:
        return None, None
    dc = DC()
    if rho is not None:
        dc.rho = rho
    et = dc.probs(lh / 3.0, la / 3.0)
    et_ph, et_pd = et["ph"], et["pd"]
    denom = ph + pa
    q_pens = ph / denom if denom > 0 else 0.5
    q_h = et_ph + et_pd * q_pens
    return ph + pd * q_h, pa + pd * (1.0 - q_h)


def _fixture_still_open(d, t, now_utc):
    """True if an NS fixture has not kicked off at now_utc (naive UTC).

    TA times are treated as UTC, consistent with the ta_model kickoff
    discipline. An empty/corrupt time preserves the date-only
    behaviour (the fixture is kept). This predicate was extracted from
    main (round 12 audit, D12-10) in round 13 so it is unit-testable —
    the prematch filter logic had already produced findings in two consecutive
    audit rounds without a single test.
    """
    t = (t or "").strip()
    if not t:
        return True
    try:
        ko = datetime.combine(d, datetime.strptime(t, "%H:%M").time())
    except ValueError:
        return True
    return ko > now_utc


def main():
    matches = _load_matches()
    teamdiv = _team_div_map(matches)
    # TA fixture dates are UTC dates: use the UTC date as in
    # football_etl.load_fixtures on the league path. The local date (WIB)
    # dropped UTC-evening matches from the prediction set on a morning run after
    # local midnight, and shifted the form window by half a
    # day from the fixture date basis (round 6 audit).
    today = datetime.now(timezone.utc).date()
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    # load cup fixtures
    fixtures = []
    with open(FIX, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            league = r.get("league", "")
            if league not in CUP_LEAGUES or r.get("status") != "NS":
                continue
            d = datetime.strptime(r["date"], "%Y-%m-%d").date()
            if d < today:
                continue
            # D12-10: NS status alone is not enough on an afternoon rerun —
            # a match whose kickoff has already passed (status not yet
            # changed in fixtures.csv) must not be predicted again.
            if not _fixture_still_open(d, r.get("time"), now_utc):
                continue
            fixtures.append({
                "league": league, "comp": CUP_LEAGUES[league],
                "date": d, "time": r.get("time", ""),
                "home": r["home"].strip(), "away": r["away"].strip(),
                "game_id": r["game_id"],
            })
    fixtures.sort(key=lambda x: (x["date"], x["home"]))

    # the LATEST 1X2 odds per game_id — the file is append-only and
    # the old version took the FIRST row per game (the oldest snapshot).
    # The comparison uses parsed times: raw strings sort wrongly
    # across offsets (28 matches chose a stale row — round 3 audit).
    def _capdt(s):
        try:
            return datetime.strptime(s or "", "%Y-%m-%dT%H:%M:%S%z")
        except (ValueError, TypeError):
            return datetime.min.replace(tzinfo=timezone.utc)

    odds = {}
    odds_cap = {}
    with open(ODDS1x2, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            gid = r["game_id"]
            cap = _capdt(r.get("captured_at"))
            if gid not in odds or cap >= odds_cap[gid]:
                odds[gid] = (r.get("o1"), r.get("ox"), r.get("o2"))
                odds_cap[gid] = cap

    gol_rows, corner_rows, skipped = [], [], []
    for fx in fixtures:
        hd = teamdiv.get(_norm(fx["home"]))
        ad = teamdiv.get(_norm(fx["away"]))
        if hd is None or ad is None:
            skipped.append((fx["comp"], fx["date"].isoformat(), fx["home"], fx["away"],
                            f"team not mapped to a league ({fx['home']}->{hd}, {fx['away']}->{ad})"))
            continue

        # goals
        try:
            lh, la, rho = cross_lambdas(matches, hd, ad, _norm(fx["home"]), _norm(fx["away"]),
                                        today, fx["comp"])
        except Exception as e:
            skipped.append((fx["comp"], fx["date"].isoformat(), fx["home"], fx["away"],
                            f"model failed: {e}"))
            continue
        m = DC()
        m.rho = rho
        pr = {"ph": 0.0, "pd": 0.0, "pa": 0.0, "over": 0.0,
              "over15": 0.0, "over35": 0.0, "btts": 0.0}
        if lh > 0 and la > 0:
            pr = m.probs(lh, la)
        go = odds.get(fx["game_id"], (None, None, None))
        padv_h, padv_a = p_adv(pr["ph"], pr["pd"], pr["pa"], lh, la, rho=rho)
        gol_rows.append({
            "div": hd if hd == ad else f"{hd}/{ad}",
            "date": fx["date"].isoformat(), "time": fx["time"],
            "home": fx["home"], "away": fx["away"], "game_id": fx["game_id"],
            "competition": fx["comp"],
            "div_home": hd, "div_away": ad,
            "lam_h": round(lh, 3), "lam_a": round(la, 3),
            "ph_dc": round(pr["ph"], 4), "pd_dc": round(pr["pd"], 4),
            "pa_dc": round(pr["pa"], 4),
            "p_over_dc": round(pr["over"], 4),
            "p_over15_dc": round(pr["over15"], 4),
            "p_over35_dc": round(pr["over35"], 4),
            "p_btts": round(pr["btts"], 4),
            "p_dc_1x": round(pr["ph"] + pr["pd"], 4),
            "p_dc_x2": round(pr["pd"] + pr["pa"], 4),
            "p_dc_12": round(pr["ph"] + pr["pa"], 4),
            "p_adv_h": round(padv_h, 4) if padv_h is not None else "",
            "p_adv_a": round(padv_a, 4) if padv_a is not None else "",
            "b365h": go[0], "b365d": go[1], "b365a": go[2],
        })

        # corner
        shots_h = _rolling_shots(matches, _norm(fx["home"]), today)
        shots_a = _rolling_shots(matches, _norm(fx["away"]), today)
        if len(shots_h) < 3 or len(shots_a) < 3:
            skipped.append((fx["comp"], fx["date"].isoformat(), fx["home"], fx["away"],
                            "insufficient corner data (<3 recent league matches)"))
            continue
        mu = corner_mu(matches, _norm(fx["home"]), _norm(fx["away"]), hd, ad, today)
        r_star = _corner_r_star()
        rec_line = min(CORNER_BAND, key=lambda L: abs((L + 0.5) - mu))
        p_l = p_gt_frame(mu, r_star, rec_line)
        rec_side = "Over" if p_l >= 0.5 else "Under"
        rec_prob = p_l if rec_side == "Over" else 1.0 - p_l
        row = {
            "div": hd if hd == ad else f"{hd}/{ad}",
            "date": fx["date"].isoformat(), "home": fx["home"], "away": fx["away"],
            "game_id": fx["game_id"],
            "competition": fx["comp"], "div_home": hd, "div_away": ad,
            "mu_shots_cs": round(mu, 2), "r_cs": round(r_star, 3),
            "rec_line": rec_line, "rec_side": rec_side,
            "recommendation": f"{rec_side} {rec_line}", "rec_prob": round(rec_prob, 4),
        }
        for ln in LINES:
            row[f"p_gt_{ln}"] = round(p_gt_frame(mu, r_star, ln), 4)
        corner_rows.append(row)

    def write(path, rows, cols):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)

    write(OUT_GOL, gol_rows, GOL_COLS)
    write(OUT_CORNER, corner_rows, CORNER_COLS)

    print(f"cup goals predictions: {len(gol_rows)} -> {OUT_GOL}")
    print(f"cup corner predictions: {len(corner_rows)} -> {OUT_CORNER}")
    print(f"skipped: {len(skipped)}")
    for s in skipped:
        print("   -", s[0], s[1], f"{s[2]} v {s[3]}", "|", s[4])
    # Honest status for the daily chain: cup fixtures EXIST but zero
    # goals predictions = an anomaly (all ties failed to map), not a day
    # without cups. A day without cup fixtures stays 'success'.
    status = "failed" if (fixtures and not gol_rows) else "success"
    return {"n_gol": len(gol_rows), "n_corner": len(corner_rows),
            "skipped": skipped, "n_fixtures": len(fixtures),
            "status": status}


if __name__ == "__main__":
    main()
