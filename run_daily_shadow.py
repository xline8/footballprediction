#!/usr/bin/env python3
"""run_daily_shadow.py — daily prediction orchestrator.

Flow: refresh fixtures, generate league/cup/statistical-market
predictions, sync results, archive prediction snapshots, and grade
past predictions for calibration. Prediction only: no betting
recommendations are produced.

Used by pipeline_orchestrator.py or standalone (cron).
"""

import csv
import json
import os
import sys
import subprocess
import time
from datetime import datetime, timedelta, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)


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
PRODUCT_FILES = {
    "predictions": "predictions_upcoming.csv",
    "corners": "predictions_corners_upcoming.csv",
    "sot": "predictions_sot_upcoming.csv",
    "sot_halves": "predictions_sot_halves_upcoming.csv",
    "cards": "predictions_cards_upcoming.csv",
    "corners_1h": "predictions_corners_1h_upcoming.csv",
    "corner_halves": "predictions_corners_halves_upcoming.csv",
    "goals_halves": "predictions_goals_halves_upcoming.csv",
    "ta_sync": "ta/results.csv",
    "ta_model": "ta/model_markets.csv",
}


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
    logs = os.path.join(BASE, "logs")
    os.makedirs(logs, exist_ok=True)
    for filename in ("run_manifest.json",
                     f"run_manifest_{_today().isoformat()}.json"):
        path = os.path.join(logs, filename)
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
        logs = os.path.join(BASE, "logs")
        os.makedirs(logs, exist_ok=True)
        path = os.path.join(logs,
                            f"run_status_{_today().isoformat()}.json")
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
ARCHIVE_FILES = ["predictions_upcoming.csv",
                 "predictions_corners_upcoming.csv",
                 "predictions_cups_upcoming.csv",
                 "predictions_corners_cups.csv",
                 "predictions_sot_upcoming.csv",
                 "predictions_cards_upcoming.csv",
                 "predictions_corners_1h_upcoming.csv"]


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


def main():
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
            if _nrows("predictions_upcoming.csv") > 0 and \
                    _nrows("predictions_corners_upcoming.csv") == 0:
                failed = True
                _ok = False
                print("[3/15] FAILED corner predictions: empty corner "
                      "file even though league predictions exist")
            else:
                # Freshness: the script can exit rc=0 WITHOUT writing
                # (corner_params.json missing / no fixtures) so a
                # stale file keeps passing. A mirror of the orchestrator check.
                _cf = os.path.join(BASE, "predictions_corners_upcoming.csv")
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
            _sf = os.path.join(BASE, "predictions_sot_upcoming.csv")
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
            _shf = os.path.join(BASE, "predictions_sot_halves_upcoming.csv")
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
            _kf = os.path.join(BASE, "predictions_cards_upcoming.csv")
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
            _hf = os.path.join(BASE, "predictions_corners_1h_upcoming.csv")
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
            _chf = os.path.join(BASE, "predictions_corners_halves_upcoming.csv")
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
            _ghf = os.path.join(BASE, "predictions_goals_halves_upcoming.csv")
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


if __name__ == "__main__":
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
        main()
    finally:
        sys.stdout = _real_stdout
        if _logf is not None:
            _logf.close()
