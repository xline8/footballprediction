"""Yellow-card model (total yellows per match) for upcoming fixtures.

Recipe from the experiments/cards_model experiment (audit
MODEL_AUDIT_2026-11-07 §3C, decision to run all opportunities
2026-11-07): a clone of the corner/SOT v1 rating recipe — exponentially
decayed per-venue card attack/defence ratings, shrunk toward the league
average, line probabilities from a Negative Binomial. NO referee term:
the audit measured between-referee excess variance ≈ 0.000 in E0 (the only
division with referee names in the clean file).

Parameters frozen from the tuning window ONLY (walk-forward seasons
2020/21–2022/23, warm-up from 2017/18):
  HL = 270 days (grid {180, 270, 365} — the tuning curve is almost flat:
  LL@4.5 0.6367 / 0.6366 / 0.6369, so the choice is not sensitive);
  NB r = 112.39 (method-of-moments from tuning residuals around
  match-specific means; the marginal estimate ≈31–38 in the audit is a different
  quantity — the ratings absorb most of the marginal overdispersion, the same
  estimation route as SOT v5 r = 79.94);
  prior shrinkage K = 8 match-equivalents.

Recipe verification (run_cards_experiment.py, walk-forward test seasons
2023/24–2025/26, n=5.255, main line 4.5, pooled log loss — smaller
is better):
  model 0.6555 | division base-rate baseline 0.6634 | naive trailing-10
  baseline 0.6623; calibration @4.5 +0.90pp (gate limit ≤1pp);
  worst division vs baseline (a): E0 +0.0001 (limit +0.003).
  Context lines: @3.5 model 0.6705, @5.5 model 0.5225 — the model also
  beats both baselines on those two lines.
Adoption gate (pre-registered in audit §3C): LL@4.5 beats BOTH
baselines, |calibration| ≤ 1pp, no division worse than
baseline (a) by > 0.003 — PASSED.

Honesty notes carried over from the experiment: pooled calibration passes
narrowly and is season-dependent (2023/24 −1.82pp, 2024/25 +2.81pp);
per-division calibration for I1 is poor for the model AND the baseline (+4.47pp);
E0 adds almost nothing over the base rate. No per-division patches
without a separate backtest (a standing lesson of the SOT programme).
And as with SOT/corners: no card odds are captured by the system yet,
so the betting value of this model is unproven — accuracy first.

Mode:
  python model_cards.py --predict   # predict upcoming fixtures
Output:
  predictions_cards_upcoming.csv    # columns parallel to predictions_sot_upcoming.csv
"""
import os
import csv
import json
import math
import sys
import tempfile
from collections import defaultdict
from datetime import date, datetime, timezone

# Directories from paths (single source of truth), the same pattern
# as model_sot.py / model_corners_v3.py.
try:
    from paths import BASE, DATA_CLEAN as DATA
except Exception:
    BASE = os.path.join(os.path.expanduser("~"), "football-data")
    DATA = os.path.join(BASE, "all_matches_clean.csv")
UPCOMING_OUT = os.path.join(BASE, "predictions_cards_upcoming.csv")
FIX_MAP = {"E0": "EPL", "SP1": "La_liga", "D1": "Bundesliga",
           "I1": "Serie_A", "F1": "Ligue_1"}
TOP5 = tuple(FIX_MAP)

HL = 270.0          # half-life decay (days) — tuned 2020/21–2022/23
K_PRIOR = 8.0       # prior shrinkage (match-equivalents)
NB_R = 112.39       # negative binomial size (tuning residuals, frozen)
LINES = [2.5, 3.5, 4.5, 5.5, 6.5]   # verified lines: 3.5/4.5/5.5
FB_MU_H, FB_MU_A = 2.15, 1.95       # fallback for a division without history


def _atomic_text_write(path, writer, newline=""):
    """Write a text artefact in full before publishing it to readers
    (the same pattern as model_sot.py)."""
    out_dir = os.path.dirname(os.path.abspath(path))
    os.makedirs(out_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        prefix=f".{os.path.basename(path)}.", suffix=".tmp", dir=out_dir)
    try:
        try:
            f = os.fdopen(fd, "w", newline=newline, encoding="utf-8")
        except Exception:
            os.close(fd)
            raise
        with f:
            writer(f)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.chmod(tmp_path, os.stat(path).st_mode & 0o777)
        except OSError:
            os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


# ------------------------------------------------------- decayed ratings
class Decayed:
    """(weighted sum, weight) with lazy exponential decay; hl in days.
    Copied from experiments/cards_model/run_cards_experiment.py so the
    production numbers match the verified ones."""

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


class TeamState:
    __slots__ = ("att_h", "def_h", "att_a", "def_a")

    def __init__(self, hl):
        self.att_h = Decayed(hl)   # cards received at home
        self.def_h = Decayed(hl)   # opponent cards (conceded) at home
        self.att_a = Decayed(hl)
        self.def_a = Decayed(hl)


class LeagueState:
    __slots__ = ("mu_h", "mu_a")

    def __init__(self, hl):
        self.mu_h = Decayed(hl)
        self.mu_a = Decayed(hl)


def _shrunk_rate(stat, day, mu):
    s, w = stat.value_at(day)
    return (s + K_PRIOR * mu) / (w + K_PRIOR)


class CardsState:
    """Card rating state from the full clean history (top-5)."""

    def __init__(self):
        self.leagues = defaultdict(lambda: LeagueState(HL))
        self.teams = defaultdict(lambda: TeamState(HL))

    def league_mu(self, div, day):
        lg = self.leagues[div]
        s_h, w_h = lg.mu_h.value_at(day)
        s_a, w_a = lg.mu_a.value_at(day)
        mu_h = s_h / w_h if w_h > 0 else FB_MU_H
        mu_a = s_a / w_a if w_a > 0 else FB_MU_A
        return mu_h, mu_a

    def predict(self, div, home, away, day):
        """(exp_home, exp_away) yellow cards — the exact experiment formula:
        exp_home = mu_h * att_h(home)/mu_h shrunk relative *
        def_a(away) relative; mirrored for away."""
        mu_h, mu_a = self.league_mu(div, day)
        th = self.teams[(div, home)]
        ta = self.teams[(div, away)]
        exp_h = mu_h * (_shrunk_rate(th.att_h, day, mu_h) / mu_h) \
                     * (_shrunk_rate(ta.def_a, day, mu_h) / mu_h)
        exp_a = mu_a * (_shrunk_rate(ta.att_a, day, mu_a) / mu_a) \
                     * (_shrunk_rate(th.def_h, day, mu_a) / mu_a)
        return exp_h, exp_a

    def update(self, div, home, away, day, hy, ay):
        th = self.teams[(div, home)]
        ta = self.teams[(div, away)]
        th.att_h.add(day, hy)
        th.def_h.add(day, ay)
        ta.att_a.add(day, ay)
        ta.def_a.add(day, hy)
        lg = self.leagues[div]
        lg.mu_h.add(day, hy)
        lg.mu_a.add(day, ay)


def nb_over(mu, r, line):
    """P(X > line) for X ~ NegBin(mean=mu, size=r):
    Var = mu + mu^2/r (the same as the experiment)."""
    k_max = int(math.floor(line))
    q = mu / (r + mu)
    term = (r / (r + mu)) ** r          # P(X = 0)
    cdf = term
    for k in range(1, k_max + 1):
        term *= (k - 1 + r) / k * q
        cdf += term
    return min(max(1.0 - cdf, 0.0), 1.0)


# ------------------------------------------------------------------ state
def _load_history():
    """All clean top-5 matches that have HY/AY, chronological — the same order
    and filter as the experiment (rows without HY/AY are
    skipped; exactly one such row in the data at adoption)."""
    rows = []
    with open(DATA, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["Div"] not in TOP5:
                continue
            if r.get("HY") in (None, "") or r.get("AY") in (None, ""):
                continue
            rows.append({
                "div": r["Div"], "date": r["Date"],
                "day": date.fromisoformat(r["Date"]).toordinal(),
                "home": r["HomeTeam"], "away": r["AwayTeam"],
                "hy": int(float(r["HY"])), "ay": int(float(r["AY"])),
            })
    rows.sort(key=lambda m: (m["date"], m["div"], m["home"]))
    return rows


def build_state():
    state = CardsState()
    for m in _load_history():
        state.update(m["div"], m["home"], m["away"], m["day"],
                     m["hy"], m["ay"])
    return state


def _recommendation(probs):
    """The line/side with the probability closest to BUT above 0.50;
    fallback to the line/side closest to 0.50 (the model_sot.py pattern)."""
    best = None
    closest = None
    for L in LINES:
        for side, p in (("Over", probs[L]), ("Under", 1.0 - probs[L])):
            d = abs(p - 0.50)
            if closest is None or d < closest[0]:
                closest = (d, L, side, p)
            if p > 0.50 and (best is None or d < best[0]):
                best = (d, L, side, p)
    _, line, side, p = best if best is not None else closest
    return line, side, p


def _kickoff_in_future(dtf, now_naive):
    return dtf > now_naive


def _load_name_map():
    nmap = {}
    for fn in ("map_full.json", "map_ext.json"):
        p = os.path.join(BASE, "xg_raw", fn)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                nmap.update(json.load(f))
    return nmap


def predict_upcoming():
    """Predict total yellow-card probabilities for upcoming fixtures.

    Reads fixtures from the season dump {slug}_2026_fixtures.json (the same source
    as model_sot.py --predict) and maps team names to
    football-data names via map_full/map_ext.
    """
    state = build_state()
    nmap = _load_name_map()

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    upcoming = []
    for div, slug in FIX_MAP.items():
        p = os.path.join(BASE, "xg_raw", f"{slug}_2026_fixtures.json")
        if not os.path.exists(p):
            print(f"  ! {p} does not exist")
            continue
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        for d in data:
            if d.get("isResult"):
                continue
            dtf = datetime.strptime(d["datetime"], "%Y-%m-%d %H:%M:%S")
            if not _kickoff_in_future(dtf, now_naive):
                continue
            home = nmap.get(f"{div}|{d['h']['title']}") or d["h"]["title"]
            away = nmap.get(f"{div}|{d['a']['title']}") or d["a"]["title"]
            upcoming.append(dict(div=div, date=dtf.date().isoformat(),
                                 time=dtf.strftime("%H:%M"),
                                 day=dtf.date().toordinal(),
                                 home=home, away=away))

    if not upcoming:
        print("  ! no upcoming fixtures")
        return 0

    # Chronological order: value_at advances the state decay clock
    # lazily, so predictions must be monotonically increasing in date (the SOT pattern).
    rows = []
    for fx in sorted(upcoming, key=lambda x: (x["day"], x["div"], x["home"])):
        exp_h, exp_a = state.predict(fx["div"], fx["home"], fx["away"],
                                     fx["day"])
        mu = exp_h + exp_a
        probs = {L: nb_over(mu, NB_R, L) for L in LINES}
        rec_line, rec_side, rec_prob = _recommendation(probs)
        row = {
            "div": fx["div"], "date": fx["date"], "time": fx["time"],
            "home": fx["home"], "away": fx["away"],
            "exp_cards_home": round(exp_h, 2),
            "exp_cards_away": round(exp_a, 2),
            "exp_cards_total": round(mu, 2),
            "rec_line": rec_line, "rec_side": rec_side,
            "recommendation": f"{rec_side} {rec_line}",
            "rec_prob": round(rec_prob, 4),
        }
        for L in LINES:
            row[f"p_over_{L}"] = round(probs[L], 4)
        rows.append(row)
    rows.sort(key=lambda r: (r["date"], r["time"], r["div"], r["home"]))

    cols = ["div", "date", "time", "home", "away",
            "exp_cards_home", "exp_cards_away", "exp_cards_total",
            "rec_line", "rec_side", "recommendation", "rec_prob"] + \
           [f"p_over_{L}" for L in LINES]

    def write_upcoming(f):
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    _atomic_text_write(UPCOMING_OUT, write_upcoming)
    print(f"  {len(rows)} upcoming cards predictions -> {UPCOMING_OUT}")
    return len(rows)


if __name__ == "__main__":
    # Validation/backtesting of this model lives in experiments/cards_model
    # (run_cards_experiment.py); the production module only predicts
    # upcoming fixtures.
    print("=== predict upcoming cards fixtures ===")
    predict_upcoming()
