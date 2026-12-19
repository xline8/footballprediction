#!/usr/bin/env python3
"""pipeline_orchestrator.py - Orchestrator for the football prediction pipeline."""

import csv
import glob
import os
import shutil
import sys
import json
import time
import traceback
from datetime import datetime, date, timedelta, timezone
from collections import defaultdict

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import paths
from football_etl import (
    get_config, load_fd_odds, TOP5
)
from data_loader import get_loader
from model_state import ModelState, save_model_state

CUP_LEAGUES = ("England - EFL Cup", "Germany - Cup Germany")

XG_SLUGS = ("EPL", "La_liga", "Bundesliga", "Serie_A", "Ligue_1")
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
        import csv
        fpath = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "ta", "fixtures.csv")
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
            tmp = os.path.join(BASE_DIR, "last_full_pipeline.json.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(rec, f)
            os.replace(tmp, os.path.join(BASE_DIR, "last_full_pipeline.json"))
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
        required_files = ['all_matches_clean.csv', 'all_matches.csv']
        for f in required_files:
            path = os.path.join(BASE_DIR, f)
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
        match_age = age_days(os.path.join(BASE_DIR, "all_matches_clean.csv"))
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
        xg_out = os.path.join(paths.XGRAW, "xg_matches.csv")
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
            import subprocess
            started = time.time()
            result = subprocess.run(
                [sys.executable, os.path.join(BASE_DIR, "model_corners_v3.py"), "--predict"],
                capture_output=True, text=True, timeout=120
            )
            if result.returncode != 0:
                log(f"  X Corner model rc={result.returncode}", "ERROR")
                return {'status': 'failed', 'error': f'rc={result.returncode}',
                        'stderr': (result.stderr or '')[-300:]}

            corner_file = os.path.join(BASE_DIR, "predictions_corners_upcoming.csv")
            if os.path.exists(corner_file):
                if os.path.getmtime(corner_file) < started - 5:
                    log("  X Corner predictions file is stale "
                        "(not rewritten by this run)", "ERROR")
                    return {'status': 'failed', 'error': 'stale_output'}
                import csv
                with open(corner_file, 'r') as f:
                    rows = list(csv.DictReader(f))
                if not rows:
                    # A fresh but EMPTY file even though league predictions exist =
                    # a silent failure (it passed as success in the old version).
                    pred_file = os.path.join(
                        BASE_DIR, "predictions_upcoming.csv")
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
                pred_file = os.path.join(
                    BASE_DIR, "predictions_upcoming.csv")
                n_pred = 0
                if os.path.exists(pred_file):
                    import csv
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

        pred_file = os.path.join(BASE_DIR, "predictions_upcoming.csv")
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

        pred_file = os.path.join(BASE_DIR, "predictions_upcoming.csv")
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
        loaded_models = [div for div in TOP5 if state_load(model_info[div])]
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

        pred_file = os.path.join(BASE_DIR, "predictions_upcoming.csv")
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
            path = os.path.join(BASE_DIR, d)
            if os.path.exists(path):
                size = sum(os.path.getsize(os.path.join(dirpath, f))
                          for dirpath, _, filenames in os.walk(path) for f in filenames)
                info[d] = {'exists': True, 'size_mb': round(size / (1024*1024), 2)}
            else:
                info[d] = {'exists': False}
        return info


def state_load(state: ModelState) -> bool:
    """Helper to load state."""
    return state.load()


def main():
    """Main CLI entry point."""
    import argparse
    parser = argparse.ArgumentParser(description='Football prediction pipeline orchestrator')
    parser.add_argument('--run-all', action='store_true', help='Run full pipeline')
    parser.add_argument('--predict-only', action='store_true', help='Run only scoring step')
    parser.add_argument('--update-data', action='store_true', help='Update data and cache')
    parser.add_argument('--incremental', action='store_true', help='Run incremental update')
    parser.add_argument('--status', action='store_true', help='Check pipeline status')
    parser.add_argument('--dry-run', action='store_true', help='Validate without executing')
    parser.add_argument('--verbose', '-v', action='store_true', default=True)
    args = parser.parse_args()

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

    if args.run_all:
        results = orchestrator.run_full_pipeline()
        print(json.dumps(results, indent=2, default=str))
        sys.exit(1 if results.get('status') == 'failed' else 0)

    # Default: run all
    results = orchestrator.run_full_pipeline()
    print(json.dumps(results, indent=2, default=str))
    sys.exit(1 if results.get('status') == 'failed' else 0)


if __name__ == "__main__":
    main()
