# -*- coding: utf-8 -*-
"""refresh_fixtures.py — refresh the league schedule (INPUT DATA ONLY).

Source chain per league (since 2026-11-03; TA joined 2026-11-02,
previously Understat only):
0. FotMob (fotmob_fixtures.fetch) — a WHOLE-season dump (results + a full
   season schedule + per-match xG from the shotmap), with a schema identical to the Understat dump
   so all consumers work without changes. On success,
   all three dump files are written ({slug}_2026_fixtures.json,
   {slug}_2026.json, {slug}_2026_all.json) — the only source that
   also refreshes the results/xG stock for refits since Understat died.
1. TipsterArea — date pages /matches/date-DD-MM-YYYY for the window
   today through +5 days (UTC; TA times are proven UTC). TA only publishes
   a schedule a few days ahead (pages outside the publication horizon are
   stubs without match blocks — the effective window stops at the last day
   actually published), so TA is authoritative INSIDE the effective
   window:
   the same match pair is taken from TA (including date/time corrections
   for rescheduled matches), old entries inside the window not
   confirmed by TA are dropped, and entries outside the window + the past
   are kept from the old file as-is. TA team names are mapped to
   the titles used by the fixture file through a layered map built
   from the fixture-file entries + that league's own {slug}_2026_all.json;
   teams/pairs not mapped with certainty are SKIPPED + reported
   (LAST_UNMAPPED), never guessed.
2. Understat getLeagueData (the old path, the fetch function) if TA fails
   completely for that league — including if even one window page
   fails/is empty, because a holed TA window must not be trusted
   as an authority (the missing day's entries would be dropped too).
3. Disk fallback: the {slug}_2026_all.json dump on disk (frozen content) if
   both fail — recorded explicitly as "fallback disk (...)".

Contracts preserved:
- The final result is always rewritten to xg_raw/{slug}_2026_fixtures.json
  with the same entry shape (a list of Understat-shaped dicts).
- Past backups in xg_raw/backup_fixtures/ (rotation of 4), atomic writes
  via tmp + os.replace.
- main() returns {div: source}; LAST_SOURCES is filled per league
  WHILE the loop runs (the shadow exception path reads it).
- A standalone run exits 1 if any league was refreshed only from the fallback.
The MODEL, config, and results (xG) are NOT touched.
Output: a per-league diff report (new/missing rows on >= today).
"""
import copy
import gzip
import json
import os
import re
import shutil
import time
from datetime import datetime, timedelta, timezone

from stealth import urlopen_with_retry

PROJ = os.path.dirname(os.path.abspath(__file__))
XG = os.path.join(PROJ, "xg_raw")
LEAGUES = {
    "EPL": "E0", "La_liga": "SP1", "Bundesliga": "D1",
    "Serie_A": "I1", "Ligue_1": "F1",
}
TODAY = datetime.now().date().isoformat()

# TipsterArea league names per division (the exact strings as in
# ta/results.csv).
TA_LEAGUES = {
    "E0": "England - Premier League",
    "SP1": "Spain - Primera Division",
    "D1": "Germany - Bundesliga",
    "I1": "Italy - Serie A",
    "F1": "France - Ligue 1",
}
WINDOW_DAYS = 5  # TA authority window: today through +5 (UTC)


def fetch_fotmob(slug):
    """Whole-season dump from FotMob (fotmob_fixtures.fetch).

    Returns the current-season Understat-schema match list already
    merged into the old dump (old rows kept identical if there is no
    new information; finished matches updated with FotMob results + xG).
    """
    import fotmob_fixtures

    return fotmob_fixtures.fetch(slug)


def fetch_season(slug, out_src=None):
    """Whole-season dump chain for the refit (run_daily_shadow.py --run-all):
    FotMob -> Understat. TA is not a season source (schedule only, without
    results/xG) so it does not enter this chain. out_src (a 1-element list)
    is filled with the successful source name if given."""
    first = None
    for name, fn in (("fotmob.com", fetch_fotmob),
                     ("understat.com", fetch)):
        try:
            data = fn(slug)
            if out_src is not None:
                out_src[0] = name
            return data
        except Exception as e:  # noqa: BLE001
            first = first or e
    raise first


def fetch(slug):
    """Fetch datesData directly from the internal Understat API (found 17 Oct:
    the HTML page became a shell without data, but the getLeagueData endpoint is open)."""
    url = f"https://understat.com/getLeagueData/{slug}/2026"
    raw, _ = urlopen_with_retry(
        url, tries=3, timeout=45,
        extra_headers={"X-Requested-With": "XMLHttpRequest",
                       "Accept": "application/json"},
        referer=f"https://understat.com/league/{slug}/2026")
    if raw[:2] == b"\x1f\x8b":  # the server replies gzip even though Accept-Encoding was not requested
        raw = gzip.decompress(raw)
    data = json.loads(raw.decode("utf-8"))
    matches = data.get("dates") or []  # the endpoint holds the fixture list, not the page datesData var
    if not matches:
        raise ValueError(f"empty dates from {url}")
    return matches


def dkey(d):
    return (d["datetime"], d["h"]["title"], d["a"]["title"])


# Per-league sources from the last main() run, updated league by league
# WHILE the loop runs. If main() dies mid-loop (an exception
# after some leagues are written), the return value never reaches the
# caller — but the leagues that did finish, including those written
# from the disk fallback, remain readable here (round 13 audit: the shadow
# exception path [1/16]).
LAST_SOURCES = {}
# TA matches skipped per league on the last main() run (unmapped team
# names / pairs). Print-ready strings.
LAST_UNMAPPED = {}

# TA date-page cache per main() run: {iso_date: [games]},
# {iso_date: exception}, or {iso_date: None} (a stub page = outside
# the TA publication horizon). Cleared at the start of main() — a long-lived
# process (shadow) must not serve stale pages.
_PAGE_CACHE = {}


# ---------------------------------------------------------------- TA
def _numbers_for(dt_str):
    """Understat-style `numbers` block for one UTC datetime.

    Verified from real fixture-file entries: dateTime = UTC (Z),
    whereas year/month/week/day/hours/minutes are WIB (UTC+7) wall-clock
    components — e.g. a 2026-11-02 20:00 UTC kickoff is recorded as
    day=3, hours="03", week=45 (WIB date 3 Nov).
    """
    dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")
    wib = dt + timedelta(hours=7)
    return {
        "dateTime": dt.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "year": wib.year, "month": wib.month,
        "week": wib.isocalendar()[1], "day": wib.day,
        "hours": f"{wib.hour:02d}", "minutes": f"{wib.minute:02d}",
    }


# Club-name variants outside normalize_name's reach: normalized
# Understat name -> canonical TipsterArea form, derived from an
# empirical join of the two sources (same club, different spelling).
# Inlined from the removed ledger grader, its only other user.
_TA_ALIAS = {
    "cologne": "koln",
    "rasenballsport leipzig": "rb leipzig",
    "nottingham forest": "nottingham",
    "internazionale": "inter milan",
    "alaves": "deportivo alaves",
    "athletic": "athletic bilbao",
    "olympique lyonnais": "lyonnais",
    "stade rennais": "rennais",
    "hamburger sv": "hamburger",
    "vfb stuttgart": "stuttgart",
}


def _ta_key_name(name):
    """Key name for matching TipsterArea results (normalize + alias)."""
    from football_etl import normalize_name
    n = normalize_name(name)
    return _TA_ALIAS.get(n, n)


def _build_name_map(entries):
    """Layered TA-name -> fixture-file-title map, from the existing titles.

    Three key-function layers, applied symmetrically to titles and to TA
    names: (1) norm_team, (2) the TA canonical fold (_ta_key_name below —
    built precisely to bring Understat spellings together with
    TipsterArea), (3) ta_model.norm. Keys
    produced by two different titles within one layer are dropped from that layer
    (ambiguous = uncertain = do not guess).
    """
    from data_enrichment.utils import norm_team
    import ta_model

    titles = sorted({e["h"]["title"] for e in entries}
                    | {e["a"]["title"] for e in entries})
    layers = []
    for fn in (norm_team, _ta_key_name, ta_model.norm):
        d, poison = {}, set()
        for t in titles:
            k = fn(t)
            if k in d and d[k] != t:
                poison.add(k)
            else:
                d[k] = t
        for k in poison:
            d.pop(k, None)
        layers.append((fn, d))
    return layers


def _map_title(layers, ta_name):
    for fn, d in layers:
        t = d.get(fn(ta_name))
        if t:
            return t
    return None


def _ta_window_games(today):
    """({iso_date: [games]}, horizon_date) TA pages for today..+WINDOW_DAYS.

    TA only publishes a schedule a few days ahead; dates outside
    the publication horizon are answered with stub pages (HTTP 200 without a single
    match block — the same marker used by the ta_scrape._date_page_ok
    validation). A stub page is NOT a failure: the effective window
    ends the day before and old entries outside the effective
    window are not touched by the merge. Conversely, a network failure
    on any page fails the TA source
    as a whole — a window holed in the middle must not be trusted
    as an authority. Also raise if even TODAY's page is a stub
    (TA is blocking/dead, not a horizon).
    """
    import ta_scrape

    out = {}
    horizon = None
    for off in range(WINDOW_DAYS + 1):
        d = today + timedelta(days=off)
        iso = d.isoformat()
        if iso in _PAGE_CACHE:
            cached = _PAGE_CACHE[iso]
            if isinstance(cached, Exception):
                raise cached
            if cached is None:
                break  # stub: the horizon already ended before today
            out[iso] = cached
            horizon = d
            continue
        try:
            url = f"{ta_scrape.BASE}/matches/date-{d.strftime('%d-%m-%Y')}"
            text, _ = ta_scrape.fetch(url, cache_name=None)
            if '<a class="game"' not in text:
                _PAGE_CACHE[iso] = None  # stub: outside the publication horizon
                break
            games = ta_scrape.parse_date_page(text, iso)
        except Exception as e:  # noqa: BLE001
            _PAGE_CACHE[iso] = e
            raise
        _PAGE_CACHE[iso] = games
        out[iso] = games
        horizon = d
        time.sleep(ta_scrape.DELAY)  # polite to the server, only on a real fetch
    if horizon is None:
        raise RuntimeError(
            f"even the TA page for {today.isoformat()} is a stub (outside the publication "
            "horizon / blocked?) — TA is considered failed")
    return out, horizon


def _ta_entries(slug, old, all_entries, today):
    """Understat-shaped fixture entries from this league's TA pages.

    Returns (entries, unmapped, horizon): entries = a list of dicts
    ready to merge; unmapped = a list of skipped-match strings
    (unmapped name/pair, unreadable time); horizon =
    the last date TA actually published. Entry templates are
    taken from the old file (fixtures beats _all) so team ids/titles
    are exactly the same; only datetime + numbers are replaced
    from TA.
    """
    div = LEAGUES[slug]
    games_by_date, horizon = _ta_window_games(today)
    layers = _build_name_map(list(old) + list(all_entries))
    templates = {}
    for e in all_entries:
        templates[(e["h"]["title"], e["a"]["title"])] = e
    for e in old:
        templates[(e["h"]["title"], e["a"]["title"])] = e
    ta_league = TA_LEAGUES[div]
    by_pair, unmapped = {}, []
    for iso in sorted(games_by_date):
        for g in games_by_date[iso]:
            if g["league"] != ta_league or g["status"] != "NS":
                continue
            raw = (g.get("status_raw") or "").upper()
            if "POSTP" in raw or "CANC" in raw or "ABD" in raw:
                continue  # postponed/cancelled per TA: do not make it a fixture
            ht = _map_title(layers, g["home"])
            at = _map_title(layers, g["away"])
            if not ht or not at:
                unmapped.append(
                    f"{iso} {g['home']} v {g['away']} (unmapped name)")
                continue
            tpl = templates.get((ht, at))
            if tpl is None:
                unmapped.append(
                    f"{iso} {ht} v {at} (pair not in the old file)")
                continue
            tm = re.match(r"^(\d{1,2}):(\d{2})$", (g["time"] or "").strip())
            if not tm:
                unmapped.append(
                    f"{iso} {ht} v {at} (unreadable TA time: {g['time']!r})")
                continue
            dt_str = f"{iso} {int(tm.group(1)):02d}:{tm.group(2)}:00"
            ent = copy.deepcopy(tpl)
            ent["datetime"] = dt_str
            ent["numbers"] = _numbers_for(dt_str)
            if ent.get("isResult"):
                # A template for a match that already has a result must not
                # drag an old score/xG into the new schedule.
                ent["isResult"] = False
                ent["goals"] = {"h": None, "a": None}
                ent["xG"] = {"h": None, "a": None}
                ent.pop("forecast", None)
            by_pair[(ht, at)] = ent  # the latest date wins if duplicated
    return list(by_pair.values()), unmapped, horizon


def merge_fixtures(old, ta_entries, today, window_days=WINDOW_DAYS):
    """Merge old entries with TA entries under the window rules.

    - Pairs present in TA: the TA version is used (a reschedule correction
      applies even if the old entry is dated BEFORE the window — a match
      that turns out not to have been played must not become a ghost duplicate).
    - Old entries inside the window without TA confirmation: dropped.
    - The rest (past + outside the window): kept as-is.
    Returns (merged sorted by datetime, number dropped).
    """
    win_lo = today.isoformat()
    win_hi = (today + timedelta(days=window_days)).isoformat()
    ta_pairs = {(e["h"]["title"], e["a"]["title"]) for e in ta_entries}
    kept, dropped = [], 0
    for e in old:
        pair = (e["h"]["title"], e["a"]["title"])
        if pair in ta_pairs:
            continue  # replaced by the TA version below
        if win_lo <= e["datetime"][:10] <= win_hi:
            dropped += 1
            continue  # inside the window, TA does not schedule it
        kept.append(e)
    merged = kept + list(ta_entries)
    merged.sort(key=lambda e: (e["datetime"], e["h"]["title"], e["a"]["title"]))
    return merged, dropped


def fetch_tipsterarea(slug, old, all_entries, today=None):
    """Main source: the merged TA schedule. Returns (entries, unmapped).

    Raise if the TA window is not whole, or TA gives not a single
    fixture for this league even though the old file has entries in the window
    (a partial empty page must not delete a league's schedule).
    """
    today = today or datetime.now(timezone.utc).date()
    ta_entries, unmapped, horizon = _ta_entries(
        slug, old, all_entries, today)
    win_days = (horizon - today).days  # effective window through the TA horizon
    if not ta_entries:
        win_lo = today.isoformat()
        win_hi = horizon.isoformat()
        n_old_win = sum(1 for e in old
                        if win_lo <= e["datetime"][:10] <= win_hi)
        if n_old_win:
            raise RuntimeError(
                f"TA gives 0 fixtures for {slug} in the window "
                f"{win_lo}..{win_hi}, the old file has {n_old_win} — "
                "TA is considered failed for this league")
    merged, _dropped = merge_fixtures(old, ta_entries, today,
                                       window_days=win_days)
    return merged, unmapped


# ---------------------------------------------------------------- main
def main():
    """Refresh all leagues; return {div: source} per league.

    A source of "fotmob.com"/"tipsterarea.com"/"understat.com" means
    fresh content; "fallback disk (...)" means all sources failed and the file was
    rewritten from the {slug}_2026_all.json dump on disk — its content can
    be days old even though the fixture file mtime is new. A caller
    judging freshness from mtime alone would be fooled (round 12 audit,
    A12-2), so the source status is returned explicitly.
    """
    bdir = os.path.join(XG, "backup_fixtures")
    os.makedirs(bdir, exist_ok=True)
    _PAGE_CACHE.clear()
    total_add, total_del = [], []
    sources = {}
    LAST_SOURCES.clear()
    LAST_UNMAPPED.clear()
    for slug, div in LEAGUES.items():
        path = os.path.join(XG, f"{slug}_2026_fixtures.json")
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
        allp = os.path.join(XG, f"{slug}_2026_all.json")
        all_entries = []
        if os.path.exists(allp):
            with open(allp, encoding="utf-8") as f:
                all_entries = json.load(f)
        unmapped = []
        season_fresh = None
        try:
            fresh = fetch_fotmob(slug)
            season_fresh = fresh
            src = "fotmob.com"
            import fotmob_fixtures
            fails = (fotmob_fixtures.LAST_SOURCES.get("_fails")
                     or {}).get(div)
            if fails:
                unmapped = [f"unmapped FotMob name: {f}"
                            for f in fails]
        except Exception as fm_e:  # noqa: BLE001
            try:
                fresh, unmapped = fetch_tipsterarea(slug, old, all_entries)
                src = "tipsterarea.com"
            except Exception as ta_e:  # noqa: BLE001
                try:
                    fresh = fetch(slug)
                    src = "understat.com"
                except Exception as us_e:  # noqa: BLE001
                    fresh = all_entries if all_entries else old
                    src = (f"fallback disk (FotMob: {fm_e}; TA: {ta_e}; "
                           f"Understat: {us_e})")
        LAST_UNMAPPED[div] = unmapped
        old_ids = {dkey(d) for d in old}
        new_ids = {dkey(d) for d in fresh}
        add = sorted(new_ids - old_ids)
        drop = sorted(old_ids - new_ids)
        add_fut = [d for d in add if d[0] >= TODAY]
        drop_fut = [d for d in drop if d[0] >= TODAY]
        # back up the old file, then write the new one (immutable backup, one copy per run)
        ts = datetime.now().strftime("%Y%m%d_%H%M")
        bpath = os.path.join(bdir, f"{slug}_2026_fixtures_{ts}.json")
        shutil.copy2(path, bpath)
        # rotation: keep the 4 newest backups per league
        _old = sorted(f for f in os.listdir(bdir)
                      if f.startswith(f"{slug}_2026_fixtures_"))
        for _f in _old[:-4]:
            try:
                os.remove(os.path.join(bdir, _f))
            except OSError:
                pass
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(fresh, f, ensure_ascii=False)
        os.replace(tmp, path)
        if season_fresh is not None:
            # Whole-season source (FotMob): also refresh the season dumps
            # read by the refit path ({slug}_2026.json + {slug}_2026_all.json)
            # from the same rows, so the results/xG stock advances too.
            for sname in (f"{slug}_2026.json", f"{slug}_2026_all.json"):
                spath = os.path.join(XG, sname)
                stmp = spath + ".tmp"
                with open(stmp, "w", encoding="utf-8") as f:
                    json.dump(season_fresh, f, ensure_ascii=False)
                os.replace(stmp, spath)
        total_add += [(div,) + d for d in add_fut]
        total_del += [(div,) + d for d in drop_fut]
        sources[div] = src
        LAST_SOURCES[div] = src
        print(f"[{div:>3}] {src}: {len(old)}->" f"{len(fresh)} rows | new>=H: {len(add_fut)} "
              f"| missing>=H: {len(drop_fut)} | backup: {os.path.basename(bpath)}")
        for u in unmapped[:10]:
            print(f"      skipped: {u}")
        if len(unmapped) > 10:
            print(f"      ... and {len(unmapped) - 10} other TA matches skipped")
    print(f"TOTAL fixtures >= {TODAY}: +{len(total_add)} / -{len(total_del)}")
    for d in total_add[:10]:
        print("  +", d[0], d[1][:10], d[2], "v", d[3])
    for d in total_del[:10]:
        print("  -", d[0], d[1][:10], d[2], "v", d[3])
    return sources


if __name__ == "__main__":
    _srcs = main()
    if any(str(s).startswith("fallback") for s in _srcs.values()):
        # A standalone run must visibly fail if any league was refreshed only
        # from frozen content (round 13 audit) — in-process callers
        # read the source map directly.
        print("WARNING: some leagues were refreshed from the disk "
              "fallback (frozen content), not from a fresh source "
              "(FotMob/TipsterArea/Understat)")
        raise SystemExit(1)
