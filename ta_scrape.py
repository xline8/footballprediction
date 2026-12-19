#!/usr/bin/env python3
"""
ta_scrape.py -- market price (odds) + match results fetcher from tipsterarea.com.

Sources:
  * /matches/date-DD-MM-YYYY  -> all matches of 1 day: time, teams, score, status, 1X2 odds
  * /match/<slug>-<id>        -> full markets per bookmaker: 1X2, Double Chance,
                                 Draw No Bet, Over/Under (many lines), BTS

Output (append-only, in the ta/ folder):
  fixtures.csv             one row per match ever seen
  odds_1x2_snapshots.csv   1X2 price history (from date pages)
  odds_markets_snapshots.csv other-market price history (from match pages)
  results.csv              final score per match
  raw/                     raw HTML cache (audit)

This file does NOT touch the model, model CSVs, or the site data structure.
"""
import asyncio
import csv
import gzip
import html
import json
import os
import random
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone

try:
    import httpx
    _HAS_HTTPX = True
except ImportError:
    _HAS_HTTPX = False

from stealth import (BACKOFF_BASE, BACKOFF_MAX, RETRYABLE, _retry_delay,
                     proxy_url, ua as stealth_ua)

from data_enrichment.utils import norm_team

BASE = "https://tipsterarea.com"
DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ta")
RAW = os.path.join(DIR, "raw")
COOKIE_FILE = os.path.join(DIR, "session_cookies.json")

DELAY = 1.2          # seconds between requests (polite to the server)
TIMEOUT = 30
RETRIES = 3
MAX_CONCURRENCY = 5  # async batch size
CACHE_TTL_DATE = 60 * 20    # 20-minute HTML cache for date pages
CACHE_TTL_MATCH = 60 * 30   # 30-minute HTML cache for match pages

FIX_COLS = ["game_id", "date", "time", "league", "country", "home", "away",
            "status", "score_h", "score_a", "url", "first_seen", "last_seen",
            "status_raw"]
SNAP_COLS = ["captured_at", "game_id", "date", "home", "away", "o1", "ox", "o2",
             "status", "score_h", "score_a"]
MKT_COLS = ["captured_at", "game_id", "market", "line", "selection", "bookmaker",
            "odds", "url"]
RES_COLS = ["game_id", "date", "league", "home", "away", "score_h", "score_a",
            "status", "source_url", "updated_at", "status_raw"]
CORNER_OUT_COLS = ("date", "home_team", "away_team", "corner_line",
                   "odds_over", "odds_under")


# ---------------------------------------------------------------- util
def now_iso():
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")


def ensure_dirs():
    os.makedirs(DIR, exist_ok=True)
    os.makedirs(RAW, exist_ok=True)


def _read(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _write(path, cols, rows):
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def append_rows(path, cols, rows):
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- http
def _cache_path(cache_name):
    ensure_dirs()
    return os.path.join(RAW, cache_name)


def _from_cache(cache_name, ttl):
    if not cache_name:
        return None
    cp = _cache_path(cache_name)
    if os.path.exists(cp):
        if time.time() - os.path.getmtime(cp) < ttl:
            with open(cp, "r", encoding="utf-8") as f:
                return f.read()
    return None


def _to_cache(cache_name, text):
    if not cache_name:
        return
    cp = _cache_path(cache_name)
    with open(cp, "w", encoding="utf-8") as f:
        f.write(text)


def _date_page_ok(cache_name, text):
    """Validate DATE-page content: the body must contain a match-block
    marker. TipsterArea can return HTTP 200 containing a block/stub
    page without a single match block (the 2026-10-28 incident: a --fresh
    fetch 'succeeded' but with 0 matches) — without this check such a body
    would be cached over the good copy and considered a success.
    Only applies to the date-page cache (date-*)."""
    if not cache_name or not cache_name.startswith("date-"):
        return True
    return bool(text) and '<a class="game"' in text


def _sync_fetch(url, cache_name=None, ttl=CACHE_TTL_DATE):
    """Sync fetch (fallback if httpx is unavailable)."""
    cached = _from_cache(cache_name, ttl)
    if cached is not None and _date_page_ok(cache_name, cached):
        return cached, True
    text = _http_get(url)
    if not _date_page_ok(cache_name, text):
        raise RuntimeError(
            f"date page without match blocks (blocked/stub?): {url}")
    if cache_name:
        _to_cache(cache_name, text)
    return text, False


def _load_cookie_jar():
    """Load saved cookies -> httpx.Cookies (empty if the file is missing/corrupt)."""
    jar = httpx.Cookies()
    try:
        with open(COOKIE_FILE, encoding="utf-8") as f:
            for c in json.load(f):
                jar.set(c["name"], c["value"], domain=c.get("domain"),
                        path=c.get("path", "/"))
    except Exception:  # noqa: BLE001
        pass
    return jar


def _save_cookie_jar(client):
    """Save cookies from the last session to disk (across runs)."""
    try:
        entries = [{
            "name": c.name, "value": c.value, "domain": c.domain,
            "path": c.path, "secure": c.secure, "expires": c.expires,
        } for c in client.cookies.jar]
        with open(COOKIE_FILE, "w", encoding="utf-8") as f:
            json.dump(entries, f)
    except Exception as e:  # noqa: BLE001
        print(f"  ! cookie save failed: {e!r}", file=sys.stderr)


async def _async_fetch(client, url, cache_name=None, ttl=CACHE_TTL_DATE):
    """Async fetch: check the cache, status-aware retry, do not cache error pages."""
    cached = _from_cache(cache_name, ttl)
    if cached is not None and _date_page_ok(cache_name, cached):
        return cached, True
    last = None
    for attempt in range(RETRIES):
        try:
            resp = await client.get(url, timeout=TIMEOUT, follow_redirects=True,
                                    headers={"User-Agent": stealth_ua()})
            code = resp.status_code
            if code == 200:
                text = resp.text
                if not _date_page_ok(cache_name, text):
                    # 200 but without match blocks = a block/stub page:
                    # do NOT cache it (overwriting the good copy) and
                    # treat it as a failed attempt (retry, then
                    # RuntimeError like a network failure).
                    last = RuntimeError(
                        f"date page without match blocks: {url}")
                    if attempt < RETRIES - 1:
                        await asyncio.sleep(min(BACKOFF_BASE * (2 ** attempt),
                                                BACKOFF_MAX))
                    continue
                if cache_name:
                    _to_cache(cache_name, text)
                return text, False
            if code in RETRYABLE:
                last = resp
                delay = _retry_delay(resp.headers, attempt)
                if delay > 0:
                    await asyncio.sleep(delay)
                continue
            resp.raise_for_status()  # 403/404/etc -> hard-stop
        except asyncio.CancelledError:
            raise
        except Exception as e:
            last = e
            cached = _from_cache(cache_name, ttl)
            if cached is not None and _date_page_ok(cache_name, cached):
                return cached, True
            if attempt < RETRIES - 1:
                await asyncio.sleep(min(BACKOFF_BASE * (2 ** attempt),
                                        BACKOFF_MAX))
    if isinstance(last, httpx.Response):
        last.raise_for_status()
    raise RuntimeError(f"failed to fetch {url}: {last}")


def _http_get(url):
    """urllib fallback."""
    import urllib.error
    import urllib.request
    last = None
    for attempt in range(RETRIES):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": stealth_ua(),
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "en-GB,en;q=0.9",
                "Accept-Encoding": "gzip",
            })
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                data = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return data.decode("utf-8", "replace")
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as e:
            last = e
            if attempt < RETRIES - 1:
                time.sleep(2.0 * (attempt + 1) + random.random())
    raise RuntimeError(f"failed to fetch {url}: {last}")


# ---------------------------------------------------------------- market completeness
def _cap_key(s):
    """captured_at sort key based on parsed time (raw strings
    sort wrongly across +0000/+0700 offsets)."""
    try:
        return datetime.strptime(s or "", "%Y-%m-%dT%H:%M:%S%z")
    except (ValueError, TypeError):
        return datetime.min.replace(tzinfo=timezone.utc)


def market_last_snapshot_time(game_id):
    """Last market snapshot time per game_id (or None)."""
    path = os.path.join(DIR, "odds_markets_snapshots.csv")
    if not os.path.exists(path):
        return None
    best_ts, best_key = None, None
    for r in _read(path):
        if r["game_id"] == game_id:
            ts = r.get("captured_at", "")
            if ts and (best_key is None or _cap_key(ts) > best_key):
                best_ts, best_key = ts, _cap_key(ts)
    return best_ts


def market_needs_refresh(game_id, refresh_hours=1.5):
    """True if a market-page fetch is needed: no snapshot yet or >refresh_hours."""
    ts = market_last_snapshot_time(game_id)
    if ts is None:
        return True
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00").replace("+0000", "+00:00"))
    except (ValueError, AttributeError):
        return True
    return (datetime.now(timezone.utc) - dt).total_seconds() > refresh_hours * 3600


# ---------------------------------------------------------------- async batch
async def async_fetch_pages(urls_with_cache, ttl_map=None):
    """Fetch multiple pages concurrently.
    urls_with_cache: list of (url, cache_name, ttl) tuples.
    Returns list of (text, from_cache) aligned to input order.
    """
    if not _HAS_HTTPX:
        # Fallback: sync sequential. The per-tuple ttl is honoured the same
        # as on the async path (the old version ignored it and always
        # used ttl_map/default — --fresh could lose here).
        out = []
        for i, (u, c, t) in enumerate(urls_with_cache):
            ttl = t if t is not None else (
                ttl_map.get(i, CACHE_TTL_DATE) if ttl_map else CACHE_TTL_DATE)
            out.append((_sync_fetch(u, c, ttl)[0], _sync_cache_check(c, ttl)))
        return out

    results = [None] * len(urls_with_cache)
    semaphore = asyncio.Semaphore(MAX_CONCURRENCY)
    ttl_map = ttl_map or {}

    async def fetch_one(idx, url, cache_name, ttl):
        async with semaphore:
            try:
                text, cached = await _async_fetch(client, url, cache_name, ttl)
            except Exception as e:  # noqa: BLE001
                # one failed URL must not cancel the whole batch
                print(f"  ! fetch failed {url}: {e!r}", file=sys.stderr)
                results[idx] = (None, True)
                return
            # Polite delay after a real request (not cache)
            if not cached:
                await asyncio.sleep(DELAY)
            results[idx] = (text, cached)

    jar = _load_cookie_jar()
    async with httpx.AsyncClient(
        headers={
            "User-Agent": stealth_ua(),
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-GB,en;q=0.9",
            "Accept-Encoding": "gzip",
        },
        proxy=proxy_url(),
        cookies=jar,
    ) as client:
        tasks = []
        for i, (url, cache_name, ttl) in enumerate(urls_with_cache):
            # ttl=0 means "always fresh" (--fresh) and must NOT
            # fall through to the default just because 0 is falsy (the old bug:
            # a sync --fresh inside the 20-minute cache window silently
            # used a stale page). None = use ttl_map/default.
            ttl_val = ttl if ttl is not None else ttl_map.get(i, CACHE_TTL_DATE)
            tasks.append(fetch_one(i, url, cache_name, ttl_val))
        await asyncio.gather(*tasks)
        _save_cookie_jar(client)

    return results


def _sync_cache_check(cache_name, ttl):
    """For the fallback: check whether it came from cache."""
    if not cache_name:
        return False
    cp = _cache_path(cache_name)
    return os.path.exists(cp) and (time.time() - os.path.getmtime(cp) < ttl)


def fetch(url, cache_name=None, ttl=CACHE_TTL_DATE):
    """Wrapper: sync or async fetch. Default sync (for backward compat)."""
    return _sync_fetch(url, cache_name, ttl)


def _txt(s):
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).replace("&nbsp;", " ").strip()


def parse_date_page(html, iso_date):
    """Date page -> list of dicts per match (1X2 + score + status).

    Markup (verified 17 Oct 2026):
      <a class="game" href="/match/slug-949892" id="g_949892">
        <span class="time notime started">12:30</span>
        <span class="status play">HT</span>            (optional)
        <span class="teams">
          <span class="home"><span>Everton</span></span>
          <span class="score scsm play">0 - 0</span>   (optional)
          <span class="away"><span>Chelsea</span></span>
        </span>
        <span class="odds">
          <span class="o1">3.14</span><span class="oX">3.72</span><span class="o2">2.21</span>
        </span>
      </a>
    """
    games = []
    league = country = ""
    for m in re.finditer(
            r'<span class="league-name"><span>([^<]+)</span>'
            r'|(<a class="game" href="(/match/[^"]+)"[^>]*>.*?</a>)', html, re.S):
        if m.group(1):
            league = m.group(1).strip()
            country = league.split(" - ")[0].strip() if " - " in league else league
            continue
        block, href = m.group(2), m.group(3)
        gid = re.search(r"-(\d+)$", href)
        gid = gid.group(1) if gid else href.rsplit("/", 1)[-1]

        def pick(pat, s=block):
            mm = re.search(pat, s, re.S)
            return _txt(mm.group(1)) if mm else ""

        ttime = pick(r'<span class="time[^"]*">([^<]*)</span>')
        status_txt = pick(r'<span class="status[^"]*">(.*?)</span>')
        home = pick(r'<span class="home"><span[^>]*>([^<]+)</span></span>')
        away = pick(r'<span class="away"><span[^>]*>([^<]+)</span></span>')
        if not home or not away:
            continue
        home = norm_team(home)
        away = norm_team(away)

        sh = sa = ""
        sc = pick(r'<span class="score[^"]*">(.*?)</span>')
        mm = re.match(r"(\d+)\s*-\s*(\d+)", sc)
        if mm:
            sh, sa = mm.group(1), mm.group(2)

        o = {}
        for k in ("o1", "oX", "o2"):
            o[k] = pick(r'<span class="%s[^"]*">([\d.]+)</span>' % k)
        if not o["o1"]:
            # Old table layout: three consecutive price cells = 1, X, 2
            # (class "odd" and its variants). The old version called
            # pick() three times with an identical pattern from the block start,
            # so all three contained the FIRST odds.
            tds = re.findall(r'<td class="odd[^"]*">([\d.]+)</td>', block)
            if len(tds) >= 3:
                o["o1"], o["oX"], o["o2"] = tds[0], tds[1], tds[2]

        # status: past pages have no <span class="status">, but do have a score
        st = status_txt.strip().upper()
        if sh == "":
            status = "NS"
        elif st.startswith("FT") or st.startswith("AET") or st.startswith("PEN"):
            status = "FT"
        elif st in ("", "-"):
            status = "FT"          # archive: score present, no status marker
        else:
            status = "LIVE"        # HT, 67', 1H, 2H, ...

        games.append({
            "game_id": gid, "date": iso_date, "time": ttime,
            "league": league, "country": country,
            "home": home, "away": away, "status": status,
            # The raw status is preserved (GPT audit 2026-10-31, E):
            # canonicalising AET/PEN -> FT used to discard the only evidence of
            # whether the stored score is a 90-minute or a post-ET score.
            # Settlement still uses the stored score (EFL archive evidence:
            # penalty-shootout matches are stored as the regulation drawn score),
            # but the first AET/PEN appearance can now be audited from
            # this column, instead of being lost.
            "status_raw": st,
            "score_h": sh, "score_a": sa,
            "o1": o["o1"], "ox": o["oX"], "o2": o["o2"],
            "url": BASE + href,
        })
    return games


RE_TABLE = re.compile(r'<table class="odds">(.*?)</table>', re.S)


def parse_match_page(html, game_id, url):
    """Match page -> list of market rows: market, line, selection, bookmaker, odds."""
    out = []
    for tbl in RE_TABLE.findall(html):
        head = re.search(r"<thead>(.*?)</thead>", tbl, re.S)
        if not head:
            continue
        ths = re.findall(r"<th([^>]*)>(.*?)</th>", head.group(1), re.S)
        if not ths:
            continue
        market = ""
        labels = []
        for attrs, label in ths:
            txt = _txt(label)
            if "odds-type" in attrs:
                market = txt
            elif txt:
                labels.append(txt)
        if not market:
            continue
        body = re.search(r"<tbody>(.*?)</tbody>", tbl, re.S)
        if not body:
            continue
        for tr in re.findall(r"<tr>(.*?)</tr>", body.group(1), re.S):
            bm = re.search(r'<img class="bookie"[^>]*alt="([^"]+)"', tr)
            if not bm:
                continue
            book = bm.group(1).strip()
            line = ""
            lc = re.search(r'<td class="center">([^<]*)</td>', tr)
            if lc:
                line = _txt(lc.group(1))
                if not re.match(r"^[\d.]+$", line):
                    line = ""
            # Price cells: the class ALWAYS starts with "odd" but has variants
            # ("odd bold", "odd odd-up", "odd odd-down", "odd noodd").
            # The old regex required the class to be exactly "odd", so 17,9% of
            # numeric prices on cached pages were missed — and a missed cell
            # shifts the price->label mapping (the root of the anomaly where a
            # draw price was read as a home price). Placeholder
            # "odd noodd" cells ("-") are captured too so their
            # POSITION still counts; their value is non-numeric so
            # that selection is skipped without shifting other selections.
            cells = [_txt(x) for x in
                     re.findall(r'<td class="odd[^"]*">([^<]*)</td>', tr)]
            # Over/Under: header [Goals][Under][Over] but only 2 price columns,
            # because "Goals" points at the line column (td.center).
            labs = list(labels)
            if len(cells) == len(labs) - 1 and labs and \
                    labs[0].lower() in ("goals", "line", "total", "handicap"):
                labs = labs[1:]
            if len(cells) != len(labs):
                # Cell count != label count: the positional mapping cannot
                # be trusted — the next price would shift by one
                # label. Skip this row rather than storing odds
                # attached to the wrong selection.
                continue
            for i, lab in enumerate(labs):
                val = cells[i]
                if not re.match(r"^\d+(\.\d+)?$", val):
                    continue  # placeholder/suspension: only this selection
                out.append({
                    "game_id": game_id, "market": market, "line": line,
                    "selection": lab, "bookmaker": book,
                    "odds": val, "url": url,
                })
    return out


# ---------------------------------------------------------------- save
def save_date_page(games, captured):
    ensure_dirs()
    fpath = os.path.join(DIR, "fixtures.csv")
    frows = {r["game_id"]: r for r in _read(fpath)}
    srows = []
    for g in games:
        old = frows.get(g["game_id"])
        if old:
            # status_raw is also saved in fixtures (round 12 audit,
            # C12-2): past-date archive pages do not contain a status
            # span, so the only chance to capture the raw status text
            # (AET/PEN) is the current-day page while the match is
            # still visible in fixtures.
            old.update({k: g[k] for k in ("date", "time", "league", "country",
                                          "home", "away", "status",
                                          "score_h", "score_a", "url",
                                          "status_raw")})
            old["last_seen"] = captured
        else:
            g2 = dict(g)
            g2["first_seen"] = g2["last_seen"] = captured
            frows[g["game_id"]] = g2
        srows.append({"captured_at": captured, "game_id": g["game_id"],
                      "date": g["date"], "home": g["home"], "away": g["away"],
                      "o1": g["o1"], "ox": g["ox"], "o2": g["o2"],
                      "status": g["status"], "score_h": g["score_h"],
                      "score_a": g["score_a"]})
    _write(fpath, FIX_COLS, list(frows.values()))

    # snapshots: write only if the price/status changed from the last snapshot
    spath = os.path.join(DIR, "odds_1x2_snapshots.csv")
    prev = {}
    for r in _read(spath):
        prev[r["game_id"]] = (r["o1"], r["ox"], r["o2"], r["status"],
                              r["score_h"], r["score_a"])
    fresh = []
    for r in srows:
        key = (r["o1"], r["ox"], r["o2"], r["status"], r["score_h"], r["score_a"])
        if prev.get(r["game_id"]) != key:
            fresh.append(r)
            prev[r["game_id"]] = key
    if fresh:
        append_rows(spath, SNAP_COLS, fresh)

    # results
    rpath = os.path.join(DIR, "results.csv")
    res = {r["game_id"]: r for r in _read(rpath)}
    changed = 0
    for g in games:
        if g["status"] == "FT" and g["score_h"] != "":
            cur = res.get(g["game_id"])
            # A12-5: a newly filled status_raw also triggers a
            # rewrite — without this, an existing row with the same score
            # would never receive a later-captured status_raw.
            if (not cur or cur["score_h"] != g["score_h"]
                    or cur["score_a"] != g["score_a"] or cur["status"] != "FT"
                    or (g.get("status_raw")
                        and cur.get("status_raw", "") != g["status_raw"])):
                res[g["game_id"]] = {
                    "game_id": g["game_id"], "date": g["date"],
                    "league": g["league"], "home": g["home"], "away": g["away"],
                    "score_h": g["score_h"], "score_a": g["score_a"],
                    "status": "FT", "source_url": g["url"],
                    "updated_at": captured,
                    "status_raw": g.get("status_raw", ""),
                }
                changed += 1
    if changed:
        _write(rpath, RES_COLS, list(res.values()))
    return len(fresh), changed


def save_markets(rows, captured):
    if not rows:
        return 0
    ensure_dirs()
    path = os.path.join(DIR, "odds_markets_snapshots.csv")
    prev = {}
    for r in _read(path):
        prev[(r["game_id"], r["market"], r["line"], r["selection"],
              r["bookmaker"])] = r["odds"]
    fresh = []
    for r in rows:
        k = (r["game_id"], r["market"], r["line"], r["selection"], r["bookmaker"])
        if prev.get(k) != r["odds"]:
            row = dict(r)
            row["captured_at"] = captured
            fresh.append(row)
            prev[k] = r["odds"]
    if fresh:
        append_rows(path, MKT_COLS, fresh)
    return len(fresh)


# ---------------------------------------------------------------- main
def iso(d):
    return d.strftime("%Y-%m-%d")


def ta_date(d):
    return d.strftime("date-%d-%m-%Y")


def await_wrap(coro):
    """Run async coro in sync context (for nested asyncio.run)."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        # Already in async context (currently unused, but future-proof)
        return asyncio.ensure_future(coro)
    return asyncio.run(coro)


def sync_dates(days, with_markets=False, market_ids=None, verbose=True, fresh=False):
    """days: list of date objects. Return a summary.

    fresh=True: force a network fetch for date pages (ttl=0) — used by
    past-date synchronisation whose FT status is incomplete.
    """
    captured = now_iso()
    tot_snap = tot_res = 0
    nrows = 0
    all_games = []

    # --- Phase 1: date pages (async if httpx available) ---
    date_ttl = 0 if fresh else CACHE_TTL_DATE
    date_urls = [(f"{BASE}/matches/{ta_date(d)}", f"date-{iso(d)}.html", date_ttl)
                 for d in days]

    if _HAS_HTTPX:
        results = asyncio.run(async_fetch_pages(date_urls))
    else:
        # Sync fallback: per-date failures are swallowed into
        # (None, True) — the same as fetch_one on the async path.
        # The old version let the exception propagate out of the
        # comprehension and collapse the whole sync (audit r4).
        results = []
        for u, c, ttl in date_urls:
            try:
                results.append(_sync_fetch(u, c, ttl))
            except Exception as e:  # noqa: BLE001
                print(f"  ! fetch failed {u}: {e!r}", file=sys.stderr)
                results.append((None, True))

    date_htmls = {}  # iso_date -> (html, cached)
    empty_dates = []
    failed_dates = []
    today_iso = datetime.now(timezone.utc).date().isoformat()
    for d, (html, cached) in zip(days, results):
        iso_d = iso(d)
        if html is None:
            # Total fetch failure for this date (network/validation).
            # Record it as a FAILED date — the old version let it
            # fall into a parse TypeError swallowed by the except below,
            # so a run where ALL dates failed still looked
            # successful (games=0, empty_dates=[]) in the CLI exit code.
            # Exception (round 13 audit): a FUTURE date whose
            # page is a stub (schedule not yet published on TipsterArea)
            # fails match-block validation exactly like a block page,
            # so its fresh fetch lands here while its cached copy
            # parses to 0 matches -> empty_dates. For a date
            # not yet arrived both mean the same — there is nothing
            # to synchronise yet — so classify it as EMPTY,
            # not failed; today/past dates remain hard FAILED.
            if iso_d > today_iso:
                empty_dates.append(iso_d)
                date_htmls[iso_d] = (None, True)
                print(f"  ! {iso_d}: not yet published on TipsterArea "
                      f"(future stub)", file=sys.stderr)
                continue
            failed_dates.append(iso_d)
            date_htmls[iso_d] = (None, True)
            print(f"  ! {iso_d}: fetch failed (no page)",
                  file=sys.stderr)
            continue
        try:
            date_htmls[iso_d] = (html, cached)
            games = parse_date_page(html, iso_d)
            if not games:
                # 0 matches recorded as-is in empty_dates. For
                # dates +3/+4 today this is NORMAL (TipsterArea serves
                # stub pages before the schedule is published); for past/
                # today dates, this is a signal of changed markup / blocking.
                # The old version reported success silently (audit 2026-10-29).
                empty_dates.append(iso_d)
                print(f"  ! {iso_d}: 0 matches parsed (future stub "
                      f"or changed markup/blocked)", file=sys.stderr)
            snap, res = save_date_page(games, captured)
            tot_snap += snap
            tot_res += res
            all_games.extend(games)
            if verbose:
                tag = "cache" if cached else "net"
                print(f"  {iso_d}  {len(games):3d} matches  "
                      f"snapshot+{snap:3d}  results+{res:2d}  ({tag})")
        except Exception as e:
            print(f"  ! {iso_d}: {e}", file=sys.stderr)
            failed_dates.append(iso_d)
            date_htmls[iso_d] = (None, True)

    # --- Phase 2: market pages (only those needed, async) ---
    if with_markets:
        # Filter: only matches that are incomplete / need a refresh
        candidate_ids = market_ids if market_ids is not None else [g["game_id"] for g in all_games]
        byid = {g["game_id"]: g for g in all_games}

        if _HAS_HTTPX and verbose:
            print(f"  filtering {len(candidate_ids)} matches, fetching those needing a refresh...", end=" ")

        pending = []
        skipped = 0
        unresolved = 0
        for gid in candidate_ids:
            g = byid.get(gid)
            if not g:
                unresolved += 1
                continue
            if not market_needs_refresh(gid, refresh_hours=1.5):
                skipped += 1
                continue
            pending.append((gid, g))

        if verbose:
            print(f"{len(pending)} need fetching, {skipped} fresh/past")

        if pending:
            match_urls = [(g["url"], f"match-{gid}.html", CACHE_TTL_MATCH)
                          for gid, g in pending]

            if _HAS_HTTPX:
                results = await_wrap(async_fetch_pages(match_urls))
            else:
                results = []
                for gid, g in pending:
                    html, cached = _sync_fetch(g["url"], f"match-{gid}.html", CACHE_TTL_MATCH)
                    results.append((html, cached))

            for (gid, g), (html, cached) in zip(pending, results):
                try:
                    if not isinstance(html, str):
                        print(f"  ! match {gid}: html type={type(html).__name__}", file=sys.stderr)
                        continue
                    rows = parse_match_page(html, gid, g["url"])
                    n = save_markets(rows, captured)
                    nrows += n
                    if verbose:
                        tag = "cache" if cached else "net"
                        print(f"  [{nrows}/{len(pending)}] {g['home']} v {g['away']}: "
                               f"{len(rows)} prices, +{n} new ({tag})")
                except Exception as e:
                    import traceback
                    print(f"  ! match {gid}: {e}", file=sys.stderr)
                    print(f"    {traceback.format_exc().splitlines()[-1]}", file=sys.stderr)

        if verbose:
            print(f"  other markets: +{nrows} new rows")

    return {"snapshots": tot_snap, "results": tot_res, "games": len(all_games),
            "markets": nrows, "empty_dates": empty_dates,
            "failed_dates": failed_dates,
            "unresolved_market_ids": unresolved if with_markets else 0}


RUN_LOG = os.path.join(DIR, "scrape_runs.csv")
_RUN_LOG_COLS = ("ts", "games", "snapshots", "results", "markets", "corner_rows")


def log_run_summary(r, corner_rows=0):
    """Append one run-summary row to scrape_runs.csv (cron audit)."""
    try:
        ensure_dirs()
        new = not os.path.exists(RUN_LOG)
        with open(RUN_LOG, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=_RUN_LOG_COLS, extrasaction="ignore")
            if new:
                w.writeheader()
            w.writerow({
                "ts": now_iso(), "games": r.get("games", 0),
                "snapshots": r.get("snapshots", 0),
                "results": r.get("results", 0),
                "markets": r.get("markets", 0), "corner_rows": corner_rows,
            })
    except Exception as e:  # noqa: BLE001
        print(f"  ! run log failed: {e!r}", file=sys.stderr)


def matched_ids():
    """game_ids already paired with model predictions (ta/model_markets.csv)."""
    path = os.path.join(DIR, "model_markets.csv")
    if not os.path.exists(path):
        return []
    seen = []
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            gid = row.get("game_id")
            if gid and gid not in seen:
                seen.append(gid)
    return seen


def main(argv):
    today = date.today()
    days = []
    with_markets = "--markets" in argv
    only_matched = "--markets-matched" in argv
    fresh = "--fresh" in argv
    market_ids = None
    for a in argv[1:]:
        if re.match(r"^\d{4}-\d{2}-\d{2}$", a):
            days.append(datetime.strptime(a, "%Y-%m-%d").date())
    for a in argv[1:]:
        m = re.match(r"^--window=(-?\d+):(-?\d+)$", a)
        if m:
            days = [today + timedelta(days=k)
                    for k in range(int(m.group(1)), int(m.group(2)) + 1)]
    if not days:
        days = [today - timedelta(days=1), today, today + timedelta(days=1)]
    if only_matched:
        with_markets = True
        market_ids = matched_ids()
        if not market_ids:
            print("ta/model_markets.csv is empty — first run: "
                  "python ta_model.py --build", file=sys.stderr)
            return 2

    print(f"tipsterarea sync: {len(days)} dates "
          f"({iso(min(days))} .. {iso(max(days))})"
          + (" [FRESH]" if fresh else "")
          + (f", other markets for {len(market_ids)} model matches" if market_ids else ""))
    r = sync_dates(sorted(set(days)), with_markets=with_markets,
                   market_ids=market_ids, fresh=fresh)
    print(f"done: {r['games']} matches, snapshots +{r['snapshots']}, "
          f"results +{r['results']}")
    log_run_summary(r, corner_rows=0)
    if r["games"] == 0 and (r.get("empty_dates") or r.get("failed_dates")):
        print("FAILED: all date pages produced 0 matches "
              "(empty or fetch failed) — possible changed markup, "
              "blocked access, or a dead network",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
