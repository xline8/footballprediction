#!/usr/bin/env python3
"""run_daily_shadow.py — the one daily-run module, two modes.

Daily run (no arguments / main()): refresh fixtures, generate
league/cup/statistical-market predictions, sync results, archive
snapshots, grade past predictions; writes the run status and
manifest. This is the entry point football.py predict and the
daily cron use. Prediction only: no betting recommendations.

Full run (--run-all): the weekly refit chain — refresh training
data, rebuild xG, refit models, score, integrate odds, scrape
markets, build TA markets, predict cups, validate; records the
outcome in last_full_pipeline.json. The other flags
(--predict-only, --update-data, --incremental, --status,
--dry-run) keep their original meanings and exit codes.

The chains share producers but keep their own step order,
dependency gates, and failure policies, pinned by tests: daily
critical steps fail the run while non-critical market failures
are recorded per product; full-run dependents gate on failed
upstreams and model/odds partials are soft.
"""

import csv
import glob
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

import paths
from data_loader import get_loader
from football_etl import TOP5, get_config, load_fd_odds
from model_state import ModelState, save_model_state
from paths import product_filename, product_path


def _today():
    """Run reference date: UTC, the same as fixture dates across the
    pipeline. A local date.today() can differ by a day from the UTC fixture
    date (round 7 audit)."""
    return datetime.now(timezone.utc).date()


class _SkipStep(Exception):
    """Skip one step without marking the run failed (an unmet
    dependency — GPT audit 2026-10-31, B)."""


# Per-product status for the run result (Codex audit 2026-11-08, Major 3):
# a run used to be able to end "OK" even though non-critical products (SOT, cards,
# 1H corners, half splits) failed — monitoring could not distinguish a
# complete run from a partial run. Now every step records its product
# status here; at the end of the run it is written to
# logs/run_status_<date>.json and failed products are named
# in the final summary, even when the run still exits 0.
PRODUCT_STATUS = {}


def _prod(name, ok, error=None):
    PRODUCT_STATUS[name] = {
        "status": "OK" if ok else "FAILED",
        "error": None if ok else (str(error) if error else "failed"),
        "detail": str(error) if error else ("ok" if ok else "failed"),
    }


# One canonical file if the step really produces one artefact. Aggregate
# steps (e.g. cups/recommendations/archive) are deliberately None because they have
# several outputs or do not publish a single file product.
PRODUCT_FILES = {name: product_filename(name) for name in (
    "predictions", "corners", "sot", "sot_halves", "cards",
    "corners_1h", "corner_halves", "goals_halves", "ta_sync",
    "ta_model")}


def _manifest_product(name, state):
    relpath = PRODUCT_FILES.get(name)
    path = os.path.join(BASE, relpath) if relpath else None
    generated_at = None
    rows = None
    if path and os.path.exists(path):
        generated_at = datetime.fromtimestamp(
            os.path.getmtime(path), timezone.utc).isoformat()
        if path.lower().endswith(".csv"):
            try:
                with open(path, newline="", encoding="utf-8") as f:
                    rows = sum(1 for _ in csv.DictReader(f))
            except Exception as exc:
                print(f"# WARNING: manifest rows failed to count for "
                      f"{path}: {type(exc).__name__}: {exc}")
    return {
        "name": name,
        "status": state["status"],
        "detail": state.get("detail") or state.get("error") or "ok",
        "file": relpath,
        "generated_at": generated_at,
        "rows": rows,
    }


def _write_run_manifest(run_finished_at=None):
    """Write logs/run_manifest.json (latest) + a dated copy,
    atomically, from the real product state (senior audit 2026-11-13,
    finding 8: the producer->consumer contract)."""
    finished = run_finished_at or datetime.now(timezone.utc)
    payload = {
        "schema_version": 1,
        "report_date": _today().isoformat(),
        "run_finished_at": finished.isoformat(),
        "products": [_manifest_product(name, state)
                     for name, state in PRODUCT_STATUS.items()],
    }
    os.makedirs(os.path.join(BASE, "logs"), exist_ok=True)
    for path in (paths.run_manifest_path(base=BASE),
                 paths.run_manifest_path(_today(), BASE)):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    return payload


def _write_run_status(run_failed):
    """Write per-product status to logs/run_status_<date>.json
    (atomically) and return the list of FAILED product names."""
    failed_products = [n for n, s in PRODUCT_STATUS.items()
                       if s["status"] != "OK"]
    payload = {
        "date": _today().isoformat(),
        "run_ok": not run_failed,
        "products": PRODUCT_STATUS,
    }
    try:
        os.makedirs(os.path.join(BASE, "logs"), exist_ok=True)
        path = paths.run_status_path(_today(), BASE)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except Exception as e:
        print(f"# WARNING: per-product status failed to write: {e!r}")
    try:
        _write_run_manifest()
    except Exception as e:
        print(f"# WARNING: run manifest failed to write: {e!r}")
    return failed_products


FIXTURE_SLUGS = ("EPL", "La_liga", "Bundesliga", "Serie_A", "Ligue_1")
FIXTURE_FRESH_H = 12.0        # below this, fixture refresh is skipped
FIXTURE_MAX_STALE_H = 48.0    # above this, prediction must not run


def _fixtures_age_h():
    """Age (hours) of the stalest league fixture file; inf if any is missing.
    The repo chain used to never refresh or check fixture age
    (GPT audit 2026-10-31, G) — freshness only came from an external
    caller."""
    now = time.time()
    ages = []
    for slug in FIXTURE_SLUGS:
        p = os.path.join(BASE, "xg_raw", f"{slug}_2026_fixtures.json")
        if not os.path.exists(p):
            return float("inf")
        ages.append((now - os.path.getmtime(p)) / 3600.0)
    return max(ages)


class _Tee:
    """Duplicate stdout to a log file: shadow output used to live only in the
    caller's stdout (cron), so per-step claims (e.g. failed_dates
    in the step log) could not be re-verified from disk (round 7 audit)."""

    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            try:
                st.write(s)
            except Exception:
                pass
        # Flush every stream except the real stdout: without this the log on
        # disk stays empty until the buffer fills / the process ends, even though
        # its point is precisely to be read while the run is still going.
        for st in self.streams[1:]:
            try:
                st.flush()
            except Exception:
                pass
        return len(s)

    def flush(self):
        for st in self.streams:
            try:
                st.flush()
            except Exception:
                pass


def _run_py(script, *args):
    return subprocess.run([sys.executable, os.path.join(BASE, script), *args],
                          capture_output=True, text=True, timeout=600)


# Prediction files archived daily (write-once) as the pre-kickoff
# snapshot that later calibration grading reads.
ARCHIVE_FILES = [product_filename(name) for name in (
    "predictions", "corners", "cups", "corners_cups", "sot", "cards",
    "corners_1h")]


def _has_data_rows(path):
    """True when a CSV has at least one non-empty data row."""
    try:
        with open(path, newline="", encoding="utf-8") as f:
            rdr = csv.reader(f)
            next(rdr, None)
            return any(any(cell.strip() for cell in row) for row in rdr)
    except (OSError, UnicodeDecodeError):
        return False


def _archive_snapshots(target_date=None):
    """Copy today's prediction files to archive/<date>/, write-once.

    A same-day rerun after kickoff must not overwrite the morning
    pre-kickoff snapshot, so existing files are kept; only missing
    files are copied. One exception: a header-only archived file
    (from a degraded first run) may be replaced by a source that
    has data rows.
    """
    d = target_date or _today()
    dest = os.path.join(BASE, "archive", d.isoformat())
    os.makedirs(dest, exist_ok=True)
    copied, kept = [], []
    for fn in ARCHIVE_FILES:
        src = os.path.join(BASE, fn)
        if not os.path.exists(src):
            continue
        out = os.path.join(dest, fn)
        if os.path.exists(out) and not (
                not _has_data_rows(out) and _has_data_rows(src)):
            kept.append(fn)
            continue
        tmp = out + ".tmp"
        with open(src, "rb") as fi, open(tmp, "wb") as fo:
            fo.write(fi.read())
        os.replace(tmp, out)
        copied.append(fn)
    return {"date": d.isoformat(), "archived": copied, "kept": kept,
            "skipped": []}


def run_daily():
    print("#" * 70)
    print("# LIVE SHADOW DAILY RUN")
    print("#" * 70)
    failed = False
    PRODUCT_STATUS.clear()

    # [1/15] League fixture freshness (GPT audit 2026-10-31, G): refresh inside
    # the chain if the stalest file passes the threshold, and do not
    # run prediction at all if fixtures remain too stale —
    # a stale schedule/postponements poison all downstream products.
    fixtures_ok = True
    try:
        age = _fixtures_age_h()
        if age <= FIXTURE_FRESH_H:
            print(f"[1/15] fixtures: fresh ({age:.1f} hours), refresh skipped")
        else:
            print(f"[1/15] fixtures: age {age:.1f} hours > "
                  f"{FIXTURE_FRESH_H:.0f} hours — refreshing the schedule "
                  f"(TipsterArea/Understat)")
            import refresh_fixtures
            srcs = refresh_fixtures.main() or {}
            age = _fixtures_age_h()
            print(f"[1/15] fixtures: age after refresh {age:.1f} hours")
            # A12-2: a league whose source is the disk fallback is NOT fresh —
            # its content is a frozen dump whose mtime was just rewritten,
            # so the age check below must not read it as a
            # successful refresh. Prediction still runs on the last known
            # schedule (the dump holds a full season), but the run is
            # marked failed so the dead source is visible.
            fb = sorted(d for d, s in srcs.items()
                        if str(s).startswith("fallback"))
            if fb:
                failed = True
                print(f"[1/15] FAILED fixtures: leagues {', '.join(fb)} "
                      f"refreshed from the disk fallback (frozen content), "
                      f"not from a fresh source — run marked failed, "
                      f"prediction continues on the last schedule")
        if age > FIXTURE_MAX_STALE_H:
            fixtures_ok = False
            failed = True
            print(f"[1/15] FAILED fixtures: stale fixture file "
                  f"({age:.1f} hours > {FIXTURE_MAX_STALE_H:.0f} hours) and "
                  f"the refresh did not fix it — prediction skipped")
    except Exception as e:
        # A12-6: this handler must not collapse too — a _fixtures_age_h
        # that failed to stat here used to be able to kill the shadow before the
        # failure banner and the grading steps. Default inf = stale.
        try:
            age = _fixtures_age_h()
        except Exception:
            age = float("inf")
        # Round 13: the refresh can die MID-loop after some
        # leagues were written from the disk fallback — the A12-2 success path
        # is not reached, but the sources of the leagues that did finish are recorded
        # in refresh_fixtures.LAST_SOURCES; those fallback leagues must still
        # mark the run failed and be named.
        fb = []
        try:
            import refresh_fixtures as _rf
            fb = sorted(d for d, s in (_rf.LAST_SOURCES or {}).items()
                        if str(s).startswith("fallback"))
        except Exception:
            fb = []
        if fb:
            failed = True
            print(f"[1/15] FAILED fixtures: leagues {', '.join(fb)} "
                  f"refreshed from the disk fallback (frozen content) "
                  f"before the refresh failed ({e!r}) — run marked "
                  f"failed, prediction continues on the last schedule")
        if age > FIXTURE_MAX_STALE_H:
            fixtures_ok = False
            failed = True
            print(f"[1/15] FAILED fixtures: refresh failed ({e!r}) and "
                  f"stale file ({age:.1f} hours) — prediction skipped")
        elif not fb:
            print(f"[1/15] WARNING fixtures: refresh failed ({e!r}); "
                  f"continuing with a file aged {age:.1f} hours")

    if not fixtures_ok:
        _prod("fixtures", False,
              "stale fixture file and the refresh did not fix it")
    elif failed:
        _prod("fixtures", False,
              "some leagues refreshed from the disk fallback (frozen content)")
    else:
        _prod("fixtures", True)

    # pred_ok is the prediction-consumer gate (GPT audit 2026-10-31, B):
    # a failure/partial in [2/15] used to only mark the exit code, while
    # prediction consumers kept reading the previous run's success file
    # and the archive copied it into a
    # new date folder — that stale archive was then graded by the next
    # run as if it were today's recommendation.
    pred_ok = False
    if not fixtures_ok:
        print("[2/15] SKIPPED predictions: fixtures not fresh enough")
    else:
        try:
            from predict_upcoming_refactored import generate_predictions
            res = generate_predictions()
            print(f"[2/15] predictions: {res.get('n_output_rows', 0)} rows "
                  f"(status {res.get('status')})")
            if res.get('t3_status') not in (None, 'ok'):
                print(f"[2/15] WARNING T3: status "
                      f"{res.get('t3_status')} ({res.get('t3_error')}) — "
                      f"T3 columns empty; the meta path cannot be distinguished "
                      f"from a legitimate zero without this row (GPT audit H)")
            if res.get('status') != 'success':
                failed = True
                print(f"[2/15] FAILED predictions: internal status "
                      f"{res.get('status')!r}; prediction consumers skipped, "
                      f"the old file is not consumed/archived")
            else:
                pred_ok = True
        except Exception as e:
            failed = True
            print(f"[2/15] FAILED predictions: {e!r}")
    _prod("predictions", pred_ok,
          None if pred_ok else "league prediction did not succeed on this run")

    # Product status uses the local _ok flag (the steps 4-8 pattern), NOT a
    # delta against the global `failed`: with a delta, this step's failure
    # would be recorded OK in run_status if the run had already failed earlier.
    _ok = True
    try:
        _t_corner = time.time()
        r = _run_py("model_corners_v3.py", "--predict")
        print(f"[3/15] corner predictions: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            failed = True
            _ok = False
        else:
            # rc=0 with an EMPTY corner file even though league predictions exist
            # is a silent failure (it kept passing in the old version).
            def _nrows(fn):
                p = os.path.join(BASE, fn)
                if not os.path.exists(p):
                    return 0
                with open(p, encoding="utf-8") as f:
                    return max(0, sum(1 for _ in f) - 1)
            if _nrows(product_filename("predictions")) > 0 and \
                    _nrows(product_filename("corners")) == 0:
                failed = True
                _ok = False
                print("[3/15] FAILED corner predictions: empty corner "
                      "file even though league predictions exist")
            else:
                # Freshness: the script can exit rc=0 WITHOUT writing
                # (corner_params.json missing / no fixtures) so a
                # stale file keeps passing. A mirror of the full-run corner check.
                _cf = product_path("corners", BASE)
                if os.path.exists(_cf) and \
                        os.path.getmtime(_cf) < _t_corner - 5:
                    failed = True
                    _ok = False
                    print("[3/15] FAILED corner predictions: stale corner "
                          "file (not rewritten by this run)")
    except Exception as e:
        failed = True
        _ok = False
        print(f"[3/15] FAILED corner predictions: {e!r}")
    _prod("corners", _ok,
          None if _ok else "corner step failed (details in the [3/15] log)")

    # [4/15] Shots-on-target (SOT) prediction for upcoming fixtures
    # (model_sot.py, the v5 regression+NB+BB recipe from experiments/sot_model).
    # An independent step like corners — reading fixtures + clean data,
    # not gated on pred_ok — but its product is new and has no downstream
    # consumer yet, so its failure is only a WARNING and does not
    # mark the run failed (the non-critical step pattern).
    _ok, _err = True, None
    try:
        _t_sot = time.time()
        r = _run_py("model_sot.py", "--predict")
        print(f"[4/15] sot predictions: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            _ok, _err = False, f"rc={r.returncode}"
            print(f"[4/15] WARNING sot predictions: rc={r.returncode} "
                  f"(pipeline continues; run not marked failed)")
        else:
            # rc=0 without rewriting = a stale file passes silently
            # (a mirror of the corner freshness check in [3/15], but here
            # only a warning).
            _sf = product_path("sot", BASE)
            if not os.path.exists(_sf) or \
                    os.path.getmtime(_sf) < _t_sot - 5:
                _ok, _err = False, "file not rewritten by this run"
                print("[4/15] WARNING sot predictions: SOT file not "
                      "rewritten by this run")
    except Exception as e:
        _ok, _err = False, repr(e)
        print(f"[4/15] WARNING sot predictions failed: {e!r} "
              f"(pipeline continues; run not marked failed)")
    _prod("sot", _ok, _err)

    # [5/15] Half split (1H/2H) of the production SOT prediction
    # (model_sot_halves_share.py): the v5 total split by the frozen constant
    # league share S=0,4563 — the v9 validation winner over a per-match
    # modelled split (RESULTS_V9_HALVES_PRODUCT.md). A non-critical step
    # like SOT [4/15]: its failure is only a WARNING,
    # and does not mark the run failed.
    _ok, _err = True, None
    try:
        _t_soth = time.time()
        r = _run_py("model_sot_halves_share.py")
        print(f"[5/15] sot halves split: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            _ok, _err = False, f"rc={r.returncode}"
            print(f"[5/15] WARNING sot halves split: rc={r.returncode} "
                  f"(pipeline continues; run not marked failed)")
        else:
            _shf = product_path("sot_halves", BASE)
            if not os.path.exists(_shf) or \
                    os.path.getmtime(_shf) < _t_soth - 5:
                _ok, _err = False, "file not rewritten by this run"
                print("[5/15] WARNING sot halves split: split file "
                      "not rewritten by this run")
    except Exception as e:
        _ok, _err = False, repr(e)
        print(f"[5/15] WARNING sot halves split failed: {e!r} "
              f"(pipeline continues; run not marked failed)")
    _prod("sot_halves", _ok, _err)

    # [6/15] Total yellow-card prediction for upcoming fixtures
    # (model_cards.py, the experiments/cards_model recipe that passed the
    # audit §3C gate on 2026-11-07). A non-critical step like SOT [4/15]:
    # its failure is only a WARNING and does not mark the run failed.
    _ok, _err = True, None
    try:
        _t_cards = time.time()
        r = _run_py("model_cards.py", "--predict")
        print(f"[6/15] cards predictions: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            _ok, _err = False, f"rc={r.returncode}"
            print(f"[6/15] WARNING cards predictions: rc={r.returncode} "
                  f"(pipeline continues; run not marked failed)")
        else:
            _kf = product_path("cards", BASE)
            if not os.path.exists(_kf) or \
                    os.path.getmtime(_kf) < _t_cards - 5:
                _ok, _err = False, "file not rewritten by this run"
                print("[6/15] WARNING cards predictions: cards file not "
                      "rewritten by this run")
    except Exception as e:
        _ok, _err = False, repr(e)
        print(f"[6/15] WARNING cards predictions failed: {e!r} "
              f"(pipeline continues; run not marked failed)")
    _prod("cards", _ok, _err)

    # [7/15] FIRST-HALF corner prediction for upcoming fixtures
    # (model_corners_1h.py, the experiments/half_corners recipe that passed the
    # formal audit §2C C-2 gate on 2026-11-07 — the margin over the naive
    # baseline is only 0.0001, practically a tie; see the experiment RESULTS.md).
    # A non-critical step like SOT [4/15]: its failure is only a
    # WARNING and does not mark the run failed. No 1H odds source yet.
    _ok, _err = True, None
    try:
        _t_c1h = time.time()
        r = _run_py("model_corners_1h.py")
        print(f"[7/15] 1h-corner predictions: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            _ok, _err = False, f"rc={r.returncode}"
            print(f"[7/15] WARNING 1h-corner predictions: rc={r.returncode} "
                  f"(pipeline continues; run not marked failed)")
        else:
            _hf = product_path("corners_1h", BASE)
            if not os.path.exists(_hf) or \
                    os.path.getmtime(_hf) < _t_c1h - 5:
                _ok, _err = False, "file not rewritten by this run"
                print("[7/15] WARNING 1h-corner predictions: 1H corner file "
                      "not rewritten by this run")
    except Exception as e:
        _ok, _err = False, repr(e)
        print(f"[7/15] WARNING 1h-corner predictions failed: {e!r} "
              f"(pipeline continues; run not marked failed)")
    _prod("corners_1h", _ok, _err)

    # [8/15] Per-half corner presentation (model_corners_halves.py):
    # the first half reuses the adopted 1H corner model output from the
    # previous step; the second half is derived by subtraction from the
    # production FT mu (already including the territorial multiplier) — NOT a new
    # model and with no validation of its own. A non-critical step
    # like [7/15]: its failure is only a WARNING. No per-half corner
    # odds source yet.
    _ok, _err = True, None
    try:
        _t_ch = time.time()
        r = _run_py("model_corners_halves.py")
        print(f"[8/15] corner halves: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            _ok, _err = False, f"rc={r.returncode}"
            print(f"[8/15] WARNING corner halves: rc={r.returncode} "
                  f"(pipeline continues; run not marked failed)")
        else:
            _chf = product_path("corner_halves", BASE)
            if not os.path.exists(_chf) or \
                    os.path.getmtime(_chf) < _t_ch - 5:
                _ok, _err = False, "file not rewritten by this run"
                print("[8/15] WARNING corner halves: corner halves "
                      "file not rewritten by this run")
    except Exception as e:
        _ok, _err = False, repr(e)
        print(f"[8/15] WARNING corner halves failed: {e!r} "
              f"(pipeline continues; run not marked failed)")
    _prod("corner_halves", _ok, _err)

    # [9/15] Half split (1H/2H) of the production GOALS prediction
    # (model_goals_halves.py): the production FT lambdas split by the
    # frozen constant share (first half: home 0,4419, away 0,4440),
    # pure Poisson, WITHOUT correction and without per-match half
    # modelling — the null design whose numbers were verified in halves
    # experiment 3 under the production-faithful refit harness (Over 1.5
    # calibration +0,22pp first half / -0,71pp second half, n = 5.255;
    # RESULTS_HALVES_GOALS_V3.md, user shipping decision
    # 2026-11-08). A pure consumer of the league prediction, so gated on
    # pred_ok like the other consumers; a non-critical step like
    # [8/15]: its failure is only a WARNING. No per-half goals
    # odds source yet.
    try:
        if not pred_ok:
            raise _SkipStep("league prediction did not succeed on this run")
        _t_gh = time.time()
        r = _run_py("model_goals_halves.py")
        print(f"[9/15] goal halves: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            _prod("goals_halves", False, f"rc={r.returncode}")
            print(f"[9/15] WARNING goal halves: rc={r.returncode} "
                  f"(pipeline continues; run not marked failed)")
        else:
            _ghf = product_path("goals_halves", BASE)
            if not os.path.exists(_ghf) or \
                    os.path.getmtime(_ghf) < _t_gh - 5:
                _prod("goals_halves", False,
                      "file not rewritten by this run")
                print("[9/15] WARNING goal halves: split file "
                      "not rewritten by this run")
            else:
                _prod("goals_halves", True)
    except _SkipStep as e:
        _prod("goals_halves", False, f"skipped: {e}")
        print(f"[9/15] SKIPPED goal halves: {e}")
    except Exception as e:
        _prod("goals_halves", False, repr(e))
        print(f"[9/15] WARNING goal halves failed: {e!r} "
              f"(pipeline continues; run not marked failed)")

    # Local _ok flag, not a global `failed` delta — see the note
    # at the corner step [3/15].
    _ok = True
    try:
        import predict_cups
        rc = predict_cups.main()
        print(f"[10/15] cup predictions: {rc.get('n_gol', 0)} goals, "
              f"{rc.get('n_corner', 0)} corner")
        if rc.get('status') == 'failed':
            failed = True
            _ok = False
            print("[10/15] FAILED cup predictions: cup fixtures exist "
                  "but zero mapped goals predictions")
    except Exception as e:
        failed = True
        _ok = False
        print(f"[10/15] FAILED cup predictions: {e!r}")
    _prod("cups", _ok,
          None if _ok else "cup step failed (details in the [10/15] log)")

    # Tipsterarea results synchronisation for yesterday + H-2 explicitly
    # (before grading). --fresh forces a network fetch (the 20-minute date-page
    # cache is skipped) so late-finishing matches are included. A network
    # failure does not fail the pipeline — record a warning and continue.
    # Local _ok flag, not a global `failed` delta — see the note
    # at the corner step [3/15].
    _ok = True
    try:
        y = _today() - timedelta(days=1)
        y2 = _today() - timedelta(days=2)
        r = _run_py("ta_scrape.py", y.isoformat(), y2.isoformat(), "--fresh")
        out = (r.stdout or "").strip()
        err = (r.stderr or "").strip()
        shown = out[-300:] if out else err[-300:]
        # A partial failure (one date failed, another succeeded)
        # makes the CLI exit 0 and its warning exists only in stderr —
        # show the failure-marker context so the missing date is
        # not silent (round 5 audit). Context around the marker,
        # not the tail: a marker >300 characters from the end of stderr
        # used to escape the tail cut (round 7 audit).
        if err and "failed" not in shown and "FAILED" not in shown:
            _i = err.find("failed")
            if _i < 0:
                _i = err.find("FAILED")
            if _i >= 0:
                shown += f" | stderr: ...{err[max(0, _i - 40):_i + 160]}"
        print(f"[11/15] tipsterarea results sync: rc={r.returncode} | {shown}")
        if r.returncode != 0:
            failed = True
            _ok = False
            print(f"[11/15] FAILED ta sync rc={r.returncode} "
              f"(pipeline continues, but the run is marked failed)")
    except Exception as e:
        failed = True
        _ok = False
        print(f"[11/15] FAILED ta sync: {e!r} "
              f"(pipeline continues, but the run is marked failed)")
    _prod("ta_sync", _ok,
          None if _ok else "TA results synchronisation failed (details in the [11/15] log)")

    # [12/15] TA bet grading (ta/best_bets.csv) from the results.csv just
    # synchronised in [11/15]. grade() has existed for a long time but was never
    # called by any chain, so OPEN bets piled up ungraded for
    # weeks (round 7 audit). Idempotent; corner bets
    # without actual data are left OPEN by grade() itself.
    # Failure = a warning (bookkeeping, not data).
    try:
        import ta_model
        ta_model.grade()
        print("[12/15] ta bet grading: done")
        _prod("ta_bet_grading", True)
    except Exception as e:
        _prod("ta_bet_grading", False, repr(e))
        print(f"[12/15] WARNING ta bet grading failed: {e!r}")

    # Build TA model markets (ta_model): model_markets.csv from
    # today's predictions and the latest synced market snapshots.
    # Gated on pred_ok like other prediction consumers; failure
    # marks the run failed.
    try:
        if not pred_ok:
            raise _SkipStep("league prediction did not succeed on this run")
        import ta_model
        if ta_model.build():
            # build() returns 1 without writing model_markets when
            # ta/fixtures.csv is empty; without this check the step
            # would record success on a stale file.
            raise RuntimeError("ta_model.build() rc != 0 "
                               "(ta/fixtures.csv empty?)")
        print("[13/15] ta_model build: done")
        _prod("ta_model", True)
    except _SkipStep as e:
        _prod("ta_model", False, f"skipped: {e}")
        print(f"[13/15] SKIPPED ta_model build: {e}")
    except Exception as e:
        failed = True
        _prod("ta_model", False, repr(e))
        print(f"[13/15] FAILED ta_model build: {e!r} "
              f"(pipeline continues, but the run is marked failed)")

    # Archive daily prediction snapshots. The archive is the input
    # for later calibration grading, so stale files must not be
    # copied into a new date folder; this step is gated on pred_ok.
    try:
        if not pred_ok:
            raise _SkipStep("league prediction did not succeed on this run")
        ar = _archive_snapshots()
        print(f"[14/15] archive {ar['date']}: {len(ar['archived'])} files"
              f" (+{len(ar.get('kept', []))} already present, write-once)")
        if ar.get("skipped"):
            print(f"[14/15] ! file skipped (different date generation): "
                  f"{ar['skipped']}")
        _prod("archive", True)
    except _SkipStep as e:
        _prod("archive", False, f"skipped: {e}")
        print(f"[14/15] SKIPPED archive: {e}")
    except Exception as e:
        failed = True
        _prod("archive", False, repr(e))
        print(f"[14/15] FAILED archive: {e!r} "
              f"(pipeline continues, but the run is marked failed)")

    # [15/15] New-market grading (total SOT, total cards, 1H corners)
    # from archive snapshots -> ledger/new_market_grades.jsonl +
    # new_market_summary.json (grade_new_markets.py). Additive: it does not
    # touch the existing recommendation ledger/calibration. A
    # non-critical step like the products it grades: failure is only a
    # WARNING and does not mark the run failed, but is recorded FAILED in
    # the per-product status.
    try:
        r = _run_py("grade_new_markets.py")
        out = (r.stdout or r.stderr or "").strip()
        print(f"[15/15] new-market grading: rc={r.returncode} | {out[-300:]}")
        if r.returncode != 0:
            _prod("new_market_grading", False, f"rc={r.returncode}")
            print("[15/15] WARNING new-market grading failed "
                  "(continuing; run not marked failed)")
        else:
            _prod("new_market_grading", True)
    except Exception as e:
        _prod("new_market_grading", False, repr(e))
        print(f"[15/15] WARNING new-market grading failed: {e!r} "
                  "(continuing; run not marked failed)")

    _failed_products = _write_run_status(failed)
    if _failed_products:
        print(f"# FAILED PRODUCTS: {', '.join(_failed_products)}")
    else:
        print("# ALL PRODUCTS OK")
    if failed:
        print("# LIVE SHADOW: SOME STEPS FAILED")
        sys.exit(1)
    print("# LIVE SHADOW OK")


# ---- full run (weekly refit) ----

CUP_LEAGUES = ("England - EFL Cup", "Germany - Cup Germany")

XG_SLUGS = FIXTURE_SLUGS
# Refresh training data for the current season only (2627). Override via env if needed.
REFRESH_SEASON = os.environ.get("FOOTBALL_REFRESH_SEASON", "2627")

# Steps whose 'partial' status is SOFT: it does not block downstream
# steps and does not fail the run, but is still recorded in
# partial_steps + last_full_pipeline.json (round 8 audit). The reason:
# partial degradation in these two steps leaves old artefacts
# that are still valid — model: a division state that failed to fit stays at the previous
# version (other divisions are fresh); odds: the football-data source is indeed
# empty in production, so an exception in one division changes no
# output at all. A partial from OTHER steps (xg, scoring) remains hard.
SOFT_PARTIAL_STEPS = {"model", "odds"}


def _cup_fixture_ids(days):
    """Cup fixture game_ids (EFL Cup / DFB Pokal) within a date window.

    If there are no cup fixtures, return empty (no-cup-date behaviour
    is unchanged). Used to make sure cup market odds are available.
    """
    try:
        fpath = paths.product_path("ta_fixtures", BASE)
        lo, hi = min(days), max(days)
        ids = []
        with open(fpath, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                if r.get("league") not in CUP_LEAGUES:
                    continue
                d = r.get("date", "")
                if lo.isoformat() <= d <= hi.isoformat():
                    ids.append(r["game_id"])
        return ids
    except Exception as exc:
        print(f"WARNING: cup fixtures could not be read: "
              f"{type(exc).__name__}: {exc}")
        return []


def log(msg: str, level: str = "INFO"):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] [{level}] {msg}")


class PipelineOrchestrator:
    """Main orchestrator for the football prediction pipeline."""

    def __init__(self, config: dict = None, verbose: bool = True):
        self.loader = get_loader()
        self.config = config or get_config()
        self.verbose = verbose
        self.half_life = self.config.get('hl', 270.0)
        self.w_1x2 = self.config.get('w_1x2', 0.05)
        self.w_ou = self.config.get('w_ou', 0.05)
        self.max_train = self.config.get('max_train', 4000)
        self.start_time = None
        self.stats = defaultdict(int)

    def run_full_pipeline(self) -> dict:
        """Run the complete pipeline from start to finish."""
        self.start_time = time.time()
        results = {}
        log("=" * 60, "INFO")
        log("Starting Full Pipeline", "INFO")
        log("=" * 60, "INFO")

        # Order + dependency gates (round 7 audit, MEDIUM): a
        # step failure used to NOT isolate the next steps —
        # a failed (and rolled-back) refresh was still followed by fit/scoring
        # overwriting state & predictions, so the artefacts on disk looked
        # fresh and the only trace of failure was the final status.
        # Now steps whose upstream is 'failed'/'partial' are skipped and
        # recorded 'skipped'. Corners run AFTER scoring so their empty/stale
        # file guard reads this run's predictions_upcoming.csv,
        # not the previous run's. The TA steps (scrape/model) are independent
        # of the training data and always run; validation always runs
        # (pure reporting).
        steps = [
            ("refresh", self.step_refresh_training_data, ()),
            ("data", self.step_check_data, ()),
            ("xg", self.step_build_xg, ("refresh",)),
            ("model", self.step_fit_models, ("refresh",)),
            ("scoring", self.step_score_upcoming, ("refresh", "xg", "model")),
            # Corner inputs are refresh products (match history,
            # fixture JSON, fitted params) — NOT league scoring
            # output; the corner step verifies its own output
            # freshness. Round 17 reverts the round-38 scoring
            # dependency, whose stated premise was wrong.
            ("corner_model", self.step_score_corners, ("refresh",)),
            ("odds", self.step_integrate_odds, ("scoring",)),
            ("ta_scrape", self.scrape_live_odds, ()),
            ("ta_model", self.step_ta_model, ()),
            ("cups", self.step_predict_cups, ("refresh",)),
            ("validation", self.step_validation, ()),
        ]
        current = None
        self._run_results = results
        try:
            for name, fn, blocked_by in steps:
                # 'skipped' because of a failed upstream also blocks:
                # without this the skip chain stops at the first step
                # and downstream steps keep consuming stale artefacts.
                # 'partial' only blocks from non-soft steps
                # (SOFT_PARTIAL_STEPS).
                def _blocks(step_name, v):
                    if not isinstance(v, dict):
                        return False
                    if v.get('status') == 'failed':
                        return True
                    if v.get('status') == 'partial':
                        return step_name not in SOFT_PARTIAL_STEPS
                    return (v.get('status') == 'skipped'
                            and str(v.get('reason', '')).startswith(
                                'upstream_failed'))
                bad = [b for b in blocked_by
                       if _blocks(b, results.get(b))]
                if bad:
                    log(f"  ! {name} skipped: upstream step failed: {bad}",
                        "WARN")
                    results[name] = {
                        'status': 'skipped',
                        'reason': f"upstream_failed:{','.join(bad)}"}
                    continue
                current = name
                results[name] = fn()
                current = None
            results['status'] = 'completed'
        except Exception as e:
            log(f"Pipeline failed: {str(e)}", "ERROR")
            traceback.print_exc()
            results['status'] = 'failed'
            results['error'] = str(e)
            if current:
                # A step that throws was never recorded in
                # results, so the aggregation below did not see it and
                # last_full_pipeline.json showed empty failed_steps
                # for a clearly failed run (round 8 audit).
                results['error_step'] = current

        # Status honesty (audit K4): a step reporting 'failed'
        # must not be covered by a 'completed' status. Callers (the weekly refit
        # cron) read this field and the process exit code.
        # 'partial' (e.g. the legacy step_score_upcoming fallback) is also
        # a failure for the aggregation — the daily chain rejects any status
        # other than 'success' the same way (round 3 audit).
        failed_steps = [k for k, v in results.items()
                        if isinstance(v, dict)
                        and (v.get('status') == 'failed'
                             or (v.get('status') == 'partial'
                                 and k not in SOFT_PARTIAL_STEPS))]
        # 'skipped' because of a missing module (ImportError) is a real
        # failure, not a voluntary skip — it also fails the run. A skip because of a
        # failed upstream is not double-counted: its upstream is already recorded.
        failed_steps += [k for k, v in results.items()
                         if isinstance(v, dict)
                         and v.get('status') == 'skip'
                         and v.get('reason') == 'module_not_found']
        # A step that throws an exception (error_step) also fails,
        # even though its result dict was never formed.
        if (results.get('error_step')
                and results['error_step'] not in failed_steps):
            failed_steps.append(results['error_step'])
        # Soft partial: recorded and visible, does not fail the run.
        partial_steps = [k for k, v in results.items()
                         if isinstance(v, dict)
                         and v.get('status') == 'partial'
                         and k in SOFT_PARTIAL_STEPS]
        if partial_steps:
            results['partial_steps'] = partial_steps
            log(f"Pipeline finished with PARTIAL steps: "
                f"{partial_steps}", "WARN")
        if failed_steps:
            results['failed_steps'] = failed_steps
            if results.get('status') == 'completed':
                results['status'] = 'failed'
            log(f"Pipeline finished with FAILED steps: {failed_steps}",
                "ERROR")

        # Trace of the last complete run for /api/status: model is_stale
        # cannot distinguish a failed weekly refit from a healthy daily
        # fit (the daily fit rewrites updated_at), so
        # --run-all success is recorded explicitly in this file
        # (round 7 audit).
        try:
            rec = {"finished_at": datetime.now(timezone.utc).isoformat(),
                   "status": results.get('status'),
                   "failed_steps": results.get('failed_steps', [])}
            if results.get('partial_steps'):
                rec["partial_steps"] = results['partial_steps']
            if results.get('error'):
                rec["error"] = results['error']
                rec["error_step"] = results.get('error_step')
            tmp = paths.product_path("last_full_pipeline", BASE) + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(rec, f)
            os.replace(tmp, paths.product_path("last_full_pipeline", BASE))
        except Exception:
            pass

        runtime = time.time() - self.start_time
        log(f"\nPipeline completed in {runtime:.1f}s", "INFO")
        log(f"Stats: {dict(self.stats)}", "INFO")
        return results

    # ---- training data refresh (football-data.co.uk + Understat xG) ----
    @staticmethod
    def _cur_season_label(on=None) -> str:
        """Current-season label ("2026/27"): the season starts in July.

        The old version used the raw calendar year, so from 1 January
        the label jumped to the next season (a vacuum: 0 rows) and the current-season
        shrink check stopped working mid-season
        (round 7 audit).
        """
        d = on or datetime.now().date()
        y = d.year if d.month >= 7 else d.year - 1
        return f"{y}/{str(y + 1)[-2:]}"

    @staticmethod
    def _clean_stats(path):
        """{total, max_date, cur_season, div_counts} from all_matches_clean.csv."""
        total = max_date = cur = 0
        div_counts = {}
        if not os.path.exists(path):
            return {"total": 0, "max_date": None, "cur_season": 0,
                    "div_counts": {}}
        seas = PipelineOrchestrator._cur_season_label()
        with open(path, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                total += 1
                d = (r.get("Date") or "")[:10]
                if d and d > (max_date or ""):
                    max_date = d
                if r.get("Season") == seas:
                    cur += 1
                dv = r.get("Div") or "?"
                div_counts[dv] = div_counts.get(dv, 0) + 1
        return {"total": total, "max_date": max_date, "cur_season": cur,
                "div_counts": div_counts}

    def _xg_year(self) -> str:
        return f"20{REFRESH_SEASON[:2]}"

    def _xg_dump_counts(self) -> dict:
        out = {}
        yr = self._xg_year()
        for slug in XG_SLUGS:
            p = os.path.join(paths.XGRAW, f"{slug}_{yr}.json")
            if not os.path.exists(p):
                out[slug] = -1
                continue
            try:
                with open(p, encoding="utf-8") as f:
                    out[slug] = len(json.load(f))
            except Exception:
                out[slug] = -1
        return out

    def _refresh_understat_seasons(self, ts) -> bool:
        """Refresh the season dumps ({League}_{yr}.json) via the season chain
        refresh_fixtures.fetch_season (FotMob -> Understat; since
        2026-11-03 its main source is FotMob). Return False if anything
        failed."""
        from refresh_fixtures import fetch_season
        ok = True
        yr = self._xg_year()
        for slug in XG_SLUGS:
            p = os.path.join(paths.XGRAW, f"{slug}_{yr}.json")
            try:
                fresh = fetch_season(slug)
            except Exception as e:
                log(f"  ! season {slug} fetch failed: {e!r}", "WARN")
                ok = False
                continue
            if not fresh:
                log(f"  ! season {slug} empty", "WARN")
                ok = False
                continue
            if os.path.exists(p):
                shutil.copy2(p, f"{p}.bak-{ts}")
            tmp = p + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(fresh, f, ensure_ascii=False)
            os.replace(tmp, p)
            log(f"  OK season {slug}: {len(fresh)} matches -> "
                f"{os.path.basename(p)}", "INFO")
        return ok

    def _rotate_clean_backups(self, clean_path):
        """Keep the 3 newest clean-file backups. Without this every refit
        adds ~33 MB of .bak without limit (~1,7 GB/year)."""
        try:
            _baks = sorted(glob.glob(clean_path + ".bak-*"))
            for _old in _baks[:-3]:
                os.remove(_old)
        except Exception:
            pass

    def _discard_run_backups(self, transient_baks, ts):
        """Discard this run's transient backups (raw, all_matches.csv,
        xG dumps): their rollback insurance has been used — either
        restored (the failure path) or no longer needed (success).
        Generational clean-file backups are not discarded; they are managed by
        _rotate_clean_backups."""
        for bak in transient_baks:
            try:
                os.remove(bak)
            except OSError:
                pass
        yr = self._xg_year()
        for slug in XG_SLUGS:
            bak = os.path.join(paths.XGRAW, f"{slug}_{yr}.json") + f".bak-{ts}"
            try:
                os.remove(bak)
            except OSError:
                pass
        # Sweep leftover xG-dump .bak files from OLD runs: the discard above only
        # knows this run's names, so backups left by old code
        # (which made .bak files but never discarded them) would remain
        # forever. Discard runs after this run's restore finishes,
        # so any remaining .bak belongs only to completed runs —
        # it has no consumer (round 8 audit).
        for stale in glob.glob(os.path.join(paths.XGRAW, "*.json.bak-*")):
            try:
                os.remove(stale)
            except OSError:
                pass

    def step_refresh_training_data(self) -> dict:
        """Refresh the training data before fitting (current season only).

        Order: download the football-data.co.uk 2627-season CSVs (21 divisions) ->
        aggregate (prepare) -> clean (clean) -> refresh the Understat xG dumps.
        Timestamped backups before overwriting; row validation must not decrease; on
        failure -> roll back to the old files and report. Without API-Football.
        """
        log("\n[Step refresh] Refresh data latih (football-data + xG)...")
        clean_path = paths.DATA_CLEAN
        # Microsecond resolution: a 1-second stamp makes two refreshes
        # in the same second share a backup name, merging two
        # backup generations into one name (round 8 audit).
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

        # Back up ALL files this step will overwrite, not only the
        # clean file: the old rollback only restored
        # all_matches_clean.csv, while the raw downloads, all_matches.csv
        # (the prepare output) and the xG dumps were left in a new/mixed
        # state while the log claimed "rolled back"
        # (round 7 audit, MEDIUM). Clean-file backups are
        # generational (rotated, keep 3); the rest are transient — used
        # for this run's rollback, then discarded.
        baks = []
        transient_baks = []
        existed = {}  # path -> existed before this run (for rollback)

        def _note(path):
            if path not in existed:
                existed[path] = os.path.exists(path)

        def _backup(path, transient=False):
            _note(path)
            if existed[path]:
                bak = f"{path}.bak-{ts}"
                shutil.copy2(path, bak)
                baks.append(bak)
                if transient:
                    transient_baks.append(bak)

        # Record the existence of ALL files this run can touch
        # BEFORE the try: the rollback delete loop uses `existed` to
        # recognise run-created files, so the record must be complete
        # from the start. The record used to be filled gradually inside the try —
        # after _clean_stats and the sequential backups — so a
        # failure before/during the backup phase made existing raw files
        # look run-created and get deleted by the
        # rollback, in a run that overwrote nothing (round
        # 9 audit, MEDIUM). _note only calls os.path.exists,
        # which cannot raise.
        _note(clean_path)
        _note(paths.DATA_RAW)
        for rp in sorted(glob.glob(os.path.join(
                paths.RAW_DIR, f"*_{REFRESH_SEASON}.csv"))):
            _note(rp)
        _yr0 = self._xg_year()
        for slug in XG_SLUGS:
            _note(os.path.join(paths.XGRAW, f"{slug}_{_yr0}.json"))

        issues = []
        shrink_issues = []
        dl = p = c = None
        before = {"total": 0, "max_date": 0, "cur_season": 0,
                  "div_counts": {}}
        after = dict(before)
        # Legitimate football-data corrections (duplicate fixtures removed, results
        # annulled) shrink one division and would fail
        # EVERY subsequent refresh — rollback restores the old file
        # and the same shrink is detected again next week. One-off manual
        # acceptance: REFRESH_ACCEPT_SHRINK=1 treats shrink issues
        # as warnings for that run only (round 8 audit).
        accept_shrink = os.environ.get("REFRESH_ACCEPT_SHRINK") == "1"
        try:
            # Initial statistics + all backups INSIDE the try: they used to be outside,
            # so a filesystem error during backup escaped this step
            # and cancelled the whole run_full_pipeline — including the
            # independent TA steps — without rollback (round 8).
            before = self._clean_stats(clean_path)
            after = dict(before)
            _backup(clean_path)
            _backup(paths.DATA_RAW, transient=True)
            for rp in sorted(glob.glob(os.path.join(
                    paths.RAW_DIR, f"*_{REFRESH_SEASON}.csv"))):
                _backup(rp, transient=True)

            from download import download
            dl = download(seasons=[REFRESH_SEASON], force=True)
            log(f"  football-data {REFRESH_SEASON}: "
                f"{dl['ok']}/{dl['total']} files", "INFO")
            if dl["ok"] < dl["total"]:
                # download() never raises per file: a failed file
                # stays at the old version on disk, so without this check a refit could
                # "succeed" on week-old stale data — the shrink validation
                # below does not catch it because the stale data row count is the
                # same (round 6 audit, M1).
                issues.append(f"incomplete football-data download: "
                              f"{dl['ok']}/{dl['total']} files")

            # An incomplete download = stop here: running
            # prepare/clean over mixed raw data only wastes work
            # and overwrites artefacts before rollback (round 7 audit).
            if not issues:
                from prepare import prepare
                from clean import clean
                p = prepare()
                c = clean()
                # The clean() validation result used to be read by nobody
                # (GPT audit 2026-10-31, D): remaining violations —
                # including unparseable goal cells — were only
                # printed, while the defective data was still committed and the
                # transient backups discarded. Now a violation is a
                # pre-commit issue and follows the same rollback
                # path. The current data baseline is indeed 0 violations,
                # so a non-zero value means the source sent corrupt cells.
                if c.get("violations"):
                    issues.append(
                        f"clean violations: {c['violations']} remaining "
                        f"violations in the new clean data")
                after = self._clean_stats(clean_path)

                if after["total"] < before["total"]:
                    shrink_issues.append(
                        f"total rows decreased {before['total']}->{after['total']}")
                if after["cur_season"] < before["cur_season"]:
                    shrink_issues.append(
                        f"current-season rows decreased "
                        f"{before['cur_season']}->{after['cur_season']}")
                # PER-DIVISION shrink check: the aggregate check above covers up
                # one shrinking/stale division if other divisions
                # grow (round 7 audit).
                for dv, n0 in sorted(before["div_counts"].items()):
                    n1 = after["div_counts"].get(dv, 0)
                    if n1 < n0:
                        shrink_issues.append(
                            f"division {dv} rows decreased {n0}->{n1}")

            if not issues:
                xg_before = self._xg_dump_counts()
                ok_xg = self._refresh_understat_seasons(ts)
                xg_after = self._xg_dump_counts()
                if not ok_xg:
                    issues.append("understat refresh failed (partial/total)")
                else:
                    for slug in XG_SLUGS:
                        if xg_after.get(slug, 0) < xg_before.get(slug, 0):
                            shrink_issues.append(
                                f"dump {slug} decreased "
                                f"{xg_before.get(slug)}->{xg_after.get(slug)}")
        except Exception as e:
            issues.append(f"exception: {e!r}")
            traceback.print_exc()

        if shrink_issues and accept_shrink:
            log(f"  ! susut data DITERIMA manual "
                f"(REFRESH_ACCEPT_SHRINK=1): {shrink_issues}", "WARN")
            shrink_issues = []
        issues += shrink_issues

        if issues:
            for bak in reversed(baks):
                orig = bak.rsplit(".bak-", 1)[0]
                try:
                    shutil.copy2(bak, orig)
                except Exception as e:
                    log(f"  ! rollback {orig} failed: {e!r}", "ERROR")
            # xG dumps: _refresh_understat_seasons creates
            # {dump}.bak-{ts} before overwriting each slug — restore
            # from there (this backup used to never be used at
            # all, so dumps were left a new/old mix).
            yr = self._xg_year()
            for slug in XG_SLUGS:
                dump = os.path.join(paths.XGRAW, f"{slug}_{yr}.json")
                bak = f"{dump}.bak-{ts}"
                if os.path.exists(bak):
                    try:
                        shutil.copy2(bak, dump)
                    except Exception as e:
                        log(f"  ! rollback {dump} failed: {e!r}", "ERROR")
            # Files that did NOT exist before the run have no backup to
            # restore — delete this run's created version (clean file /
            # all_matches.csv / new xG dump), do not leave it while the
            # log claims rollback (round 8 audit).
            for path, was in existed.items():
                if not was and os.path.exists(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
            # Current-season raw files newly created by this run's download
            # (not in the initial glob) are also this run's creations.
            for rp in glob.glob(os.path.join(
                    paths.RAW_DIR, f"*_{REFRESH_SEASON}.csv")):
                if rp not in existed and os.path.exists(rp):
                    try:
                        os.remove(rp)
                    except OSError:
                        pass
            self._discard_run_backups(transient_baks, ts)
            # Rotation on the failure path too: only the success path used to
            # rotate, so consecutive failed refits piled up clean-file backups
            # without limit (round 7 audit).
            self._rotate_clean_backups(clean_path)
            log(f"  X data refresh FAILED & rolled back: {issues}", "ERROR")
            return {"status": "failed", "issues": issues,
                    "before": before, "after": after}

        self._discard_run_backups(transient_baks, ts)
        self._rotate_clean_backups(clean_path)
        # Post-commit work (loader reload) used to be
        # unguarded: an exception there escaped this step
        # AFTER the new data was committed and the transient backups discarded,
        # so the run was recorded failed via the error_step path with data
        # that was actually already fresh, and independent steps were
        # cancelled too. Now a post failure becomes an honest step
        # result — failed with committed=True — so downstream is
        # gated neatly and independent steps keep running
        # (round 9 audit).
        post_issues = []
        try:
            self.loader.reload_data()
        except Exception as e:
            post_issues.append(f"loader reload failed: {e!r}")
            traceback.print_exc()
        if not post_issues:
            log(f"  OK all_matches_clean.csv: {before['total']}->{after['total']} rows "
                f"(season {REFRESH_SEASON}: {before['cur_season']}->{after['cur_season']})",
                "INFO")
            log(f"      max date: {before['max_date']} -> {after['max_date']}", "INFO")

        if post_issues:
            log(f"  X refresh committed but the post-step failed: "
                f"{post_issues}", "ERROR")
            return {"status": "failed", "issues": post_issues,
                    "before": before, "after": after, "committed": True}

        return {"status": "success", "download": dl, "prepare": p, "clean": c,
                "before": before, "after": after}

    def step_check_data(self) -> dict:
        """Validate that all input data is available."""
        log("\n[Step 1/6] Checking data availability...")

        # Check essential files directly
        data_files = {}
        required_files = [os.path.basename(paths.DATA_CLEAN),
                          os.path.basename(paths.DATA_RAW)]
        for f in required_files:
            path = os.path.join(BASE, f)
            data_files[f] = {
                'exists': os.path.exists(path),
                'size_mb': round(os.path.getsize(path) / (1024*1024), 2) if os.path.exists(path) else 0
            }

        missing_files = [name for name, info in data_files.items()
                        if not info.get('exists')]
        if missing_files:
            raise FileNotFoundError(f"Missing required data files: {missing_files}")

        cache_matches = self.loader.cache.matches
        total_matches = len(cache_matches)
        divisions = list(self.loader.cache.by_div.keys())

        log(f"  OK Data OK: {total_matches:,} matches loaded", "INFO")
        self.stats['matches_loaded'] = total_matches

        # Freshness guard (non-fatal): overly old data/snapshot -> a warning.
        warnings = []
        now_ts = time.time()
        age_days = lambda p: (now_ts - os.path.getmtime(p)) / 86400.0 if os.path.exists(p) else None
        match_age = age_days(os.path.join(
            BASE, os.path.basename(paths.DATA_CLEAN)))
        if match_age is not None and match_age > 7:
            warnings.append(f"all_matches_clean.csv is {match_age:.1f} days old (>7)")
        if match_age is None:
            warnings.append("all_matches_clean.csv not found")
        for w in warnings:
            log(f"  ! FRESHNESS: {w}", "WARN")

        return {
            'all_matches_clean': True,
            'total_matches': total_matches,
            'data_files': data_files,
            'divisions': divisions,
            'freshness_warnings': warnings
        }

    @staticmethod
    def _restore_xg_snap(xg_out, snap):
        """Restore xg_matches.csv from the pre-build snapshot (if any)."""
        if not snap:
            return
        try:
            if os.path.exists(snap):
                shutil.copy2(snap, xg_out)
                os.remove(snap)
                log("  ! xg_matches.csv restored from the snapshot "
                    "(degraded build result rejected)", "WARN")
        except OSError:
            pass

    def step_build_xg(self) -> dict:
        """Build xg_raw/xg_matches.csv from the versioned Understat dumps (local)."""
        log("\n[Step xg] Building xg_matches.csv from the Understat dumps...")
        xg_out = paths.product_path("xg_matches")
        snap = None
        try:
            from data_enrichment.build_xg_matches import build as build_xg
            # build() rewrites xg_matches.csv BEFORE this step
            # can judge its result, so a partial/failed status alone
            # does not protect its artefact: the daily chain will still
            # consume that degraded file. Snapshot first;
            # restore if the build result is degraded (round 8 audit).
            if os.path.exists(xg_out):
                snap = xg_out + ".bak-snap"
                shutil.copy2(xg_out, snap)
            r = build_xg()
            # build() silently skips missing/corrupt dumps
            # (the 'missing' list in its return dict was never read by
            # anyone) — one league completely missing from xg_matches used to
            # still be "success" and the blend fell back to goals-only silently
            # (round 7 audit). A corrupt current-season dump or an
            # empty TOP5 division = partial (a failure for the aggregation);
            # a corrupt historical dump is only recorded.
            missing = r.get("missing") or []
            zero_divs = [d for d, n in (r.get("per_league") or {}).items()
                         if not n]
            yr = self._xg_year()
            cur_missing = [nm for nm, _ in missing
                           if nm.endswith(f"_{yr}.json")]
            if zero_divs or cur_missing:
                log(f"  X build_xg_matches: empty divisions {zero_divs}, "
                    f"corrupt current-season dumps {cur_missing}", "ERROR")
                self._restore_xg_snap(xg_out, snap)
                return {"status": "failed" if not r.get("n_rows") else "partial",
                        **r, "zero_divs": zero_divs}
            if missing:
                log(f"  ! build_xg_matches: {len(missing)} historical dumps "
                    f"skipped: {[nm for nm, _ in missing]}", "WARN")
            log(f"  OK xG matches: {r['n_rows']} rows", "INFO")
            if snap:
                try:
                    os.remove(snap)
                except OSError:
                    pass
            return {"status": "success", **r}
        except Exception as e:
            log(f"  X build_xg_matches failed: {str(e)}", "ERROR")
            traceback.print_exc()
            self._restore_xg_snap(xg_out, snap)
            return {"status": "failed", "error": str(e)}

    def step_fit_models(self) -> dict:
        """Fit or update the model for all TOP5 divisions."""
        log("\n[Step 2/6] Fitting/updating models...")
        results = {}
        today = datetime.now().date()
        xg_map = None  # loaded once, only if a division fits

        for div in TOP5:
            try:
                state = ModelState(div)
                was_loaded = state.load()
                matches = self.loader.get_matches_by_div(div)
                matches_with_scores = [
                    m for m in matches if m.get('yh') is not None
                    and m.get('ya') is not None
                    and m.get('ftr') in ('H', 'D', 'A')
                ]

                if len(matches_with_scores) < 100:
                    log(f"  ! {div}: Insufficient data ({len(matches_with_scores)} matches)", "WARN")
                    continue

                dates = [m['date'] for m in matches_with_scores if m.get('date')]
                cutoff = max(dates) if dates else today

                needs_fit = True
                if was_loaded and state.last_fit_date:
                    days_since_fit = (cutoff - state.last_fit_date).days
                    needs_fit = days_since_fit > 7 or state.mode_mismatch() or state.data_stale() or state.needs_fit(
                        [(m['home'], m['away'], m['yh'], m['ya'], m['date'])
                         for m in matches_with_scores[-100:]], cutoff
                    )

                if needs_fit:
                    log(f"  Fitting {div} (cutoff: {cutoff})...", "INFO")
                    from model_v2 import DC, xg_key
                    if xg_map is None:
                        # _load_xg_map() used to be called inside the per-division
                        # loop (parsing an 18k-row CSV up to 5x);
                        # the same pattern hoisted from
                        # predict_upcoming in round 6 (round 7 audit).
                        from features import _load_xg_map
                        xg_map = _load_xg_map()
                    model = DC()
                    history = [(m['home'], m['away'], m['yh'], m['ya'],
                                xg_map.get(xg_key(div, m['date'], m['home'], m['away']), (None, None))[0],
                                xg_map.get(xg_key(div, m['date'], m['home'], m['away']), (None, None))[1],
                                m['date'])
                              for m in matches_with_scores]
                    model.fit(history[-self.max_train:], cutoff, self.half_life)
                    state.update_from_model(model, cutoff, self.half_life)
                    save_model_state(state)
                    self.stats['models_fit'] += 1
                    log(f"  OK {div}: Model fitted (teams: {len(state.get_known_teams())}, "
                        f"rho: {model.rho})", "INFO")
                else:
                    log(f"  OK {div}: Model up-to-date (fit: {state.last_fit_date})", "INFO")

                results[div] = {
                    'status': 'fit' if needs_fit else 'cached',
                    'last_fit': state.last_fit_date.isoformat() if state.last_fit_date else None,
                    'n_teams': len(state.get_known_teams()),
                    'n_matches_trained': state.n_matches_trained,
                    'rho': state.rho
                }
            except Exception as e:
                log(f"  X {div}: Failed to fit - {str(e)}", "ERROR")
                results[div] = {'status': 'failed', 'error': str(e)}

        # Top-level rollup: the run_full_pipeline aggregation (audit K4) only
        # reads the status at the top level of the step dict; without this a single
        # division fit failure is invisible and the run stays 'completed'
        # (a hole found by the 2026-10-29 re-audit).
        # Some divisions failing = 'partial', not 'failed': a failed
        # division's state is never overwritten (save only happens
        # after a successful fit), so its old version remains valid for
        # scoring, and the gate treats a model partial as
        # soft (round 8 audit). All divisions failing remains 'failed'.
        _div_statuses = [v.get('status') for v in results.values()
                         if isinstance(v, dict)]
        _n_failed = _div_statuses.count('failed')
        if not _div_statuses:
            # No division entered the count (all <100 scored
            # matches, so skipped before being recorded): this step
            # fitted nothing and read no cache — a 'success'
            # label here is dishonest (round 9 audit).
            results['status'] = 'failed'
        elif _n_failed and _n_failed == len(_div_statuses):
            results['status'] = 'failed'
        elif _n_failed:
            results['status'] = 'partial'
        else:
            results['status'] = 'success'
        return results

    def step_score_upcoming(self) -> dict:
        """Generate predictions for upcoming fixtures."""
        log("\n[Step 3/6] Scoring upcoming fixtures...")

        try:
            from predict_upcoming_refactored import generate_predictions
            results = generate_predictions()
            inner = results.get('status')
            if inner is not None and inner != 'success':
                log(f"  X generate_predictions status {inner!r}", "ERROR")
                return {'status': 'failed',
                        'error': f'generate_predictions status {inner!r}',
                        'results': results}
            n_preds = results.get('n_output_rows',
                                  len(results.get('predictions', [])))
            log(f"  OK Generated {n_preds} predictions", "INFO")
            self.stats['predictions_generated'] = n_preds
            return {'status': 'success', 'n_predictions': n_preds, 'results': results}
        except ImportError:
            log("  ! predict_upcoming not refactored, using legacy method", "WARN")
            fixtures = self.loader.load_fixtures("2026")
            log(f"  Found {len(fixtures)} upcoming fixtures", "INFO")
            return {
                'status': 'partial',
                'n_fixtures': len(fixtures),
                'message': 'Using legacy predict_upcoming'
            }

    def step_score_corners(self) -> dict:
        """Generate corner match predictions."""
        log("\n[Step 3/6] Scoring corner predictions...")

        try:
            started = time.time()
            result = subprocess.run(
                [sys.executable, os.path.join(BASE, "model_corners_v3.py"), "--predict"],
                capture_output=True, text=True, timeout=120
            )
            if result.returncode != 0:
                log(f"  X Corner model rc={result.returncode}", "ERROR")
                return {'status': 'failed', 'error': f'rc={result.returncode}',
                        'stderr': (result.stderr or '')[-300:]}

            corner_file = paths.product_path("corners", BASE)
            if os.path.exists(corner_file):
                if os.path.getmtime(corner_file) < started - 5:
                    log("  X Corner predictions file is stale "
                        "(not rewritten by this run)", "ERROR")
                    return {'status': 'failed', 'error': 'stale_output'}
                with open(corner_file, 'r') as f:
                    rows = list(csv.DictReader(f))
                if not rows:
                    # A fresh but EMPTY file even though league predictions exist =
                    # a silent failure (it passed as success in the old version).
                    pred_file = paths.product_path("predictions", BASE)
                    n_pred = 0
                    if os.path.exists(pred_file):
                        with open(pred_file, 'r') as f:
                            n_pred = len(list(csv.DictReader(f)))
                    if n_pred > 0:
                        log("  X Corner predictions empty while league "
                            "predictions exist", "ERROR")
                        return {'status': 'failed', 'error': 'empty_output'}
                log(f"  OK Corner predictions: {len(rows)} rows", "INFO")
                self.stats['corner_predictions'] = len(rows)
                return {
                    'status': 'success',
                    'n_predictions': len(rows),
                    'file': corner_file
                }
            else:
                # The file was not created at all (e.g. corner_params.json
                # missing so the script exits rc=0 without writing).
                # If league predictions exist, this is a silent failure that can
                # green --run-all without any corner predictions at
                # all — fail it, do not skip.
                pred_file = paths.product_path("predictions", BASE)
                n_pred = 0
                if os.path.exists(pred_file):
                    with open(pred_file, 'r') as f:
                        n_pred = len(list(csv.DictReader(f)))
                if n_pred > 0:
                    log("  X No corner predictions file while league "
                        "predictions exist", "ERROR")
                    return {'status': 'failed', 'error': 'no_output'}
                log("  ! No corner predictions file created", "WARN")
                return {'status': 'skip', 'reason': 'no_output'}
        except ImportError:
            log("  ! model_corners_v3 not available", "WARN")
            return {'status': 'skip', 'reason': 'module_not_found'}
        except subprocess.TimeoutExpired:
            log("  X Corner model timeout (>120s)", "ERROR")
            return {'status': 'failed', 'error': 'timeout'}
        except Exception as e:
            log(f"  X Corner scoring failed: {str(e)}", "ERROR")
            traceback.print_exc()
            return {'status': 'failed', 'error': str(e)}

    def step_integrate_odds(self) -> dict:
        """Integrate live odds from multiple sources."""
        log("\n[Step 4/6] Integrating odds...")
        results = {'sources': {}, 'games_updated': 0, 'errors': {}}

        pred_file = paths.product_path("predictions", BASE)
        if not os.path.exists(pred_file):
            log("  ! No predictions file found", "WARN")
            return {'status': 'skip', 'reason': 'no_predictions',
                    'sources': {}, 'games_updated': 0, 'errors': {}}

        fd_odds_updated = 0
        for div in TOP5:
            try:
                odds_map = load_fd_odds(div, "2627")
                if odds_map:
                    results['sources'][f'fd_{div}'] = len(odds_map)
                    fd_odds_updated += len(odds_map)
                    log(f"  OK {div}: Loaded {len(odds_map)} FD odds entries", "INFO")
            except Exception as e:
                # Per-division failures used to only log ERROR and the result
                # dict had no 'status' key at all, so the
                # run aggregation never saw them (round 7 audit).
                # An empty map is NOT an error (the known FD fixtures-file
                # gap) — only exceptions count.
                results['errors'][div] = str(e)
                log(f"  X {div}: FD odds load failed - {str(e)}", "ERROR")

        results['games_updated'] = fd_odds_updated
        self.stats['odds_loaded'] = fd_odds_updated
        if len(results['errors']) == len(TOP5):
            results['status'] = 'failed'
        elif results['errors']:
            results['status'] = 'partial'
        else:
            results['status'] = 'success'
        log(f"  OK Odds integrated from {len(results['sources'])} sources", "INFO")
        return results

    def step_validation(self) -> dict:
        """Validate pipeline outputs."""
        log("\n[Step 6/6] Running validation...")
        results = {'validations': {}, 'issues': []}

        pred_file = paths.product_path("predictions", BASE)
        if os.path.exists(pred_file):
            try:
                with open(pred_file, 'r') as f:
                    reader = csv.DictReader(f)
                    rows = list(reader)
                n_valid = sum(1 for r in rows if r.get('ph_dc') and r.get('pd_dc') and r.get('pa_dc'))
                n_blended = sum(1 for r in rows if r.get('ph_bl'))
                results['validations']['predictions'] = {
                    'total': len(rows),
                    'with_dc_probs': n_valid,
                    'with_blended_probs': n_blended,
                    'missing_probs': len(rows) - n_valid
                }
                log(f"  OK Predictions: {len(rows)} total, {n_valid} valid DC probs", "INFO")
                if n_valid < len(rows):
                    results['issues'].append(f"{len(rows) - n_valid} predictions missing DC probs")
            except Exception as e:
                log(f"  X Prediction validation failed: {str(e)}", "ERROR")
                results['issues'].append(f"Prediction validation error: {str(e)}")

        model_info = {div: ModelState(div) for div in TOP5}
        loaded_models = [div for div in TOP5 if model_info[div].load()]
        results['validations']['model_cache'] = {
            'cached': len(loaded_models),
            'total': len(TOP5),
            'teams_total': sum(len(model_info[div].get_known_teams()) for div in loaded_models)
        }
        log(f"  OK Model cache: {len(loaded_models)}/{len(TOP5)} models cached", "INFO")
        results['status'] = 'passed' if not results['issues'] else 'warnings'
        return results

    def step_ta_model(self) -> dict:
        """Build TA model markets & bets (uses scraped tipsterarea odds)."""
        log("\n[Step 12/6] Building TA model markets...")
        # Corner freshness is the corner step's own business:
        # if corner_model did not succeed on this run, the build
        # below reads the previous run's corner probabilities from
        # the file — legitimate, but it must be visible in the log, not silent.
        corner_res = getattr(self, "_run_results", {}).get("corner_model")
        if corner_res is not None and corner_res.get("status") != "success":
            log("  ! Corner predictions NOT updated on this run "
                f"(corner_model: {corner_res.get('status')}) — ta_model "
                "uses the previous run's corner file", "WARN")
        try:
            import ta_model
            rc = ta_model.build()
            if rc == 0:
                # Grade OPEN bets whose matches have finished. grade()
                # has existed for a long time but was called by no chain,
                # so bets piled up ungraded (round 7 audit).
                # Idempotent; its failure is only a warning (bookkeeping,
                # not market building).
                try:
                    ta_model.grade()
                except Exception as e:
                    log(f"  ! TA bet grading failed: {e!r}", "WARN")
                log("  OK TA model markets built", "INFO")
                return {'status': 'success'}
            log(f"  ! TA model build rc={rc}", "WARN")
            return {'status': 'failed', 'rc': rc}
        except ImportError:
            log("  ! ta_model not available", "WARN")
            return {'status': 'skip', 'reason': 'module_not_found'}
        except Exception as e:
            log(f"  X TA model build failed: {e}", "ERROR")
            return {'status': 'failed', 'error': str(e)}

    def step_predict_cups(self) -> dict:
        """Predict EFL Cup / DFB Pokal fixtures (predict_cups.main in-process).

        Reads ta/fixtures.csv + ta/odds_1x2_snapshots.csv (taking the cup
        market scrape results) and writes predictions_cups_upcoming.csv /
        predictions_corners_cups.csv. No cup fixtures in the window -> header-only
        files (not a failure), so consumers never read
        leftover rows from a past cup round.
        """
        log("\n[Step cups] Predicting cup fixtures...")
        try:
            import predict_cups
            rc = predict_cups.main()
            if not isinstance(rc, dict):
                return {'status': 'success', 'n_gol': 0, 'n_corner': 0}
            n_gol = rc.get('n_gol', 0)
            n_corner = rc.get('n_corner', 0)
            if rc.get('status') == 'failed':
                # predict_cups reports failure (cup fixtures exist
                # but zero mapped to the league model) — that status
                # used to be discarded here and the step was always 'success',
                # so the cups gate on the --run-all path could never
                # trip for this failure mode; the daily chain
                # already checked it correctly (round 8).
                log(f"  X Cup predictions FAILED: fixtures exist, "
                    f"0 mapped (n_fixtures={rc.get('n_fixtures')})",
                    "ERROR")
                return {'status': 'failed', 'n_gol': n_gol,
                        'n_corner': n_corner,
                        'n_fixtures': rc.get('n_fixtures', 0)}
            log(f"  OK Cup predictions: {n_gol} goals, {n_corner} corners", "INFO")
            return {'status': 'success', 'n_gol': n_gol, 'n_corner': n_corner}
        except ImportError:
            log("  ! predict_cups not available", "WARN")
            return {'status': 'skip', 'reason': 'module_not_found'}
        except Exception as e:
            log(f"  X Cup prediction failed: {str(e)}", "ERROR")
            traceback.print_exc()
            return {'status': 'failed', 'error': str(e)}

    def run_incremental(self, hours_back: int = 24) -> dict:
        """Run an incremental update."""
        log(f"\n{'=' * 60}", "INFO")
        log(f"Incremental run (last {hours_back}h)", "INFO")
        log(f"{'=' * 60}", "INFO")
        self.start_time = time.time()
        results = {}

        try:
            results['odds_scrape'] = self.scrape_live_odds()
            results['scoring'] = self.step_score_upcoming()
            results['ta_model'] = self.step_ta_model()
            results['status'] = 'completed'
        except Exception as e:
            results['status'] = 'failed'
            results['error'] = str(e)

        # The same honesty aggregation as run_full_pipeline,
        # including its soft-partial rule (SOFT_PARTIAL_STEPS):
        # the two aggregations used to be able to differ silently for the
        # same status (round 9 audit). The current incremental-path step
        # set contains no soft steps, so
        # this alignment does not change today's behaviour — it only
        # prevents divergence if a soft step is added here.
        failed_steps = [k for k, v in results.items()
                        if isinstance(v, dict)
                        and (v.get('status') == 'failed'
                             or (v.get('status') == 'partial'
                                 and k not in SOFT_PARTIAL_STEPS))]
        partial_steps = [k for k, v in results.items()
                         if isinstance(v, dict)
                         and v.get('status') == 'partial'
                         and k in SOFT_PARTIAL_STEPS]
        if partial_steps:
            results['partial_steps'] = partial_steps
        if failed_steps:
            results['failed_steps'] = failed_steps
            if results.get('status') == 'completed':
                results['status'] = 'failed'
            log(f"Incremental run finished with FAILED steps: "
                f"{failed_steps}", "ERROR")

        runtime = time.time() - self.start_time
        log(f"\nIncremental run completed in {runtime:.1f}s", "INFO")
        return results

    def scrape_live_odds(self) -> dict:
        """Scrape live odds from tipsterarea (freshness-aware).

        Date pages are fetched once for all dates. Market pages only
        for matches in predictions_upcoming.csv (matched via div+date+home+away),
        with an automatic freshness check (1.5 hours) — only fetch what is needed.
        """
        try:
            from ta_scrape import sync_dates, matched_ids
            today = date.today()
            days = [today + timedelta(days=k) for k in range(-1, 8)]

            # Phase 1: fetch date pages (snapshots + results)
            result = sync_dates(days, with_markets=False, verbose=False)

            # Phase 2: market pages — model-paired matches first
            # (the freshness check in sync_dates makes it refetch only if >1.5 hours).
            # First run (empty model_markets) -> fetch all matches in the window.
            market_ids = matched_ids()
            # Include cup fixtures (EFL Cup / DFB Pokal) so market odds
            # (DC/O-U/BTTS/corner) are available for cup matches.
            market_ids = list(market_ids) + _cup_fixture_ids(days)
            result_m = sync_dates(days, with_markets=True,
                                  market_ids=market_ids or None, verbose=False)
            result["markets_snapshots"] = result_m.get("snapshots", 0)

            log(f"  OK Scraped {result.get('games', 0)} games "
                f"({days[0]}..{days[-1]}), {result.get('snapshots', 0)} snapshots, "
                f"{result.get('results', 0)} results"
                + (f", markets for {len(market_ids)} model matches" if market_ids else ""), "INFO")
            return {'status': 'success', 'scraped': result}
        except ImportError:
            log("  ! ta_scrape not available", "WARN")
            return {'status': 'skip', 'reason': 'module_not_found'}
        except Exception as e:
            log(f"  X Scrape failed: {str(e)}", "ERROR")
            return {'status': 'failed', 'error': str(e)}

    def get_pipeline_status(self) -> dict:
        """Get current status of all pipeline components."""
        status = {
            'timestamp': datetime.now().isoformat(),
            'data': {},
            'models': {},
            'predictions': {},
            'cache': {}
        }

        total_matches = len(self.loader.cache.matches)
        divisions = list(self.loader.cache.by_div.keys())
        dates = [m['date'] for m in self.loader.cache.matches if m.get('date')]

        status['data'] = {
            'total_matches': total_matches,
            'divisions': divisions,
            'date_range': {
                'start': min(dates).isoformat() if dates else None,
                'end': max(dates).isoformat() if dates else None
            } if dates else {},
            'cache_exists': True
        }

        for div in TOP5:
            state = ModelState(div)
            if state.load():
                status['models'][div] = {
                    'initialized': True,
                    'last_fit': state.last_fit_date.isoformat() if state.last_fit_date else None,
                    'n_teams': len(state.get_known_teams()),
                    'n_matches_trained': state.n_matches_trained,
                    'is_stale': state.is_stale(datetime.now().date())
                }
            else:
                status['models'][div] = {'initialized': False}

        pred_file = paths.product_path("predictions", BASE)
        status['predictions'] = {
            'exists': os.path.exists(pred_file),
            'size_kb': round(os.path.getsize(pred_file) / 1024, 2) if os.path.exists(pred_file) else 0
        }

        status['cache'] = self._get_cache_info()
        return status

    def _get_cache_info(self) -> dict:
        """Get cache directory info."""
        cache_dirs = ['.cache', '.cache/models', '.cache/predictions', '.cache/tmp']
        info = {}
        for d in cache_dirs:
            path = os.path.join(BASE, d)
            if os.path.exists(path):
                size = sum(os.path.getsize(os.path.join(dirpath, f))
                          for dirpath, _, filenames in os.walk(path) for f in filenames)
                info[d] = {'exists': True, 'size_mb': round(size / (1024*1024), 2)}
            else:
                info[d] = {'exists': False}
        return info



def full_main(argv):
    """Full-run CLI entry point.

    --run-all is the weekly refit; the other flags keep their
    original meanings and exit codes.
    """
    import argparse
    parser = argparse.ArgumentParser(
        description='Football prediction full run (weekly refit)')
    parser.add_argument('--run-all', action='store_true', help='Run full pipeline')
    parser.add_argument('--predict-only', action='store_true', help='Run only scoring step')
    parser.add_argument('--update-data', action='store_true', help='Update data and cache')
    parser.add_argument('--incremental', action='store_true', help='Run incremental update')
    parser.add_argument('--status', action='store_true', help='Check pipeline status')
    parser.add_argument('--dry-run', action='store_true', help='Validate without executing')
    parser.add_argument('--verbose', '-v', action='store_true', default=True)
    args = parser.parse_args(argv)

    orchestrator = PipelineOrchestrator(verbose=args.verbose)

    if args.status:
        status = orchestrator.get_pipeline_status()
        print(json.dumps(status, indent=2, default=str))
        return

    if args.dry_run:
        log("Dry run mode - validating configuration", "INFO")
        status = orchestrator.get_pipeline_status()
        print(json.dumps({
            'data_available': status['data']['total_matches'] > 0,
            'models_cached': len([m for m in status['models'].values()
                                 if m.get('initialized', False)]) > 0,
            'cache_ok': status['cache'].get('.cache', {}).get('exists', False)
        }, indent=2))
        return

    if args.predict_only:
        results = orchestrator.step_score_upcoming()
        print(json.dumps(results, indent=2, default=str))
        if results.get('status') in ('failed', 'partial'):
            sys.exit(1)
        return

    if args.update_data:
        check = orchestrator.step_check_data()
        results = dict(check)
        fit = orchestrator.step_fit_models()
        results.update(fit)
        print(json.dumps(results, indent=2, default=str))
        if check.get('status') == 'failed' or \
                fit.get('status') == 'failed':
            sys.exit(1)
        return

    if args.incremental:
        results = orchestrator.run_incremental()
        print(json.dumps(results, indent=2, default=str))
        sys.exit(1 if results.get('status') == 'failed' else 0)

    # --run-all, and the default when no other flag is given.
    results = orchestrator.run_full_pipeline()
    print(json.dumps(results, indent=2, default=str))
    sys.exit(1 if results.get('status') == 'failed' else 0)

def main(argv=None):
    """No arguments: daily chain. Any argument: a full-run flag.
    argv=None means daily, never the process arguments, so
    importers calling main() cannot trigger a refit."""
    if argv:
        return full_main(argv)
    return run_daily()


def _run_daily_script():
    """Daily chain as a script: tee stdout to logs/shadow-<date>.log."""
    _real_stdout = sys.stdout
    _logf = None
    try:
        _logs = os.path.join(BASE, "logs")
        os.makedirs(_logs, exist_ok=True)
        _logf = open(os.path.join(
            _logs, f"shadow-{_today().isoformat()}.log"),
            "a", encoding="utf-8")
        sys.stdout = _Tee(_real_stdout, _logf)
    except Exception:
        pass
    try:
        run_daily()
    finally:
        sys.stdout = _real_stdout
        if _logf is not None:
            _logf.close()


if __name__ == "__main__":
    if sys.argv[1:]:
        main(sys.argv[1:])
    else:
        _run_daily_script()
