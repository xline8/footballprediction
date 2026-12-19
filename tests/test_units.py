"""Unit tests for the project's core math.

These tests are data-free on purpose: they exercise pure functions with
fixed inputs, so they run in CI on a fresh checkout where the generated
data files (gitignored) do not exist. The data-dependent smoke tests stay
in test_core.py and run in the full local environment.

Run with pytest (`python -m pytest tests/ -q`) or directly
(`python tests/test_units.py`).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from grade_new_markets import settle_ou
from model_v2 import DC
from predict_cups import p_adv
from ta_model import fair_odds

TOL = 1e-6


# ------------------------------------------------------------ de-vig (Shin)


# ------------------------------------------------------------ Dixon-Coles

def test_dc_probs_sum_to_one():
    pr = DC().probs(2.0, 1.0)
    assert abs(pr["ph"] + pr["pd"] + pr["pa"] - 1.0) < 1e-9
    for k in ("ph", "pd", "pa", "over", "over15", "over35", "btts"):
        assert 0.0 <= pr[k] <= 1.0


def test_dc_probs_golden_and_monotone():
    pr = DC().probs(2.0, 1.0)
    assert abs(pr["ph"] - 0.5987) < 1e-3
    assert abs(pr["over"] - 0.5768) < 1e-3
    stronger = DC().probs(2.6, 1.0)
    assert stronger["ph"] > pr["ph"]


# ------------------------------------------------------------ p_adv (cups)

def test_p_adv_golden_bayern_like():
    # Verified against the live system on 2026-10-29 (Bayern-like tie).
    pr = DC().probs(2.29, 0.747)
    adv_h, adv_a = p_adv(pr["ph"], pr["pd"], pr["pa"], 2.29, 0.747)
    assert abs(adv_h - 0.87044) < 1e-4
    assert abs(adv_h + adv_a - 1.0) < 1e-9


def test_p_adv_invariants():
    pr = DC().probs(1.4, 1.1)
    adv_h, adv_a = p_adv(pr["ph"], pr["pd"], pr["pa"], 1.4, 1.1)
    assert abs(adv_h + adv_a - 1.0) < 1e-9
    # Advancing can only be at least as likely as winning in 90 minutes,
    # and never more likely than not losing in 90 minutes.
    assert adv_h >= pr["ph"] - 1e-12
    assert adv_h <= 1.0 - pr["pa"] + 1e-9
    assert adv_a >= pr["pa"] - 1e-12


def test_p_adv_symmetric_tie_is_fifty_fifty():
    adv_h, adv_a = p_adv(0.4, 0.2, 0.4, 1.3, 1.3)
    assert abs(adv_h - 0.5) < 1e-9
    assert abs(adv_a - 0.5) < 1e-9


# ------------------------------------------------------------ ta fair odds

def test_fair_odds_with_push():
    # (1 - p_push) / p_win; a push refunds the stake.
    assert abs(fair_odds(0.6, 0.1) - 1.5) < 1e-12
    assert fair_odds(0.0, 0.5) == 999.0


# ------------------------------------------------- prediction grading


def test_settle_ou_with_push_on_round_line():
    assert settle_ou(3, 2.5, "Over") == "hit"
    assert settle_ou(3, 2.5, "Under") == "lose"
    assert settle_ou(2, 2.5, "Under") == "hit"
    # whole line: total == line -> push (both sides)
    assert settle_ou(3, 3.0, "Over") == "push"
    assert settle_ou(3, 3.0, "Under") == "push"
    assert settle_ou(4, 3.0, "Over") == "hit"


# ------------------------------------------------- round 7 audit

def test_cur_season_label_is_month_aware():
    from datetime import date as _date

    from run_daily_shadow import PipelineOrchestrator
    f = PipelineOrchestrator._cur_season_label
    assert f(_date(2026, 10, 30)) == "2026/27"
    assert f(_date(2027, 1, 15)) == "2026/27"   # old version: "2027/28"
    assert f(_date(2027, 6, 30)) == "2026/27"
    assert f(_date(2027, 7, 1)) == "2027/28"


def test_clean_stats_counts_per_division():
    import tempfile

    from run_daily_shadow import PipelineOrchestrator
    rows = [
        "Div,Season,Date,HomeTeam,AwayTeam",
        "E0,2026/27,2026-10-01,A,B",
        "E0,2026/27,2026-10-02,C,D",
        "D1,2025/26,2025-09-01,E,F",
    ]
    with tempfile.NamedTemporaryFile(
            "w", suffix=".csv", delete=False) as fh:
        fh.write("\n".join(rows) + "\n")
        path = fh.name
    st = PipelineOrchestrator._clean_stats(path)
    assert st["total"] == 3 and st["max_date"] == "2026-10-02"
    assert st["div_counts"] == {"E0": 2, "D1": 1}


def _stub_orchestrator(statuses):
    from collections import defaultdict

    import run_daily_shadow as rds
    orch = rds.PipelineOrchestrator.__new__(rds.PipelineOrchestrator)
    orch.stats = defaultdict(int)
    orch.verbose = False
    names = ["step_refresh_training_data", "step_check_data",
             "step_build_xg", "step_fit_models", "step_score_upcoming",
             "step_score_corners", "step_integrate_odds",
             "scrape_live_odds", "step_ta_model", "step_predict_cups",
             "step_validation"]
    for nm in names:
        st = statuses.get(nm, {"status": "success"})
        setattr(orch, nm, (lambda st: lambda: dict(st))(st))
    return orch, rds


def test_pipeline_gates_dependents_on_failed_refresh():
    import tempfile

    orch, rds = _stub_orchestrator(
        {"step_refresh_training_data": {"status": "failed"}})
    with tempfile.TemporaryDirectory() as td:
        old = rds.BASE
        rds.BASE = td
        try:
            res = orch.run_full_pipeline()
        finally:
            rds.BASE = old
        with open(os.path.join(td, "last_full_pipeline.json"),
                  encoding="utf-8") as f:
            import json
            rec = json.load(f)
    assert res["status"] == "failed"
    assert res["xg"]["status"] == "skipped"
    assert res["scoring"]["status"] == "skipped"
    assert res["ta_model"]["status"] == "success"  # TA is independent
    assert rec["status"] == "failed" and rec["failed_steps"] == ["refresh"]


def test_pipeline_gates_scoring_on_partial_xg_only():
    orch, rds = _stub_orchestrator(
        {"step_build_xg": {"status": "partial"}})
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        old = rds.BASE
        rds.BASE = td
        try:
            res = orch.run_full_pipeline()
        finally:
            rds.BASE = old
    assert res["scoring"]["status"] == "skipped"
    assert res["model"]["status"] == "success"       # fitting does not need the xg step
    # The corner model does NOT consume league scoring output — its inputs are
    # refresh products (match history, fixtures, fitted params) — so it
    # keeps running when the scoring chain is blocked by partial xG. (PR #38
    # briefly hung it on scoring based on a wrong premise;
    # the round 17 audit restored it.)
    assert res["corner_model"]["status"] == "success"
    assert res["status"] == "failed"                  # partial = failed


def test_pipeline_soft_partial_model_and_odds():
    import json
    import tempfile

    orch, rds = _stub_orchestrator(
        {"step_fit_models": {"status": "partial"},
         "step_integrate_odds": {"status": "partial"}})
    with tempfile.TemporaryDirectory() as td:
        old = rds.BASE
        rds.BASE = td
        try:
            res = orch.run_full_pipeline()
        finally:
            rds.BASE = old
        with open(os.path.join(td, "last_full_pipeline.json"),
                  encoding="utf-8") as f:
            rec = json.load(f)
    # Soft partial: scoring keeps running, the run does not fail,
    # but its partial is recorded in the result and in the status file.
    assert res["scoring"]["status"] == "success"
    assert res["status"] == "completed"
    assert sorted(res["partial_steps"]) == ["model", "odds"]
    assert rec["failed_steps"] == []
    assert sorted(rec["partial_steps"]) == ["model", "odds"]


def test_pipeline_exception_step_is_named():
    import json
    import tempfile

    orch, rds = _stub_orchestrator({})

    def boom():
        raise RuntimeError("data missing")

    orch.step_check_data = boom
    with tempfile.TemporaryDirectory() as td:
        old = rds.BASE
        rds.BASE = td
        try:
            res = orch.run_full_pipeline()
        finally:
            rds.BASE = old
        with open(os.path.join(td, "last_full_pipeline.json"),
                  encoding="utf-8") as f:
            rec = json.load(f)
    assert res["status"] == "failed"
    assert res["error_step"] == "data"
    assert rec["failed_steps"] == ["data"]
    assert rec["error_step"] == "data" and "data missing" in rec["error"]


def test_cups_step_honors_inner_failed_status():
    import types

    import run_daily_shadow as rds

    fake = types.ModuleType("predict_cups")
    fake.main = lambda: {"status": "failed", "n_gol": 0, "n_corner": 0,
                         "n_fixtures": 3}
    old = sys.modules.get("predict_cups")
    sys.modules["predict_cups"] = fake
    try:
        orch = rds.PipelineOrchestrator.__new__(rds.PipelineOrchestrator)
        r = orch.step_predict_cups()
        assert r["status"] == "failed" and r["n_fixtures"] == 3
        fake.main = lambda: {"status": "success", "n_gol": 2,
                             "n_corner": 2, "n_fixtures": 1}
        r = orch.step_predict_cups()
        assert r["status"] == "success" and r["n_gol"] == 2
    finally:
        if old is None:
            sys.modules.pop("predict_cups", None)
        else:
            sys.modules["predict_cups"] = old


def test_download_out_is_paths_raw_dir():
    import download
    import paths

    assert download.OUT == paths.RAW_DIR


def _refresh_env(td):
    """Point paths at tmp + stub the refresh modules; return
    (orchestrator, restore). For step_refresh_training_data tests
    without touching real data."""
    import types

    import run_daily_shadow as rds
    import paths

    raw_dir = os.path.join(td, "raw")
    xg_dir = os.path.join(td, "xg_raw")
    os.makedirs(raw_dir)
    os.makedirs(xg_dir)
    saved = {k: getattr(paths, k)
             for k in ("DATA_CLEAN", "DATA_RAW", "RAW_DIR", "XGRAW")}
    paths.RAW_DIR = raw_dir
    paths.XGRAW = xg_dir
    paths.DATA_RAW = os.path.join(td, "all_matches.csv")
    paths.DATA_CLEAN = os.path.join(td, "all_matches_clean.csv")

    stubs = {}
    for name in ("download", "prepare", "clean", "refresh_fixtures"):
        stubs[name] = sys.modules.get(name)
    dl = types.ModuleType("download")
    dl.download = lambda seasons, force: {"ok": 21, "total": 21}
    pp = types.ModuleType("prepare")
    pp.prepare = lambda: {}
    cc = types.ModuleType("clean")
    cc.clean = lambda: {}
    rf = types.ModuleType("refresh_fixtures")
    rf.fetch = lambda slug: [1, 2, 3]
    rf.fetch_season = lambda slug, out_src=None: [1, 2, 3]
    sys.modules.update({"download": dl, "prepare": pp, "clean": cc,
                        "refresh_fixtures": rf})

    orch = rds.PipelineOrchestrator.__new__(rds.PipelineOrchestrator)

    def restore():
        for k, v in saved.items():
            setattr(paths, k, v)
        for name, mod in stubs.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod

    return orch, paths, restore


def test_refresh_rollback_keeps_raw_files_when_stats_fail():
    # A failure BEFORE the backup phase finishes (here _clean_stats
    # raises because the clean-file path is a directory) must not
    # make rollback delete existing raw files: the `existed` record
    # is now filled in completely before the try (round 9 audit).
    import tempfile
    import types

    with tempfile.TemporaryDirectory() as td:
        orch, paths, restore = _refresh_env(td)
        try:
            os.makedirs(paths.DATA_CLEAN)  # directory -> stats raise
            raws = {}
            for nm in ("E0_2627.csv", "D1_2627.csv"):
                p = os.path.join(paths.RAW_DIR, nm)
                with open(p, "w", encoding="utf-8") as f:
                    f.write(f"RAW-{nm}")
                raws[p] = f"RAW-{nm}"
            r = orch.step_refresh_training_data()
            assert r["status"] == "failed"
            for p, content in raws.items():
                assert os.path.exists(p), f"{p} deleted by rollback"
                with open(p, encoding="utf-8") as f:
                    assert f.read() == content
        finally:
            restore()


def test_refresh_post_commit_failure_is_a_step_result():
    # reload_data raises AFTER the data is committed: the step must
    # return failed with committed=True, not throw the
    # exception out of the step (round 9 audit).
    import tempfile
    import types

    hdr = "Date,Div,Season\n"
    before = hdr + "2026-08-01,E0,2026/27\n"
    grown = before + "2026-08-02,E0,2026/27\n"
    with tempfile.TemporaryDirectory() as td:
        orch, paths, restore = _refresh_env(td)
        try:
            with open(paths.DATA_CLEAN, "w", encoding="utf-8") as f:
                f.write(before)
            with open(paths.DATA_RAW, "w", encoding="utf-8") as f:
                f.write("ALL-OLD")
            for nm in ("E0_2627.csv",):
                with open(os.path.join(paths.RAW_DIR, nm), "w",
                          encoding="utf-8") as f:
                    f.write("RAW-OLD")
            import run_daily_shadow as rds
            for slug in rds.XG_SLUGS:
                with open(os.path.join(paths.XGRAW, f"{slug}_2026.json"),
                          "w", encoding="utf-8") as f:
                    f.write("[1, 2]")

            def _clean():
                with open(paths.DATA_CLEAN, "w", encoding="utf-8") as f:
                    f.write(grown)
                return {}

            sys.modules["clean"].clean = _clean

            def boom():
                raise RuntimeError("broken loader")

            orch.loader = types.SimpleNamespace(reload_data=boom)
            r = orch.step_refresh_training_data()
            assert r["status"] == "failed" and r["committed"] is True
            with open(paths.DATA_CLEAN, encoding="utf-8") as f:
                assert f.read() == grown  # the data really is committed
        finally:
            restore()


def test_fit_models_rollup_zero_divisions_fails():
    import types
    from collections import defaultdict

    import run_daily_shadow as rds

    class FakeState:
        def __init__(self, div):
            pass

        def load(self):
            return True

    old_state = rds.ModelState
    rds.ModelState = FakeState
    try:
        orch = rds.PipelineOrchestrator.__new__(rds.PipelineOrchestrator)
        orch.loader = types.SimpleNamespace(
            get_matches_by_div=lambda div: [])
        orch.stats = defaultdict(int)
        r = orch.step_fit_models()
        assert r["status"] == "failed"
    finally:
        rds.ModelState = old_state


def test_load_fixtures_drops_results_and_started_matches():
    # The league loader may only load prematch fixtures (GPT audit
    # 2026-10-31, A): finished matches (isResult) and matches whose UTC
    # kickoff has already been reached on the same date must drop out.
    import json
    import tempfile
    from datetime import datetime, timedelta, timezone

    import football_etl

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    fmt = "%Y-%m-%d %H:%M:%S"

    def item(dt, is_result, hid):
        return {"id": hid, "datetime": dt.strftime(fmt),
                "isResult": is_result,
                "h": {"title": "Arsenal"}, "a": {"title": "Chelsea"}}

    items = [
        item(now + timedelta(days=2), False, 1),   # future: passes
        item(now + timedelta(days=2), True, 2),    # already finished: drops out
        item(now - timedelta(hours=1), False, 3),  # kickoff passed: drops out
        item(now - timedelta(days=1), False, 4),   # yesterday: drops out
    ]
    with tempfile.TemporaryDirectory() as td:
        with open(os.path.join(td, "EPL_2026_fixtures.json"), "w",
                  encoding="utf-8") as f:
            json.dump(items, f)
        with open(os.path.join(td, "map_full.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"E0|Arsenal": "Arsenal", "E0|Chelsea": "Chelsea"}, f)
        old = football_etl.XGRAW
        football_etl.XGRAW = td
        try:
            fx = football_etl.load_fixtures("2026")
        finally:
            football_etl.XGRAW = old
    assert [x["uid"] for x in fx] == [1], fx


def test_model_state_data_fingerprint_gate():
    # A state fitted on data that later changed (score /
    # xG corrections) must be considered stale via the fingerprint (GPT audit, C).
    import tempfile

    import model_state

    with tempfile.TemporaryDirectory() as td:
        old = model_state.CACHE_DIR
        model_state.CACHE_DIR = td
        try:
            st = model_state.ModelState("E0")
            st._initialized = True
            for _t in ("Arsenal", "Chelsea"):
                st.attack[_t] = 1.0
                st.defense[_t] = 1.0
            st.data_fp = model_state.current_data_fingerprint()
            assert st.data_stale() is False
            assert st.needs_fit([("Arsenal", "Chelsea")], None) is False
            st.data_fp = "old-fingerprint"
            assert st.data_stale() is True
            assert st.needs_fit([("Arsenal", "Chelsea")], None) is True
            # save/load roundtrip preserves the fingerprint stamp
            st.data_fp = model_state.current_data_fingerprint()
            st.updated_at = "2026-10-31T00:00:00"
            st.save()
            st2 = model_state.ModelState("E0")
            assert st2.load() is True
            assert st2.data_fp == st.data_fp
        finally:
            model_state.CACHE_DIR = old


def test_refresh_clean_violations_block_commit():
    # clean() violations are a pre-commit gate (GPT audit, D):
    # defective data -> the step fails and the old clean file is restored,
    # not committed.
    import tempfile

    hdr = "Date,Div,Season\n"
    before = hdr + "2026-08-01,E0,2026/27\n"
    grown = before + "2026-08-02,E0,2026/27\n"
    with tempfile.TemporaryDirectory() as td:
        orch, paths, restore = _refresh_env(td)
        try:
            with open(paths.DATA_CLEAN, "w", encoding="utf-8") as f:
                f.write(before)
            with open(paths.DATA_RAW, "w", encoding="utf-8") as f:
                f.write("ALL-OLD")
            with open(os.path.join(paths.RAW_DIR, "E0_2627.csv"), "w",
                      encoding="utf-8") as f:
                f.write("RAW-OLD")
            import run_daily_shadow as rds
            for slug in rds.XG_SLUGS:
                with open(os.path.join(paths.XGRAW, f"{slug}_2026.json"),
                          "w", encoding="utf-8") as f:
                    f.write("[1, 2]")

            def _clean():
                with open(paths.DATA_CLEAN, "w", encoding="utf-8") as f:
                    f.write(grown)
                return {"rows": 2, "violations": 2}

            sys.modules["clean"].clean = _clean
            r = orch.step_refresh_training_data()
            assert r["status"] == "failed", r
            assert not r.get("committed"), r
            with open(paths.DATA_CLEAN, encoding="utf-8") as f:
                assert f.read() == before  # rollback, not commit
        finally:
            restore()


def test_ta_parse_keeps_raw_status():
    # The raw AET/PEN status is preserved even though the canonical status stays FT
    # (GPT audit, E) — evidence for later 90-minute settlement audits.
    import ta_scrape

    html = ('<span class="league-name"><span>England - EFL Cup</span>'
            '<a class="game" href="/match/alpha-beta-123456">'
            '<span class="time notime started">20:00</span>'
            '<span class="status play">AET</span>'
            '<span class="teams">'
            '<span class="home"><span>Alpha</span></span>'
            '<span class="score scsm play">2 - 1</span>'
            '<span class="away"><span>Beta</span></span>'
            '</span>'
            '<span class="odds"><span class="o1">2.10</span>'
            '<span class="oX">3.20</span><span class="o2">3.40</span></span>'
            '</a>')
    games = ta_scrape.parse_date_page(html, "2026-10-28")
    assert len(games) == 1, games
    assert games[0]["status"] == "FT"
    assert games[0]["status_raw"] == "AET"
    assert (games[0]["score_h"], games[0]["score_a"]) == ("2", "1")


def test_shadow_fixture_age_thresholds():
    # Fixture age is judged by the stalest league file (GPT audit, G).
    import tempfile
    import time as _time

    import run_daily_shadow as rds

    with tempfile.TemporaryDirectory() as td:
        xg = os.path.join(td, "xg_raw")
        os.makedirs(xg)
        for slug in rds.FIXTURE_SLUGS:
            p = os.path.join(xg, f"{slug}_2026_fixtures.json")
            with open(p, "w", encoding="utf-8") as f:
                f.write("[]")
        old = rds.BASE
        rds.BASE = td
        try:
            assert rds._fixtures_age_h() < 0.1
            stale = os.path.join(xg, "EPL_2026_fixtures.json")
            old_t = _time.time() - 72 * 3600
            os.utime(stale, (old_t, old_t))
            assert rds._fixtures_age_h() > 71
            os.remove(os.path.join(xg, "Ligue_1_2026_fixtures.json"))
            assert rds._fixtures_age_h() == float("inf")
        finally:
            rds.BASE = old


def test_fingerprint_paths_point_at_consumed_files():
    # A12-1: the PR #32 fingerprint stamp pointed at xg_matches.csv in the project
    # root — a file the fit never reads — so the xG component was
    # permanently "absent". This test locks the paths to the locations actually
    # consumed: goals in the root, xG in the XGRAW folder (the same
    # location features.py reads).
    import model_state
    from paths import BASE as _BASE, XGRAW as _XGRAW

    by_label = dict(model_state._FP_FILES)
    assert by_label["all_matches_clean.csv"] == os.path.join(
        _BASE, "all_matches_clean.csv")
    assert by_label["xg_matches.csv"] == os.path.join(
        _XGRAW, "xg_matches.csv")
    # If the real xG file exists on this machine, its component must not be
    # "absent" — that is exactly the failure that slipped through in PR #32.
    if os.path.exists(by_label["xg_matches.csv"]):
        fp = model_state.current_data_fingerprint()
        assert "xg_matches.csv:absent" not in fp, fp


def test_fingerprint_flips_on_xg_only_change():
    # An xG-only revision (without goal changes) must invalidate the cache:
    # the fingerprint changes and data_stale() fires.
    import tempfile

    import model_state

    with tempfile.TemporaryDirectory() as td:
        goals = os.path.join(td, "all_matches_clean.csv")
        xg = os.path.join(td, "xg_matches.csv")
        with open(goals, "w", encoding="utf-8") as f:
            f.write("date,home\n2026-01-01,A\n")
        with open(xg, "w", encoding="utf-8") as f:
            f.write("key,xg\nm1,1.20\n")
        old_files, old_memo = model_state._FP_FILES, model_state._fp_memo
        model_state._FP_FILES = (
            ("all_matches_clean.csv", goals), ("xg_matches.csv", xg))
        model_state._fp_memo = {}
        try:
            fp1 = model_state.current_data_fingerprint()
            st = model_state.ModelState("E0")
            st.data_fp = fp1
            assert not st.data_stale()
            with open(xg, "w", encoding="utf-8") as f:
                f.write("key,xg\nm1,1.85\n")
            fp2 = model_state.current_data_fingerprint()
            assert fp2 != fp1
            assert st.data_stale()
        finally:
            model_state._FP_FILES, model_state._fp_memo = old_files, old_memo


def test_calibrate_falls_back_when_worse_than_raw():
    # B12-1: a strong-favourite match (Barcelona vs Alaves, round 12 audit
    # numbers). The raw matrix at the DC lambdas already matches the target within
    # 0,003; the old calibration ended at total goals 7,81 and BTS Yes
    # 0,8968. The guard must use the raw matrix and flag it.
    import ta_model as tm

    m, fell_back = tm.calibrate(2.957, 0.851, 0.7952, 0.1303, 0.0745)
    assert fell_back is True
    bts = tm.market_probs(m, "BTS")["Yes"][0]
    assert bts < 0.60, bts
    ph, pd, pa = tm.outcomes(m)
    assert max(abs(ph - 0.7952), abs(pd - 0.1303), abs(pa - 0.0745)) < 0.005


def test_calibrate_keeps_converged_result():
    # A balanced match: a calibration that converges to the target must not
    # be disturbed by the guard.
    import ta_model as tm

    m, fell_back = tm.calibrate(1.60, 1.10, 0.50, 0.27, 0.23)
    assert fell_back is False
    ph, pd, pa = tm.outcomes(m)
    assert max(abs(ph - 0.50), abs(pd - 0.27), abs(pa - 0.23)) < 0.005


def test_refresh_returns_per_league_source():
    # A12-2 + the 2026-11-03 source chain: the caller must be able to
    # distinguish fresh content from the disk fallback — main()
    # returns {div: source}. The chain is now: FotMob ->
    # TipsterArea -> Understat -> disk. The FotMob stub is completely dead in
    # this test, so E0 is fresh from TA, SP1 fresh from Understat
    # (the TA stub fails), the rest disk fallback. The A12-2 semantics do not
    # change: only the fresh source strings increase.
    import tempfile

    import refresh_fixtures as rf

    with tempfile.TemporaryDirectory() as td:
        for slug in rf.LEAGUES:
            with open(os.path.join(td, f"{slug}_2026_fixtures.json"),
                      "w", encoding="utf-8") as f:
                f.write("[]")
            with open(os.path.join(td, f"{slug}_2026_all.json"),
                      "w", encoding="utf-8") as f:
                f.write("[]")

        def fake_ta(slug, old, all_entries):
            if slug == "EPL":
                return ([{"datetime": "2099-01-01 20:00:00",
                          "h": {"title": "A"}, "a": {"title": "B"}}], [])
            raise RuntimeError("TA dead (test stub)")

        def fake_fetch(slug):
            if slug == "La_liga":
                return [{"datetime": "2099-01-01 20:00:00",
                         "h": {"title": "A"}, "a": {"title": "B"}}]
            raise RuntimeError("source dead (test stub)")

        def fake_fotmob(slug):
            raise RuntimeError("FotMob dead (test stub)")

        old_xg, old_fetch, old_ta = rf.XG, rf.fetch, rf.fetch_tipsterarea
        old_fm = rf.fetch_fotmob
        rf.XG, rf.fetch, rf.fetch_tipsterarea = td, fake_fetch, fake_ta
        rf.fetch_fotmob = fake_fotmob
        try:
            srcs = rf.main()
        finally:
            rf.XG, rf.fetch, rf.fetch_tipsterarea = old_xg, old_fetch, old_ta
            rf.fetch_fotmob = old_fm
    assert srcs["E0"] == "tipsterarea.com", srcs
    assert srcs["SP1"] == "understat.com", srcs
    for div in ("D1", "I1", "F1"):
        assert srcs[div].startswith("fallback disk"), srcs
    assert "TA dead" in srcs["I1"] and "source dead" in srcs["I1"], srcs
    assert "FotMob dead" in srcs["I1"], srcs


def test_fetch_season_chain_prefers_fotmob():
    # Season chain for refits: FotMob first, Understat as backup;
    # the out_src label must point at the source that really succeeded.
    import refresh_fixtures as rf

    rows_fm = [{"datetime": "2099-01-01 20:00:00",
                "h": {"title": "A"}, "a": {"title": "B"}}]
    rows_us = [{"datetime": "2099-01-02 20:00:00",
                "h": {"title": "C"}, "a": {"title": "D"}}]
    old_fm, old_fetch = rf.fetch_fotmob, rf.fetch
    try:
        rf.fetch_fotmob = lambda slug: rows_fm
        rf.fetch = lambda slug: rows_us
        tag = [None]
        assert rf.fetch_season("EPL", out_src=tag) is rows_fm
        assert tag[0] == "fotmob.com", tag

        def boom(slug):
            raise RuntimeError("fotmob down")

        rf.fetch_fotmob = boom
        tag = [None]
        assert rf.fetch_season("EPL", out_src=tag) is rows_us
        assert tag[0] == "understat.com", tag

        rf.fetch = boom
        try:
            rf.fetch_season("EPL")
        except RuntimeError as e:
            assert "fotmob down" in str(e), e  # the first error is passed through
        else:
            raise AssertionError("both sources dead must raise")
    finally:
        rf.fetch_fotmob, rf.fetch = old_fm, old_fetch


def test_fotmob_client_constructs_under_proxy_env():
    # Regression for the 2026-11-03 VM bug: a plain httpx.Client crashes parsing
    # no_proxy (a bracketed IPv6 entry -> Invalid port ':1]') so the
    # FotMob fetch died before any request. _make_client must
    # pass construction in such an env (explicit stealth proxy).
    import fotmob_fixtures

    keys = ("NO_PROXY", "no_proxy", "HTTPS_PROXY", "HTTP_PROXY")
    saved = {k: os.environ.get(k) for k in keys}
    os.environ["NO_PROXY"] = "localhost,[::1],[fd8b:4f84:7d32:99::1]"
    os.environ["no_proxy"] = os.environ["NO_PROXY"]
    os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
    os.environ["HTTP_PROXY"] = "http://127.0.0.1:9"
    try:
        client = fotmob_fixtures._make_client(5)
        assert client is not None
        client.close()
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_main_fotmob_path_writes_season_dumps():
    # The FotMob path in main(): besides the fixtures file, the season dumps
    # {slug}_2026.json + {slug}_2026_all.json (the refit stock) must also be
    # written from the same season rows.
    import json
    import tempfile

    import refresh_fixtures as rf

    season = [{"datetime": "2099-01-01 20:00:00", "isResult": False,
               "h": {"title": "A"}, "a": {"title": "B"},
               "goals": {"h": None, "a": None},
               "xG": {"h": None, "a": None}}]
    with tempfile.TemporaryDirectory() as td:
        for slug in rf.LEAGUES:
            for suffix in ("_2026_fixtures.json", "_2026_all.json"):
                with open(os.path.join(td, f"{slug}{suffix}"),
                          "w", encoding="utf-8") as f:
                    f.write("[]")
        old_xg, old_fm = rf.XG, rf.fetch_fotmob
        old_ta, old_fetch = rf.fetch_tipsterarea, rf.fetch
        rf.XG, rf.fetch_fotmob = td, lambda slug: list(season)

        def boom_ta(slug, old, all_entries):
            raise RuntimeError("TA dead (test stub)")

        def boom_fetch(slug):
            raise RuntimeError("Understat dead (test stub)")

        rf.fetch_tipsterarea, rf.fetch = boom_ta, boom_fetch
        try:
            srcs = rf.main()
        finally:
            rf.XG, rf.fetch_fotmob = old_xg, old_fm
            rf.fetch_tipsterarea, rf.fetch = old_ta, old_fetch
        assert all(s == "fotmob.com" for s in srcs.values()), srcs
        for slug in rf.LEAGUES:
            for suffix in ("_2026_fixtures.json", "_2026.json",
                           "_2026_all.json"):
                with open(os.path.join(td, f"{slug}{suffix}"),
                          encoding="utf-8") as f:
                    got = json.load(f)
                assert got == season, (slug, suffix, got)


_TA_SAMPLE_HTML = """
<span class="league-name"><span>Italy - Serie A</span></span>
<a class="game" href="/match/atalanta-parma-serie-a-italy-999001" id="g_999001">
  <span class="time notime">19:45</span>
  <span class="teams">
    <span class="home"><span>Atalanta</span></span>
    <span class="away"><span>Parma</span></span>
  </span>
  <span class="odds"><span class="o1">1.50</span><span class="oX">4.00</span><span class="o2">6.00</span></span>
</a>
<a class="game" href="/match/inter-monza-serie-a-italy-999002" id="g_999002">
  <span class="time notime started">18:00</span>
  <span class="status play">FT</span>
  <span class="teams">
    <span class="home"><span>Inter</span></span>
    <span class="score scsm play">2 - 0</span>
    <span class="away"><span>Monza</span></span>
  </span>
</a>
<span class="league-name"><span>Italy - Serie B</span></span>
<a class="game" href="/match/modena-bari-serie-b-italy-999003" id="g_999003">
  <span class="time notime">20:30</span>
  <span class="teams">
    <span class="home"><span>Modena</span></span>
    <span class="away"><span>Bari</span></span>
  </span>
</a>
"""


def _fixture_entry(dt, home, away, hid="1", is_result=False):
    return {"id": hid, "isResult": is_result,
            "h": {"id": "1", "title": home, "short_title": "H"},
            "a": {"id": "2", "title": away, "short_title": "A"},
            "goals": {"h": None, "a": None}, "xG": {"h": None, "a": None},
            "datetime": dt}


def test_ta_entries_from_sample_date_page():
    # TA date-page parser -> fixture entries: only the right league NS
    # matches; FT matches and other leagues drop out; the old-file template is
    # preserved (same id), datetime+numbers replaced from TA.
    # "Parma" (TA) must meet "Parma Calcio 1913" (the file title).
    from datetime import date

    import refresh_fixtures as rf
    import ta_scrape

    games = ta_scrape.parse_date_page(_TA_SAMPLE_HTML, "2026-11-02")
    old = [_fixture_entry("2026-11-01 14:00:00", "Atalanta",
                          "Parma Calcio 1913", hid="31651"),
           _fixture_entry("2026-08-22 16:30:00", "Inter", "Monza",
                          hid="31560", is_result=True)]
    old_games = rf._ta_window_games
    rf._PAGE_CACHE.clear()
    rf._ta_window_games = lambda today: ({"2026-11-02": games},
                                         date(2026, 11, 2))
    try:
        entries, unmapped, horizon = rf._ta_entries(
            "Serie_A", old, old, date(2026, 11, 2))
    finally:
        rf._ta_window_games = old_games
        rf._PAGE_CACHE.clear()
    assert horizon == date(2026, 11, 2), horizon
    assert unmapped == [], unmapped
    assert len(entries) == 1, entries
    e = entries[0]
    assert e["id"] == "31651", e
    assert e["datetime"] == "2026-11-02 19:45:00", e
    assert e["h"]["title"] == "Atalanta"
    assert e["a"]["title"] == "Parma Calcio 1913"
    assert e["isResult"] is False
    assert e["numbers"]["hours"] == "02" and e["numbers"]["day"] == 3, e


def test_merge_fixtures_window_rules():
    # Window merge rules: TA wins for the same pair
    # (including a correction for a match dated BEFORE the window in the
    # old file), in-window entries without TA confirmation are dropped,
    # the past + outside the window are preserved.
    from datetime import date

    import refresh_fixtures as rf

    old = [
        _fixture_entry("2026-10-20 20:00:00", "Past", "Played",
                       hid="p1", is_result=True),
        _fixture_entry("2026-11-03 20:00:00", "Conf", "Irmed", hid="c1"),
        _fixture_entry("2026-11-04 20:00:00", "Uncon", "Firmed", hid="u1"),
        _fixture_entry("2026-12-01 20:00:00", "Far", "Future", hid="f1"),
        _fixture_entry("2026-11-01 14:00:00", "Atalanta",
                       "Parma Calcio 1913", hid="31651"),
    ]
    ta = [
        _fixture_entry("2026-11-03 20:00:00", "Conf", "Irmed", hid="c1"),
        _fixture_entry("2026-11-02 19:45:00", "Atalanta",
                       "Parma Calcio 1913", hid="31651"),
    ]
    ta[0]["numbers"] = {"marker": "dari-ta"}
    merged, dropped = rf.merge_fixtures(old, ta, date(2026, 11, 2))
    keys = {(e["datetime"], e["h"]["title"], e["a"]["title"])
            for e in merged}
    assert keys == {
        ("2026-10-20 20:00:00", "Past", "Played"),
        ("2026-11-03 20:00:00", "Conf", "Irmed"),
        ("2026-12-01 20:00:00", "Far", "Future"),
        ("2026-11-02 19:45:00", "Atalanta", "Parma Calcio 1913"),
    }, keys
    assert dropped == 1, dropped  # only Uncon-Firmed is dropped
    conf = [e for e in merged if e["h"]["title"] == "Conf"][0]
    assert conf.get("numbers") == {"marker": "dari-ta"}, conf
    pairs = [(e["h"]["title"], e["a"]["title"]) for e in merged]
    assert len(pairs) == len(set(pairs)), pairs  # no duplicates


def test_ta_unmapped_names_and_pairs_are_skipped():
    # Unknown teams and pairs without a template must be
    # skipped + reported, not guessed into the file.
    from datetime import date

    import refresh_fixtures as rf

    def game(home, away, league="Italy - Serie A", time_="20:00"):
        return {"game_id": "1", "date": "2026-11-02", "time": time_,
                "league": league, "country": "Italy", "home": home,
                "away": away, "status": "NS", "status_raw": "",
                "score_h": "", "score_a": "", "o1": "", "ox": "",
                "o2": "", "url": "u"}

    old = [_fixture_entry("2026-11-01 14:00:00", "Atalanta",
                          "Parma Calcio 1913", hid="31651"),
           _fixture_entry("2026-08-22 16:30:00", "Inter", "Monza",
                          hid="31560", is_result=True)]
    games = [game("atalanta", "tim fiktif"),      # unmapped name
             game("atalanta", "inter milan")]     # pair does not exist
    old_games = rf._ta_window_games
    rf._PAGE_CACHE.clear()
    rf._ta_window_games = lambda today: ({"2026-11-02": games},
                                         date(2026, 11, 2))
    try:
        entries, unmapped, _hz = rf._ta_entries("Serie_A", old, old,
                                                date(2026, 11, 2))
    finally:
        rf._ta_window_games = old_games
        rf._PAGE_CACHE.clear()
    assert entries == [], entries
    assert len(unmapped) == 2, unmapped
    assert any("unmapped name" in u for u in unmapped), unmapped
    assert any("pair not in the old file" in u for u in unmapped), unmapped


def test_ta_empty_window_fails_when_old_has_window_entries():
    # An empty TA page for one league must not delete that league's
    # schedule: fetch_tipsterarea must raise (the chain falls to
    # Understat/disk). If the old file really has no window entries,
    # an empty result is legitimate.
    from datetime import date

    import refresh_fixtures as rf

    old = [_fixture_entry("2026-11-03 20:00:00", "Atalanta",
                          "Parma Calcio 1913", hid="31651")]
    old_games = rf._ta_window_games
    rf._PAGE_CACHE.clear()
    rf._ta_window_games = lambda today: (
        {"2026-11-02": [], "2026-11-03": []}, date(2026, 11, 3))
    try:
        try:
            rf.fetch_tipsterarea("Serie_A", old, old, date(2026, 11, 2))
        except RuntimeError:
            pass
        else:
            raise AssertionError("must raise when TA is empty & "
                                 "the old file has window entries")
        merged, unmapped = rf.fetch_tipsterarea(
            "Serie_A", [], [], date(2026, 11, 2))
        assert merged == [] and unmapped == []
    finally:
        rf._ta_window_games = old_games
        rf._PAGE_CACHE.clear()


def test_ta_window_stops_at_stub_horizon():
    # A stub page (200 without match blocks) = a date outside the TA
    # publication horizon: the effective window stops the day before, NOT a
    # failure. A stub today = a failure; a network error =
    # a failure. (Real incident 2026-11-02: TA had only published
    # through +3 days; the +4/+5 pages were 4,9 KB stubs.)
    from datetime import date

    import refresh_fixtures as rf
    import ta_scrape

    stub = "<html><body>belum terbit</body></html>"
    pages = {"02-11-2026": _TA_SAMPLE_HTML, "03-11-2026": _TA_SAMPLE_HTML,
             "04-11-2026": stub}
    old_fetch = ta_scrape.fetch
    rf._PAGE_CACHE.clear()
    try:
        ta_scrape.fetch = lambda url, cache_name=None: (
            pages[url.rsplit("date-", 1)[-1]], False)
        games, horizon = rf._ta_window_games(date(2026, 11, 2))
        assert horizon == date(2026, 11, 3), horizon
        assert sorted(games) == ["2026-11-02", "2026-11-03"], games

        ta_scrape.fetch = lambda url, cache_name=None: (stub, False)
        rf._PAGE_CACHE.clear()
        try:
            rf._ta_window_games(date(2026, 11, 2))
        except RuntimeError:
            pass
        else:
            raise AssertionError("a stub today must raise")

        def boom(url, cache_name=None):
            raise RuntimeError("network dead (test stub)")

        ta_scrape.fetch = boom
        rf._PAGE_CACHE.clear()
        try:
            rf._ta_window_games(date(2026, 11, 2))
        except RuntimeError:
            pass
        else:
            raise AssertionError("a network failure must raise")
    finally:
        ta_scrape.fetch = old_fetch
        rf._PAGE_CACHE.clear()


def test_numbers_for_matches_real_fixture_entries():
    # The numbers block is derived from three real fixture-file entries
    # (WIB = UTC+7 for wall-clock components, dateTime stays UTC).
    import refresh_fixtures as rf

    n = rf._numbers_for("2026-11-02 20:00:00")  # Newcastle v Everton
    assert n == {"dateTime": "2026-11-02T20:00:00.000Z", "year": 2026,
                 "month": 11, "week": 45, "day": 3, "hours": "03",
                 "minutes": "00"}, n
    n = rf._numbers_for("2026-11-01 14:00:00")  # Atalanta v Parma (old)
    assert (n["week"], n["day"], n["hours"], n["minutes"]) == \
        (44, 1, "21", "00"), n
    n = rf._numbers_for("2026-10-31 19:45:00")  # Lorient v Brest (old)
    assert (n["month"], n["week"], n["day"], n["hours"], n["minutes"]) == \
        (11, 44, 1, "02", "45"), n


def test_save_date_page_persists_status_raw():
    # C12-2 + A12-5: status_raw is stored in fixtures.csv AND
    # results.csv; a later status_raw fill (same score)
    # still triggers a rewrite of the results row.
    import csv as _csv
    import tempfile

    import ta_scrape

    game = {"game_id": "991", "date": "2026-10-30", "time": "20:00",
            "league": "Germany - DFB Pokal", "country": "Germany",
            "home": "A", "away": "B", "status": "FT", "score_h": "1",
            "score_a": "1", "o1": "", "ox": "", "o2": "",
            "url": "u", "status_raw": ""}
    with tempfile.TemporaryDirectory() as td:
        old_dir = ta_scrape.DIR
        ta_scrape.DIR = td
        try:
            ta_scrape.save_date_page([dict(game)], "2026-10-30T00:00:00")
            g2 = dict(game, status_raw="AET")
            ta_scrape.save_date_page([g2], "2026-10-30T01:00:00")
            with open(os.path.join(td, "results.csv"),
                      newline="", encoding="utf-8") as f:
                res = list(_csv.DictReader(f))
            with open(os.path.join(td, "fixtures.csv"),
                      newline="", encoding="utf-8") as f:
                fix = list(_csv.DictReader(f))
        finally:
            ta_scrape.DIR = old_dir
    assert res[0]["status_raw"] == "AET", res
    assert fix[0]["status_raw"] == "AET", fix


def _run_product(sr, fn, day, paths, out_attr):
    import csv
    import tempfile

    out = os.path.join(tempfile.mkdtemp(), "out.csv")
    saved = {k: getattr(sr, k) for k in
             ("MARKET_COMPARE", "PRED_LEAGUE", "PRED_CUP", out_attr)}
    for k, v in paths.items():
        setattr(sr, k, v)
    setattr(sr, out_attr, out)
    try:
        s = fn(day)
    finally:
        for k, v in saved.items():
            setattr(sr, k, v)
    with open(out, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return s, rows


def test_ta_key_name_folds_alias_variants():
    # C12-1: the Understat and TipsterArea spellings for the same club
    # must meet at the same key.
    from refresh_fixtures import _ta_key_name

    assert _ta_key_name("FC Cologne") == _ta_key_name("FC Koln")
    assert _ta_key_name("Internazionale") == _ta_key_name("Inter Milan")
    assert _ta_key_name("Stade Rennais") == _ta_key_name("Rennais")
    assert _ta_key_name("Nottingham Forest") == _ta_key_name("Nottingham")
    assert _ta_key_name("RasenBallsport Leipzig") == \
        _ta_key_name("RB Leipzig")
    # Different clubs must not fold into one.
    assert _ta_key_name("FC Cologne") != _ta_key_name("RB Leipzig")


def test_merge_bets_refreshes_open_rows_only():
    # Round 13 (MEDIUM best_bets lifecycle): a republished bet_id
    # updates its OPEN row; settled rows do not change;
    # new bets are added.
    from ta_model import _merge_bets

    def winner(gid, pm, price, ev):
        return {"game_id": gid, "date": "2026-11-05", "home": "H",
                "away": "A", "market": "OU", "line": "2.5",
                "selection": "Over", "book_best": "book",
                "odds_best": price, "p_model": pm, "p_market": 0.40,
                "ev_shrunk": ev, "tier": "aman"}

    old = {
        "1|OU|2.5|Over": {"bet_id": "1|OU|2.5|Over", "status": "OPEN",
                          "created_at": "T0", "price": 9.99,
                          "kickoff_utc": "2026-11-01T18:00",
                          "p_model": 0.1111, "p_market": 0.40,
                          "ev": 0.01, "tier": "lama", "bookmaker": "x"},
        "2|OU|2.5|Over": {"bet_id": "2|OU|2.5|Over", "status": "SETTLED",
                          "created_at": "T0", "price": 2.50,
                          "kickoff_utc": "2026-11-01T18:00",
                          "p_model": 0.5000, "p_market": 0.40,
                          "ev": 0.05, "tier": "lama", "bookmaker": "x"},
    }
    fixtures = {g: {"time": "20:00", "league": "L"} for g in "123"}
    rows, n_new, n_ref = _merge_bets(
        old, [winner("1", 0.61, 2.10, 0.20), winner("2", 0.62, 2.20, 0.30),
              winner("3", 0.63, 2.30, 0.40)], fixtures, "T1")
    assert (n_new, n_ref) == (1, 1), (n_new, n_ref)
    by_id = {r["bet_id"]: r for r in rows}
    r1 = by_id["1|OU|2.5|Over"]
    assert r1["p_model"] == 0.61 and r1["price"] == 2.10, r1
    assert r1["created_at"] == "T0", r1  # creation date preserved
    # L13-3: kickoff is updated too (the match may have been postponed)
    assert r1["kickoff_utc"] == "2026-11-05T20:00", r1
    r2 = by_id["2|OU|2.5|Over"]
    assert r2["p_model"] == 0.5000 and r2["price"] == 2.50, r2
    assert r2["kickoff_utc"] == "2026-11-01T18:00", r2
    assert by_id["3|OU|2.5|Over"]["status"] == "OPEN"


def _undefined_names(path):
    """Names referenced inside a function/class but bound
    nowhere: not a local/parameter/import in their scope, not a
    free name (closure), not bound at module level, not a
    builtin. This is the H13-1 bug class (the dtf NameError in the corner loader):
    an orphan name that only explodes when the file-driven path runs,
    invisible to tests that only test its predicate."""
    import builtins
    import symtable

    with open(path, encoding="utf-8") as f:
        code = f.read()
    top = symtable.symtable(code, path, "exec")
    module_bound = {s.get_name() for s in top.get_symbols()
                    if s.is_assigned() or s.is_imported()
                    or s.is_namespace()}
    builtin_names = set(dir(builtins)) | {
        "__file__", "__name__", "__doc__", "__package__", "__loader__",
        "__spec__", "__builtins__", "__annotations__", "__cached__"}
    bad = []

    def walk(table):
        for child in table.get_children():
            if child.get_type() in ("function", "class"):
                for s in child.get_symbols():
                    if not s.is_referenced():
                        continue
                    if (s.is_assigned() or s.is_parameter()
                            or s.is_imported() or s.is_free()):
                        continue
                    name = s.get_name()
                    if name in module_bound or name in builtin_names:
                        continue
                    bad.append(f"{child.get_name()}:{name}")
            walk(child)

    walk(top)
    return bad


def test_no_undefined_names_in_chain_modules():
    # D14-2: a stdlib symtable sweep for the daily-chain modules —
    # a cheap net for the orphan-name bug class that slipped through the whole
    # suite in round 13 (a recreated H13-1 mutation was detected
    # exactly as predict_upcoming:dtf in the round 14 audit).
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = ["run_daily_shadow.py", "ta_model.py",
            "model_corners_v3.py", "predict_cups.py",
            "refresh_fixtures.py", "ta_scrape.py",
            "predict_upcoming_refactored.py", "grade_new_markets.py",
            "api_server.py"]
    for m in mods:
        bad = _undefined_names(os.path.join(root, m))
        assert not bad, (m, bad)


def test_undefined_names_helper_detects_orphans():
    # D15-2: a sweep without a positive control can be vacuously green — if
    # its helper is silently broken (the symtable API changes, a walk bug), the
    # chain test above passes with an empty list. Force the helper to
    # prove it CATCHES a known orphan name, and does not
    # flag clean code.
    import shutil
    import tempfile

    td = tempfile.mkdtemp()
    try:
        bad = os.path.join(td, "bad.py")
        with open(bad, "w") as f:
            f.write("def loader():\n    return dtf + 1\n")
        assert _undefined_names(bad) == ["loader:dtf"]
        good = os.path.join(td, "good.py")
        with open(good, "w") as f:
            f.write("import os\n\ndef ok():\n    x = os.sep\n"
                    "    return x\n")
        assert _undefined_names(good) == []
    finally:
        shutil.rmtree(td, ignore_errors=True)


def test_archive_snapshots_write_once():
    # C14-1: the archive is a pre-kickoff snapshot for grading; a post-kickoff
    # rerun must not overwrite it (a played match leg
    # vanishes from the snapshot -> is not generated -> is orphan-pruned
    # without being graded). Missing files are still completed.
    import shutil
    import tempfile
    from datetime import date

    import run_daily_shadow as mo

    td = tempfile.mkdtemp()
    try:
        src = td
        arc = os.path.join(td, "archive")
        f1, f2 = mo.ARCHIVE_FILES[0], mo.ARCHIVE_FILES[1]
        with open(os.path.join(src, f1), "w") as f:
            f.write("h\nprematch\n")
        with open(os.path.join(src, f2), "w") as f:
            f.write("h\nv1\n")
        saved = mo.BASE
        mo.BASE = src
        try:
            r1 = mo._archive_snapshots(target_date=date(2026, 10, 30))
            assert sorted(r1["archived"]) == sorted([f1, f2]), r1
            # the source changed (post-kickoff output) + one file missing
            with open(os.path.join(src, f1), "w") as f:
                f.write("h\npostkickoff\n")
            dest = os.path.join(arc, "2026-10-30")
            os.remove(os.path.join(dest, f2))
            r2 = mo._archive_snapshots(target_date=date(2026, 10, 30))
            assert r2["archived"] == [f2], r2      # only the missing one
            assert r2["kept"] == [f1], r2
            with open(os.path.join(dest, f1)) as f:
                assert f.read() == "h\nprematch\n"  # not overwritten
            # L-2: a header-only archive (a degraded first run)
            # may be repaired by a source that has data rows
            with open(os.path.join(dest, f2), "w") as f:
                f.write("h\n")
            with open(os.path.join(src, f2), "w") as f:
                f.write("h\nv2\n")
            r3 = mo._archive_snapshots(target_date=date(2026, 10, 30))
            assert r3["archived"] == [f2], r3
            assert r3["kept"] == [f1], r3
            with open(os.path.join(dest, f2)) as f:
                assert f.read() == "h\nv2\n"
        finally:
            mo.BASE = saved
    finally:
        shutil.rmtree(td, ignore_errors=True)


def test_archive_blank_rows_are_repaired():
    # "Has data" is judged by cells, not physical rows: a header
    # plus blank rows is not data, so a header-only archived file
    # can still be repaired by a source with real rows.
    import shutil
    import tempfile
    from datetime import date

    import run_daily_shadow as mo

    td0 = tempfile.mkdtemp()
    try:
        p = os.path.join(td0, "x.csv")
        with open(p, "w") as f:
            f.write("h\n\n")
        assert mo._has_data_rows(p) is False
        with open(p, "w") as f:
            f.write("h\n   \n")
        assert mo._has_data_rows(p) is False
        with open(p, "w") as f:
            f.write("")
        assert mo._has_data_rows(p) is False
        with open(p, "w") as f:
            f.write("h\ndata\n")
        assert mo._has_data_rows(p) is True
    finally:
        shutil.rmtree(td0, ignore_errors=True)

    td = tempfile.mkdtemp()
    try:
        dest = os.path.join(td, "archive", "2026-10-30")
        os.makedirs(dest)
        f_pred = mo.ARCHIVE_FILES[0]  # predictions_upcoming.csv
        with open(os.path.join(dest, f_pred), "w") as f:
            f.write("h\n\n")
        with open(os.path.join(td, f_pred), "w") as f:
            f.write("h\nreal\n")
        saved = mo.BASE
        mo.BASE = td
        try:
            r = mo._archive_snapshots(target_date=date(2026, 10, 30))
        finally:
            mo.BASE = saved
        assert f_pred in r["archived"], r
        with open(os.path.join(dest, f_pred)) as f:
            assert f.read() == "h\nreal\n"
    finally:
        shutil.rmtree(td, ignore_errors=True)


def test_corner_probs_freshness_gate():
    # Round 17 residue: _load_corner_probs read the corner file
    # without a freshness check; the orchestrator warning in PR #39
    # did not reach the daily chain that calls build()
    # directly. Now the gate is in this consumer itself — the single
    # mouth of both chains: a file >36 hours old is ignored (empty corner
    # markets) with a warning, other markets untouched.
    import contextlib
    import io
    import tempfile
    import time as _time

    import ta_model

    old_here = ta_model.HERE
    with tempfile.TemporaryDirectory() as td:
        ta_model.HERE = td
        try:
            path = os.path.join(td, "predictions_corners_upcoming.csv")
            with open(path, "w", newline="") as f:
                f.write("div,date,home,away,p_gt_6.5,p_gt_7.5,p_gt_8.5,"
                        "p_gt_9.5,p_gt_10.5,p_gt_11.5\n"
                        "D1,2027-01-10,alpha,beta,0.9,0.8,0.7,0.6,0.5,0.4\n")
            # fresh: probabilities load as usual
            probs = ta_model._load_corner_probs()
            key = ("D1", "2027-01-10", "alpha", "beta")
            assert key in probs and probs[key][9.5] == 0.6, probs
            # stale (48 hours): ignored completely + a warning
            old = _time.time() - 48 * 3600
            os.utime(path, (old, old))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                probs = ta_model._load_corner_probs()
            assert probs == {}, probs
            assert "stale" in buf.getvalue(), buf.getvalue()
            # just below the threshold (35 hours): still loads
            recent = _time.time() - 35 * 3600
            os.utime(path, (recent, recent))
            assert key in ta_model._load_corner_probs()
            # file does not exist: empty, without error (the old behaviour)
            os.remove(path)
            assert ta_model._load_corner_probs() == {}
        finally:
            ta_model.HERE = old_here


def test_corner_params_freshness_hard_gate():
    import tempfile
    import time as _time

    import model_corners_v3 as mc

    assert mc.MAX_PARAMS_AGE_DAYS == 14
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "corner_params.json")
        with open(path, "w") as f:
            f.write("{}")
        old = _time.time() - 20 * 86400
        os.utime(path, (old, old))
        try:
            mc._check_params_fresh(path)
            raise AssertionError("stale parameters must be rejected")
        except RuntimeError as exc:
            assert "20." in str(exc) and "14" in str(exc), str(exc)

        fresh = _time.time() - 1 * 86400
        os.utime(path, (fresh, fresh))
        assert mc._check_params_fresh(path) is not None


def test_model_state_fit_age_rejects_future_state():
    from datetime import date, timedelta

    from predict_upcoming_refactored import _state_needs_fit

    cutoff = date(2026, 11, 8)
    assert _state_needs_fit(cutoff, cutoff + timedelta(days=2)) is True


def test_model_state_fit_age_accepts_recent_past_state():
    from datetime import date, timedelta

    from predict_upcoming_refactored import _state_needs_fit

    cutoff = date(2026, 11, 8)
    assert _state_needs_fit(cutoff, cutoff - timedelta(days=3)) is False


def test_model_state_future_fit_refits_integration():
    from datetime import date, timedelta
    from unittest.mock import patch

    import predict_upcoming_refactored as pur

    cutoff = date(2026, 11, 8)

    class State:
        half_life = None
        last_fit_date = cutoff + timedelta(days=2)
        _initialized = True

        def load(self):
            return True

        def mode_mismatch(self):
            return False

        def data_stale(self):
            return False

        def update_from_model(self, model, fit_date, hl):
            self.updated = True

        def get_known_teams(self):
            return {"A", "B"}

    class Model:
        def fit(self, games, fit_date, hl):
            self.fitted = True

    state = State()
    with patch.object(pur, "ModelState", return_value=state), \
            patch.object(pur, "DC", return_value=Model()) as dc:
        pur._get_or_fit_model(None, "E0", [("A", "B")], cutoff, 270.0)
    assert dc.return_value.fitted is True
    assert state.updated is True


def test_ta_model_step_warns_when_corners_not_refreshed():
    # Round 17 (M-1 continued): the corner freshness warning in the
    # full-run step_ta_model. ta_model is fully stubbed so the test
    # does not touch real data; the log is captured via monkeypatch.
    import types

    import run_daily_shadow as rds

    stub = types.ModuleType("ta_model")
    stub.build = lambda: 0
    stub.grade = lambda: None
    old_mod = sys.modules.get("ta_model")
    old_log = rds.log
    msgs = []
    rds.log = lambda msg, level="INFO": msgs.append((level, msg))
    sys.modules["ta_model"] = stub
    try:
        orch = rds.PipelineOrchestrator.__new__(rds.PipelineOrchestrator)
        orch._run_results = {"corner_model": {"status": "skipped"}}
        assert orch.step_ta_model()["status"] == "success"
        assert any("NOT updated" in m for _, m in msgs), msgs
        msgs.clear()
        orch._run_results = {"corner_model": {"status": "success"}}
        assert orch.step_ta_model()["status"] == "success"
        assert not any("NOT updated" in m for _, m in msgs), msgs
        # outside run_all (without _run_results): silent, still succeeds
        del orch._run_results
        assert orch.step_ta_model()["status"] == "success"
        assert not any("NOT updated" in m for _, m in msgs), msgs
    finally:
        rds.log = old_log
        if old_mod is None:
            sys.modules.pop("ta_model", None)
        else:
            sys.modules["ta_model"] = old_mod


def test_atomic_writes_preserve_mode_and_original():
    # D-L1 round 17 + L-A1/L-A2: the PR #38 atomic writing was not
    # tested; mkstemp results are always 0600 so the old file mode
    # (0660) was lost on the first atomic write, and the mkstemp
    # fd leaked if os.fdopen was what failed.
    import stat as _stat
    import tempfile

    import model_corners_v3 as mc
    import model_state as ms

    with tempfile.TemporaryDirectory() as td:
        # corner helper: the old mode is preserved, the content fully replaced
        p = os.path.join(td, "out.csv")
        with open(p, "w") as f:
            f.write("OLD\n")
        os.chmod(p, 0o664)
        mc._atomic_text_write(p, lambda f: f.write("NEW\n"))
        with open(p) as f:
            assert f.read() == "NEW\n"
        # Windows has no POSIX modes (chmod there only
        # sets the read-only bit; stat reports 0666), so
        # exact mode assertions only apply on POSIX. The repo CI
        # runs on Ubuntu.
        if os.name != "nt":
            assert _stat.S_IMODE(os.stat(p).st_mode) == 0o664, oct(
                _stat.S_IMODE(os.stat(p).st_mode))
        # the writer explodes midway: the original file intact, zero temp left
        def bad_writer(f):
            f.write("SEBAGIAN")
            raise RuntimeError("dies midway")
        with open(p, "w") as f:
            f.write("UTUH\n")
        try:
            mc._atomic_text_write(p, bad_writer)
            raise AssertionError("must raise")
        except RuntimeError:
            pass
        with open(p) as f:
            assert f.read() == "UTUH\n"
        assert [x for x in os.listdir(td) if x.endswith(".tmp")] == []
        # a new file (no target yet): default mode 0644, not 0600
        p2 = os.path.join(td, "baru.csv")
        mc._atomic_text_write(p2, lambda f: f.write("X\n"))
        if os.name != "nt":
            assert _stat.S_IMODE(os.stat(p2).st_mode) == 0o644
        # ModelState.save: roundtrip + default mode in a tmp directory
        old_dir = ms.CACHE_DIR
        ms.CACHE_DIR = td
        try:
            st = ms.ModelState("E0")
            st.save(force=True)  # a fresh instance has no updated_at yet
            fp = os.path.join(td, "model_E0.pkl")
            assert os.path.exists(fp), os.listdir(td)
            if os.name != "nt":
                assert _stat.S_IMODE(os.stat(fp).st_mode) == 0o644
            assert ms.ModelState("E0").load() is True
        finally:
            ms.CACHE_DIR = old_dir


def test_api_prediction_missing_columns_and_corner_floats():
    # D-L1 round 17: two api_server PR #38 changes (the r.get blend-column
    # guard + prob_over float) entered the API blind spot
    # that indeed had zero tests. Endpoints are called in-process with
    # BASE_DIR pointed at a tmp directory.
    import asyncio
    import json as _json
    import tempfile
    import types

    # api_server calls get_loader() at module level, which
    # builds a MatchCache from all_matches_clean.csv — a gitignored
    # runtime artefact that does not exist in a clean checkout (CI
    # went red on this import, not on its assertions). Stub data_loader
    # during the import, then restore it; the tested endpoints read CSVs
    # from BASE_DIR only and do not touch the loader.
    stub_dl = types.ModuleType("data_loader")
    stub_dl.get_loader = lambda: None
    old_dl = sys.modules.get("data_loader")
    sys.modules["data_loader"] = stub_dl
    try:
        import api_server as api
    finally:
        if old_dl is None:
            sys.modules.pop("data_loader", None)
        else:
            sys.modules["data_loader"] = old_dl

    old_base = api.BASE_DIR
    with tempfile.TemporaryDirectory() as td:
        api.BASE_DIR = td
        try:
            # a prediction CSV WITHOUT blend/ph_dc columns at all:
            # the old version KeyErrored -> 500; now all None.
            with open(os.path.join(td, "predictions_upcoming.csv"),
                      "w", newline="") as f:
                f.write("div,date,home,away,pd_dc,pa_dc\n"
                        "D1,2027-01-10,alpha,beta,0.25,0.20\n")
            resp = asyncio.run(api.get_prediction_for_match(
                "D1", "2027-01-10", "alpha", "beta"))
            body = _json.loads(resp.body)
            assert body["ph_dc"] is None and body["pd_dc"] == 0.25, body
            assert body["ph_bl"] is None and "b365h" not in body, body
            # corners: prob_over must be a float, not a CSV string
            with open(os.path.join(td, "predictions_corners_upcoming.csv"),
                      "w", newline="") as f:
                f.write("div,date,home,away,mu_shots_cs,r_cs,rec_line,"
                        "rec_side,recommendation,rec_prob,p_gt_9.5\n"
                        "D1,2027-01-10,alpha,beta,10.1,0.3,9.5,over,"
                        "Over 9.5,0.61,0.61\n")
            resp = asyncio.run(api.get_corner_predictions())
            body = _json.loads(resp.body)
            assert body, "empty corners"
            po = body[0]["prob_over"]["9.5"]
            assert isinstance(po, float) and po == 0.61, body[0]
        finally:
            api.BASE_DIR = old_base


def test_api_predictions_freshness_gate():
    import tempfile
    import time as _time

    import api_server as api

    old_base = api.BASE_DIR
    with tempfile.TemporaryDirectory() as td:
        api.BASE_DIR = td
        path = os.path.join(td, "predictions_upcoming.csv")
        try:
            try:
                api.load_predictions()
                raise AssertionError("a missing prediction file must 503")
            except api.HTTPException as exc:
                assert exc.status_code == 503 and "does not exist" in exc.detail

            with open(path, "w", newline="") as f:
                f.write("div,date,home,away\nD1,2027-01-10,alpha,beta\n")
            old = _time.time() - 72 * 3600
            os.utime(path, (old, old))
            try:
                api.load_predictions()
                raise AssertionError("a 72-hour prediction file must 503")
            except api.HTTPException as exc:
                assert exc.status_code == 503 and "72." in exc.detail

            fresh = _time.time() - 1 * 3600
            os.utime(path, (fresh, fresh))
            rows = api.load_predictions()
            assert len(rows) == 1 and rows[0]["home"] == "alpha", rows

            with open(path + ".meta.json", "w", encoding="utf-8") as f:
                f.write('{"generated_at_utc": %s}' % (_time.time() - 72 * 3600))
            os.utime(path, (_time.time(), _time.time()))
            try:
                api.load_predictions()
                raise AssertionError("stale generation stamp must be rejected")
            except api.HTTPException as exc:
                assert exc.status_code == 503 and "72." in exc.detail

            with open(path + ".meta.json", "w", encoding="utf-8") as f:
                f.write('{"generated_at_utc": %s}' % (_time.time() - 1 * 3600))
            old = _time.time() - 72 * 3600
            os.utime(path, (old, old))
            rows = api.load_predictions()
            assert len(rows) == 1 and rows[0]["home"] == "alpha", rows

            os.remove(path + ".meta.json")
            try:
                api.load_predictions()
                raise AssertionError("without a stamp, old mtime must be rejected")
            except api.HTTPException as exc:
                assert exc.status_code == 503 and "72." in exc.detail
        finally:
            api.BASE_DIR = old_base


def test_data_summary_teams_per_division():
    # D-L1 round 17: per-division team counts (the data_loader PR
    # #38 fix; the old value was always 0) were untested. A minimal fake cache.
    import datetime as _dt

    from data_loader import MatchLoader

    class FakeCache:
        def __init__(self):
            self.matches = [
                {"home": "a", "away": "b", "season": "2026/27",
                 "date": _dt.date(2026, 9, 1)},
                {"home": "b", "away": "c", "season": "2026/27",
                 "date": _dt.date(2026, 9, 2)},
                {"home": "x", "away": "y", "season": "2026/27",
                 "date": _dt.date(2026, 9, 1)},
            ]
            self.by_div = {"E0": [0, 1], "D1": [2]}
            self._cache_file = "/nonexistent/matches.pkl"

        def get_div_matches(self, div):
            return [self.matches[i] for i in self.by_div[div]]

    loader = MatchLoader.__new__(MatchLoader)
    loader.cache = FakeCache()
    s = loader.get_data_summary()
    assert s["per_division"]["E0"]["teams"] == 3, s["per_division"]
    assert s["per_division"]["D1"]["teams"] == 2, s["per_division"]
    assert s["per_division"]["E0"]["n_matches"] == 2


def test_archive_helpers_tolerate_non_utf8():
    # D16-3: the UnicodeDecodeError catch in both archive readers
    # (the round 15 L3 fold) had no test anchor — a mutation that
    # dropped it stayed green. A latin-1 file must be treated as
    # no-data / no-verdict, not explode.
    import tempfile

    import run_daily_shadow as mo

    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "predictions_upcoming.csv")
        with open(p, "wb") as f:
            f.write("date,home,away\r\n2026-10-30,Montréal,Real\r\n"
                    .encode("latin-1"))
        assert mo._has_data_rows(p) is False


def test_purge_bogus_spares_issued_and_settled_rows():
    # Round 13 self-audit: the impossible-price purge must not drop
    # rows the current build published itself (a product > 1,02
    # there = a legitimate model-market disagreement; dropping it
    # makes the next build republish — eternal churn) and
    # must not touch settled history.
    from datetime import datetime

    from ta_model import _purge_bogus

    def row(bid, status, price, pmkt, ko):
        return {"bet_id": bid, "status": status, "price": price,
                "p_market": pmkt, "kickoff_utc": ko}

    now = datetime(2026, 10, 31, 12, 0)
    rows = [
        # 1,08, kickoff passed > 2 days ago, not a current publication: dropped
        row("a", "OPEN", 4.50, 0.24, "2026-10-28T20:00"),
        # 1,08 but published by this build -> kept
        row("b", "OPEN", 4.50, 0.24, "2026-10-28T20:00"),
        # settled history -> never dropped
        row("c", "SETTLED", 4.50, 0.24, "2026-10-28T20:00"),
        # 0,80: reasonable
        row("d", "OPEN", 2.00, 0.40, "2026-10-28T20:00"),
        # A14-1: 1,08, no longer republished, but kickoff still
        # in the future -> the position can still be graded, kept
        row("e", "OPEN", 4.50, 0.24, "2026-11-05T20:00"),
        # unparseable kickoff -> no exception, dropped
        row("f", "OPEN", 4.50, 0.24, ""),
        # L-1 round 15 self-audit: kickoff just passed 16 hours ago — results may
        # not be synchronised yet, grading has not had a chance -> the 2-day
        # grace period keeps it
        row("g", "OPEN", 4.50, 0.24, "2026-10-30T20:00"),
        # F1 round 15: a non-numeric price -> corrupt, dropped (it used to
        # TypeError and build died)
        row("h", "OPEN", "", 0.24, "2026-11-05T20:00"),
        # F2 round 15: a far-future kickoff (> 14 days) gives
        # no grace exception -> dropped
        row("i", "OPEN", 4.50, 0.24, "2027-06-01T20:00"),
        # D15-1 round 15: an EXACTLY-2-day grace anchor — 47 hours
        # ago is still inside the grace period (kept), 49 hours
        # is already outside (dropped). The old clamp was only 16 vs 64 hours,
        # so a grace regression to 1 day slipped through uncaught.
        row("j", "OPEN", 4.50, 0.24, "2026-10-29T13:00"),
        row("k", "OPEN", 4.50, 0.24, "2026-10-29T11:00"),
        # L5 round 15 self-audit: an EXACT horizon-limit anchor —
        # exactly now+14 days is still protected, a minute after that
        # is not.
        row("l", "OPEN", 4.50, 0.24, "2026-11-14T12:00"),
        row("m", "OPEN", 4.50, 0.24, "2026-11-14T12:01"),
    ]
    kept, n = _purge_bogus(rows, {"b"}, now)
    assert n == 6, n
    assert [r["bet_id"] for r in kept] == ["b", "c", "d", "e", "g",
                                           "j", "l"], kept


def test_build_end_to_end_sandbox():
    # The top blind spot of round 15 group D: build() was never
    # called by the suite — only its units. A temporary TA/PRED sandbox:
    # (1) empty fixtures -> rc 1 and model_markets is not written;
    # (2) old best_bets containing a non-numeric corrupt OPEN row ->
    # build does NOT crash (F1 on the real path) and the corrupt row
    # is purged from the result file, the healthy row survives.
    import csv
    import shutil
    import tempfile

    import ta_model as tm

    td = tempfile.mkdtemp()
    saved = (tm.TA, tm.PRED)
    try:
        ta = os.path.join(td, "ta")
        os.makedirs(ta)
        pred = os.path.join(td, "preds.csv")
        tm.TA, tm.PRED = ta, pred
        with open(os.path.join(ta, "fixtures.csv"), "w") as f:
            f.write("game_id,date,time,home,away,league\n")
        with open(pred, "w") as f:
            f.write("div,date,home,away,lam_h,lam_a,ph_dc,pd_dc,pa_dc\n")
        assert tm.build() == 1
        assert not os.path.exists(os.path.join(ta, "model_markets.csv"))

        with open(os.path.join(ta, "fixtures.csv"), "w") as f:
            f.write("game_id,date,time,home,away,league\n")
            f.write("999,2027-06-01,20:00,Alpha,Beta,Test League\n")
        with open(pred, "w") as f:
            f.write("div,date,home,away,lam_h,lam_a,ph_dc,pd_dc,pa_dc\n")
            f.write("E0,2027-06-01,Alpha,Beta,1.5,1.0,0.45,0.28,0.27\n")
        base = {c: "" for c in tm.BET_COLS}
        with open(os.path.join(ta, "best_bets.csv"), "w",
                  newline="") as f:
            w = csv.DictWriter(f, fieldnames=tm.BET_COLS)
            w.writeheader()
            w.writerow(dict(base, bet_id="1|OU|2.5|Over",
                            game_id="1", status="OPEN", price="",
                            p_market="",
                            kickoff_utc="2027-06-01T20:00"))
            w.writerow(dict(base, bet_id="2|OU|2.5|Over",
                            game_id="2", status="OPEN", price="2.00",
                            p_market="0.40",
                            kickoff_utc="2027-06-01T20:00"))
        assert tm.build() == 0
        rows = tm.read_csv(os.path.join(ta, "best_bets.csv"))
        assert [r["bet_id"] for r in rows] == ["2|OU|2.5|Over"], rows
    finally:
        tm.TA, tm.PRED = saved
        shutil.rmtree(td, ignore_errors=True)


def test_prematch_kickoff_predicates():
    # D12-10/round 13: the cup + league-corner prematch filter predicates
    # were extracted from the loaders so they are unit-testable (this code area
    # produced findings in two consecutive audit rounds).
    from datetime import date, datetime

    from model_corners_v3 import _kickoff_in_future
    from predict_cups import _fixture_still_open

    now = datetime(2026, 10, 31, 19, 0)
    d = date(2026, 10, 31)
    assert _fixture_still_open(d, "20:00", now) is True
    assert _fixture_still_open(d, "18:00", now) is False
    assert _fixture_still_open(d, "19:00", now) is False  # exactly kickoff
    assert _fixture_still_open(d, "", now) is True        # empty time
    assert _fixture_still_open(d, "xx", now) is True      # corrupt time
    assert _fixture_still_open(d, None, now) is True

    assert _kickoff_in_future(datetime(2026, 10, 31, 20, 0), now) is True
    assert _kickoff_in_future(datetime(2026, 10, 31, 18, 0), now) is False
    assert _kickoff_in_future(datetime(2026, 10, 31, 19, 0), now) is False


def _shadow_env(pred_status):
    """Stub all run_daily_shadow steps for gate tests.

    Returns (the shadow module, the recorded call list, restore).
    The same sys.modules stub pattern as _refresh_env.
    """
    import types

    import run_daily_shadow as sh

    calls = []

    def rec(name):
        def f(*a, **k):
            calls.append(name)
        return f

    saved = {}

    def stub(name, **attrs):
        saved[name] = sys.modules.get(name)
        m = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(m, k, v)
        sys.modules[name] = m

    stub("predict_upcoming_refactored",
         generate_predictions=lambda: calls.append("pred") or
         {"status": pred_status, "n_output_rows": 10})
    stub("predict_cups",
         main=lambda: {"n_gol": 0, "n_corner": 0, "status": "ok"})
    stub("ta_model", grade=rec("ta_grade"),
         build=lambda: calls.append("ta_build") or 0)
    orig_run_py = sh._run_py
    orig_age = sh._fixtures_age_h
    orig_archive = sh._archive_snapshots
    sh._archive_snapshots = lambda: calls.append("archive") or {
        "date": "2026-10-31", "archived": [], "kept": [], "skipped": []}

    class _R:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def fake_run_py(script, *args):
        calls.append(f"py:{script}")
        return _R()

    sh._run_py = fake_run_py
    sh._fixtures_age_h = lambda: 1.0
    # The corner-file freshness check compares mtime with the
    # step start time: make the corner file look freshly written.
    orig_getmtime = os.path.getmtime

    def fake_getmtime(p):
        if str(p).endswith("predictions_corners_upcoming.csv"):
            import time as _t
            return _t.time()
        return orig_getmtime(p)

    os.path.getmtime = fake_getmtime

    def restore():
        sh._run_py = orig_run_py
        sh._fixtures_age_h = orig_age
        sh._archive_snapshots = orig_archive
        os.path.getmtime = orig_getmtime
        for name, mod in saved.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod

    return sh, calls, restore


def _run_shadow(sh):
    import contextlib
    import io

    buf = io.StringIO()
    code = None
    with contextlib.redirect_stdout(buf):
        try:
            sh.main()
        except SystemExit as e:
            code = e.code
    return code, buf.getvalue()


def test_shadow_gate_skips_consumers_when_predictions_fail():
    # The pred_ok gate (GPT audit B) never had an integration test:
    # the PR #32 sandbox was manual and is gone. A failed prediction -> all
    # prediction consumers are skipped, no archive is made, the run exits 1;
    # prediction-independent steps (corners/cups/TA sync/TA grading)
    # keep running.
    sh, calls, restore = _shadow_env("error")
    try:
        code, _out = _run_shadow(sh)
    finally:
        restore()
    assert code == 1, code
    for skipped in ("ta_build", "archive"):
        assert skipped not in calls, (skipped, calls)
    for ran in ("py:model_corners_v3.py", "ta_grade", "py:ta_scrape.py",
                "py:grade_new_markets.py"):
        assert ran in calls, (ran, calls)


def test_shadow_gate_runs_all_consumers_on_success():
    # The success path: all consumers run, including the daily ta_model
    # build BEFORE the snapshot archive.
    sh, calls, restore = _shadow_env("success")
    try:
        code, _out = _run_shadow(sh)
    finally:
        restore()
    assert code is None, code
    for ran in ("pred", "ta_build", "archive",
                "py:grade_new_markets.py"):
        assert ran in calls, (ran, calls)
    assert calls.index("ta_build") < calls.index("archive"), calls


def test_shadow_ta_build_rc_failure_marks_run_failed():
    # A14-2: build() returns 1 (ta/fixtures.csv empty) without
    # writing model_markets — the shadow must mark the run failed, not
    # print done. The pipeline still continues to the archive, per
    # its step design.
    sh, calls, restore = _shadow_env("success")
    try:
        sys.modules["ta_model"].build = lambda: 1
        code, out = _run_shadow(sh)
    finally:
        restore()
    assert code == 1, code
    assert "[13/15] FAILED ta_model build" in out, out
    assert "archive" in calls, calls


def test_shadow_product_status_stacked_failure():
    # The corners/cups/ta_sync per-product status used to be computed from the
    # `failed == _f0` delta: if the run had ALREADY failed at an earlier step,
    # those steps' failures were recorded OK in the run_status JSON
    # (the FAILED rows printed and the exit code stayed right — only the JSON
    # was wrong). Now a local flag per step. This test stacks
    # failures: the prediction fails first, then corners (rc 1), cups
    # (failed status), and ta_sync (rc 1) also fail — all three JSON
    # statuses must be FAILED.
    sh, calls, restore = _shadow_env("error")
    try:
        class _R1:
            returncode = 1
            stdout = ""
            stderr = "boom"

        class _R0:
            returncode = 0
            stdout = "ok"
            stderr = ""

        def fake_run_py(script, *args):
            calls.append(f"py:{script}")
            if script in ("model_corners_v3.py", "ta_scrape.py"):
                return _R1()
            return _R0()

        sh._run_py = fake_run_py
        sys.modules["predict_cups"].main = lambda: {
            "n_gol": 0, "n_corner": 0, "status": "failed"}
        code, out = _run_shadow(sh)
    finally:
        restore()
    assert code == 1, code
    for name in ("corners", "cups", "ta_sync"):
        st = sh.PRODUCT_STATUS[name]["status"]
        assert st == "FAILED", (name, sh.PRODUCT_STATUS)
    banner = [ln for ln in out.splitlines()
              if ln.startswith("# FAILED PRODUCTS:")]
    assert banner, out[-2000:]
    for name in ("corners", "cups", "ta_sync"):
        assert name in banner[0], banner


def test_shadow_prints_archive_skipped():
    # D16-4: the skipped-file print branch in the archive step was
    # covered by no test (all gate stubs return an archive result
    # without "skipped"). Swap the archive stub after _shadow_env
    # and assert its warning row appears in the run output.
    sh, calls, restore = _shadow_env("success")
    try:
        sh._archive_snapshots = (
            lambda: {"date": "2026-10-31", "archived": [], "kept": [],
                     "skipped": ["predictions_upcoming.csv"]})
        code, out = _run_shadow(sh)
    finally:
        restore()
    assert code is None, code
    assert "file skipped (different date generation)" in out, out
    assert "predictions_upcoming.csv" in out, out


def test_shadow_fallback_flagged_when_refresh_raises_mid_loop():
    # Round 13: the refresh dies mid-loop after one league was written
    # from the disk fallback -> the run is still marked failed and the league named,
    # even though the A12-2 success path is not reached. Per-league sources are read
    # from refresh_fixtures.LAST_SOURCES.
    import types

    sh, calls, restore = _shadow_env("success")
    try:
        rf = types.ModuleType("refresh_fixtures")

        def _boom():
            raise RuntimeError("network dies mid-loop")

        rf.main = _boom
        rf.LAST_SOURCES = {"E0": "fallback disk (boom)"}
        saved_rf = sys.modules.get("refresh_fixtures")
        sys.modules["refresh_fixtures"] = rf
        ages = iter([20.0, 20.0])
        sh._fixtures_age_h = lambda: next(ages, 20.0)
        try:
            code, out = _run_shadow(sh)
        finally:
            if saved_rf is None:
                sys.modules.pop("refresh_fixtures", None)
            else:
                sys.modules["refresh_fixtures"] = saved_rf
    finally:
        restore()
    assert code == 1, code
    assert "pred" in calls, calls  # prediction keeps running (age <= 48h)
    assert "E0" in out and "fallback" in out, out[-2000:]


def test_corner_stats_window_golden():
    # D12-1: the served corner functions were never touched by tests.
    # Golden values are computed from the current implementation on fixed
    # synthetic history — any formula change must hit this test
    # deliberately.
    from datetime import date

    import model_corners_v3 as mc

    games = [("A", "B", 6, 4, 12, 9, date(2026, 1, 28)),
             ("C", "A", 5, 5, 10, 11, date(2026, 1, 21)),
             ("B", "C", 7, 3, 14, 8, date(2026, 1, 10))]
    bh, ba, bmu, r_base, L = mc.stats_window(games, date(2026, 1, 31))
    assert abs(bh - 5.990688) < 1e-5, bh
    assert abs(ba - 4.009312) < 1e-5, ba
    assert abs(L - 10.662552) < 1e-5, L
    # Empty window: zeros, not ZeroDivisionError.
    assert mc.stats_window([], date(2026, 1, 31)) == (0.0,) * 5
    mu = mc.mu_cs({"base_h": 5.2, "base_a": 4.6, "fhp": 1.1,
                   "fhc": 0.9, "fap": 1.05, "fac": 0.95}, 0.15)
    assert abs(mu - 9.795578) < 1e-5, mu
    pmf = mc.pmf_k(10.4, 8.0)
    assert abs(sum(pmf) - 1.0) < 1e-9
    assert abs(sum(pmf[10:]) - 0.525424) < 1e-5


def test_corner_cups_parity_golden():
    # D12-2/B12-3: the cup corner logic duplicates the league logic —
    # lock the shared function (pmf_k results identical byte-for-byte) and
    # the cup mu on fixed synthetic history, so drift on either
    # side is caught.
    from datetime import date

    import model_corners_v3 as mc
    import predict_cups as pc

    assert pc.pmf_k(10.4, 8.0) == mc.pmf_k(10.4, 8.0)
    assert pc.pmf_k(9.1, 5.5) == mc.pmf_k(9.1, 5.5)

    def M(d, h, a, hc, ac, hs, asx):
        return {"div": "E0", "date": d, "home": h, "away": a,
                "hc": hc, "ac": ac, "hs": hs, "as": asx}

    ms = [M(date(2026, 1, 5), "Arsenal", "Chelsea", 7, 3, 15, 9),
          M(date(2026, 1, 12), "Liverpool", "Arsenal", 6, 5, 13, 12),
          M(date(2026, 1, 19), "Chelsea", "Liverpool", 4, 6, 10, 14),
          M(date(2026, 1, 26), "Arsenal", "Liverpool", 8, 4, 16, 11)]
    # The golden is computed at gamma 0,15: an explicit pin (round 13) —
    # without the pin, a committed corner_params.json refit would
    # shift the golden without any formula change and its failure would
    # look like a formula regression.
    saved_gamma = pc._gamma_cache
    pc._gamma_cache = 0.15
    try:
        mu = pc.corner_mu(ms, "Arsenal", "Chelsea", "E0", "E0",
                          date(2026, 2, 1))
    finally:
        pc._gamma_cache = saved_gamma
    assert abs(mu - 10.768281) < 1e-5, mu


def test_feature_rows_do_not_leak_own_result():
    # D12-3: a match's feature row must not depend on
    # that match's own result. Build twice with a different second-match
    # score — the pre-match features for the second match must be identical.
    from datetime import date

    import football_etl
    import features

    def M(d, h, a, yh, ya, ftr):
        return {"div": "E0", "date": d, "season": "2026", "home": h,
                "away": a, "yh": yh, "ya": ya, "ftr": ftr}

    m1 = M(date(2026, 1, 1), "Arsenal", "Chelsea", 3, 0, "H")

    class FakeCache:
        def __init__(self, matches):
            self.matches = matches

    old = football_etl.MatchCache
    try:
        football_etl.MatchCache = lambda: FakeCache(
            [m1, M(date(2026, 1, 8), "Chelsea", "Arsenal", 0, 1, "A")])
        rows_a = features.build_feature_rows()
        football_etl.MatchCache = lambda: FakeCache(
            [m1, M(date(2026, 1, 8), "Chelsea", "Arsenal", 5, 0, "H")])
        rows_b = features.build_feature_rows()
    finally:
        football_etl.MatchCache = old
    feat_keys = ("elo_h", "elo_a", "elo_diff", "form_pts_h",
                 "form_pts_a", "goals_diff_h", "goals_diff_a",
                 "rest_h", "rest_a", "n_played_h", "n_played_a")
    ra, rb = rows_a[1], rows_b[1]
    for k in feat_keys:
        assert ra[k] == rb[k], (k, ra[k], rb[k])
    # And their values really only reflect the first match:
    # Chelsea lost away -> 0 form points, goal difference -3, 1 match.
    assert ra["form_pts_h"] == 0.0
    assert ra["goals_diff_h"] == -3.0
    assert ra["n_played_h"] == 1


def test_fitmodel_stats_come_from_train_only():
    # D12-4: T3 imputation/standardisation is computed ONLY from training data
    # (including its NaN handling) and does not change at prediction time.
    import numpy as np

    from model_features_1x2 import FitModel

    Xtr = np.array([[1.0, 10.0], [3.0, np.nan], [5.0, 30.0],
                    [7.0, 40.0]])
    ytr = np.array([0, 1, 2, 0])
    m = FitModel(Xtr, ytr, epochs=2)
    assert np.allclose(m.med, [4.0, 30.0])          # train median
    imputed = np.array([[1.0, 10.0], [3.0, 30.0], [5.0, 30.0],
                        [7.0, 40.0]])
    assert np.allclose(m.mu, imputed.mean(axis=0))  # mean after imputation
    assert np.allclose(m.sd, imputed.std(axis=0))
    mu0, med0, sd0 = m.mu.copy(), m.med.copy(), m.sd.copy()
    p = m.predict(np.array([[100.0, -50.0]]))
    assert abs(float(p.sum()) - 1.0) < 1e-9
    assert np.array_equal(m.mu, mu0)
    assert np.array_equal(m.med, med0)
    assert np.array_equal(m.sd, sd0)


def test_new_market_name_matching():
    import grade_new_markets as gnm

    assert gnm._names_match("Athletic Bilbao", "Ath Bilbao")
    assert gnm._names_match("Paris SG", "Paris Saint Germain")
    assert gnm._names_match("FC Koln", "1. FC Köln")
    assert gnm._names_match("Arsenal", "Arsenal")
    assert not gnm._names_match("Sheffield United", "Sheffield Wednesday")
    assert not gnm._names_match("Arsenal", "Chelsea")


def test_grade_new_markets_settles_synthetic():
    import csv
    import json
    import tempfile

    import grade_new_markets as gnm

    with tempfile.TemporaryDirectory() as td:
        arch = os.path.join(td, "archive", "2026-11-07")
        os.makedirs(arch)
        with open(os.path.join(arch, "predictions_sot_upcoming.csv"),
                  "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["div", "date", "home", "away", "rec_line",
                        "rec_side", "rec_prob"])
            w.writerow(["E0", "2026-11-07", "Arsenal", "Chelsea",
                        "8.5", "Over", "0.60"])
            w.writerow(["E0", "2999-01-01", "Arsenal", "Chelsea",
                        "8.5", "Over", "0.60"])
        with open(os.path.join(arch, "predictions_cards_upcoming.csv"),
                  "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["div", "date", "home", "away", "rec_line",
                        "rec_side", "rec_prob"])
            w.writerow(["E0", "2026-11-07", "Arsenal", "Chelsea",
                        "3.5", "Under", "0.55"])
        with open(os.path.join(arch, "predictions_corners_1h_upcoming.csv"),
                  "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["div", "date", "home", "away", "rec_line",
                        "rec_side", "rec_prob"])
            w.writerow(["E0", "2026-11-07", "Arsenal", "Chelsea",
                        "4.5", "Over", "0.52"])
        spine = os.path.join(td, "spine.csv")
        with open(spine, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Div", "Date", "HomeTeam", "AwayTeam",
                        "HST", "AST", "HY", "AY"])
            w.writerow(["E0", "2026-11-07", "Arsenal", "Chelsea",
                        "6", "4", "2", "1"])
            w.writerow(["SP1", "2026-11-06", "Ath Bilbao", "Osasuna",
                        "5", "5", "3", "2"])
        # A post-match-date snapshot must not be used: the same SOT row
        # with a different prob in the 2026-11-08 archive (match
        # 2026-11-07) must be ignored, and a match appearing ONLY in the
        # post-date archive (Liverpool-Everton) is not graded.
        arch2 = os.path.join(td, "archive", "2026-11-08")
        os.makedirs(arch2)
        with open(os.path.join(arch2, "predictions_sot_upcoming.csv"),
                  "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["div", "date", "home", "away", "rec_line",
                        "rec_side", "rec_prob"])
            w.writerow(["E0", "2026-11-07", "Arsenal", "Chelsea",
                        "8.5", "Over", "0.99"])
        with open(os.path.join(arch2, "predictions_cards_upcoming.csv"),
                  "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["div", "date", "home", "away", "rec_line",
                        "rec_side", "rec_prob"])
            w.writerow(["E0", "2026-11-07", "Liverpool", "Everton",
                        "3.5", "Over", "0.50"])
        # Alias dedup: the same SP1 match appears as "Ath Bilbao"
        # in the 2026-11-05 archive and "Athletic Bilbao" in the
        # 2026-11-06 archive (both <= the match date) -> one grade row,
        # the last snapshot wins.
        arch0 = os.path.join(td, "archive", "2026-11-05")
        os.makedirs(arch0)
        with open(os.path.join(arch0, "predictions_cards_upcoming.csv"),
                  "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["div", "date", "home", "away", "rec_line",
                        "rec_side", "rec_prob"])
            w.writerow(["SP1", "2026-11-06", "Ath Bilbao", "Osasuna",
                        "3.5", "Over", "0.40"])
        arch1 = os.path.join(td, "archive", "2026-11-06")
        os.makedirs(arch1)
        with open(os.path.join(arch1, "predictions_cards_upcoming.csv"),
                  "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["div", "date", "home", "away", "rec_line",
                        "rec_side", "rec_prob"])
            w.writerow(["SP1", "2026-11-06", "Athletic Bilbao",
                        "Osasuna", "3.5", "Over", "0.50"])
        labels = os.path.join(td, "labels.csv")
        with open(labels, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["div", "season", "date", "home", "away",
                        "fotmob_match_id", "corners_1h_h", "corners_1h_a",
                        "corners_1h_total", "has_1h_corners"])
            w.writerow(["E0", "2026/27", "2026-11-07", "Arsenal",
                        "Chelsea", "1", "2", "2", "4", "1"])
        ledger = os.path.join(td, "ledger")
        old = (gnm.ARCHIVE_DIR, gnm.SPINE_CSV, gnm.LABELS_1H_CSV,
               gnm.LEDGER_DIR, gnm.GRADES_OUT, gnm.SUMMARY_OUT)
        gnm.ARCHIVE_DIR = os.path.join(td, "archive")
        gnm.SPINE_CSV = spine
        gnm.LABELS_1H_CSV = labels
        gnm.LEDGER_DIR = ledger
        gnm.GRADES_OUT = os.path.join(ledger, "new_market_grades.jsonl")
        gnm.SUMMARY_OUT = os.path.join(ledger, "new_market_summary.json")
        try:
            assert gnm.main() == 0
        finally:
            (gnm.ARCHIVE_DIR, gnm.SPINE_CSV, gnm.LABELS_1H_CSV,
             gnm.LEDGER_DIR, gnm.GRADES_OUT, gnm.SUMMARY_OUT) = old
        rows = [json.loads(l) for l in open(
            os.path.join(ledger, "new_market_grades.jsonl"))]
        by = {(r["product"], r["date"]): r for r in rows}
        # Actual total SOT 10 > 8.5 Over -> hit; total cards 3 < 3.5
        # Under -> hit; 1H corner total 4 < 4.5 Over -> lose.
        assert by[("sot", "2026-11-07")]["status"] == "hit"
        assert by[("sot", "2026-11-07")]["actual"] == 10.0
        # The post-match snapshot (prob 0.99) is ignored: prob stays 0.60.
        assert by[("sot", "2026-11-07")]["prob"] == 0.60
        assert by[("cards", "2026-11-07")]["status"] == "hit"
        assert by[("corners_1h", "2026-11-07")]["status"] == "lose"
        assert by[("sot", "2999-01-01")]["status"] == "pending"
        # A match only in a post-date snapshot is not graded.
        assert not any(r["home"] == "Liverpool" for r in rows)
        # Alias dedup: one SP1 row, the 2026-11-06 snapshot wins,
        # actual total cards 5 > 3.5 Over -> hit.
        sp1 = [r for r in rows if r["div"] == "SP1"]
        assert len(sp1) == 1 and sp1[0]["prob"] == 0.50
        assert sp1[0]["status"] == "hit"
        summary = json.load(open(os.path.join(
            ledger, "new_market_summary.json")))["products"]
        assert summary["sot"]["settled"] == 1
        assert summary["sot"]["pending"] == 1
        assert summary["cards"]["predictions"] == 2
        assert summary["cards"]["settled"] == 2
        assert summary["corners_1h"]["lose"] == 1


def test_goals_halves_poisson_and_shares():
    # model_goals_halves: pure Poisson on the half total + a frozen
    # constant share per side. Over probabilities match the closed-form
    # Poisson formula; half expectations sum back to the
    # FT lambda; rows without a readable lambda are skipped.
    import csv
    import math
    import tempfile

    import model_goals_halves as gh

    assert abs(gh.pois_over(1.0, 0.5) - (1 - math.exp(-1.0))) < 1e-12
    assert abs(gh.pois_over(2.0, 1.5) -
               (1 - math.exp(-2.0) * (1 + 2.0))) < 1e-12
    assert abs(gh.pois_over(3.0, 2.5) -
               (1 - math.exp(-3.0) * (1 + 3.0 + 4.5))) < 1e-12

    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "predictions_upcoming.csv")
        with open(src, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["div", "date", "time", "home", "away",
                        "lam_h", "lam_a"])
            w.writerow(["E0", "2026-11-09", "20:00", "Arsenal",
                        "Chelsea", 2.0, 1.0])
            w.writerow(["E0", "2026-11-09", "20:00", "Rusak",
                        "Baris", "", ""])
        old = gh.GOALS_IN
        gh.GOALS_IN = src
        try:
            rows, skipped = gh.build_rows()
        finally:
            gh.GOALS_IN = old
    assert skipped == 1 and len(rows) == 1, (rows, skipped)
    r = rows[0]
    assert abs(r["exp_goals_1h_home"] - 2.0 * 0.4419) < 0.001
    assert abs(r["exp_goals_1h_away"] - 1.0 * 0.4440) < 0.001
    assert abs(r["exp_goals_1h_total"] +
               r["exp_goals_2h_total"] - 3.0) < 0.002
    ps = [r[f"p_over_1h_{L}"] for L in (0.5, 1.5, 2.5)]
    assert ps[0] > ps[1] > ps[2], ps
    assert abs(ps[0] -
               (1 - math.exp(-r["exp_goals_1h_total"]))) < 0.001


def test_shadow_goal_halves_wiring():
    # Step [9/15] goal halves is a pure prediction consumer:
    # it runs on a successful run and is skipped (SKIPPED) when the league prediction
    # fails — it must not write a split from stale lambdas.
    sh, calls, restore = _shadow_env("success")
    try:
        code, _out = _run_shadow(sh)
    finally:
        restore()
    assert code is None, code
    assert "py:model_goals_halves.py" in calls, calls

    sh, calls, restore = _shadow_env("error")
    try:
        code, out = _run_shadow(sh)
    finally:
        restore()
    assert code == 1, code
    assert "py:model_goals_halves.py" not in calls, calls
    assert "[9/15] SKIPPED goal halves" in out, out


def test_daily_run_step_order_on_success():
    # The daily run is one ordered chain: fixtures -> predictions ->
    # statistical markets -> cups -> results sync/grading -> TA build ->
    # archive -> new-market grading. Pin the observable call order so a
    # refactor cannot silently reorder consumers before producers.
    sh, calls, restore = _shadow_env("success")
    try:
        code, _out = _run_shadow(sh)
    finally:
        restore()
    assert code is None, code
    assert calls == [
        "pred",
        "py:model_corners_v3.py",
        "py:model_sot.py",
        "py:model_sot_halves_share.py",
        "py:model_cards.py",
        "py:model_corners_1h.py",
        "py:model_corners_halves.py",
        "py:model_goals_halves.py",
        "py:ta_scrape.py",
        "ta_grade",
        "ta_build",
        "archive",
        "py:grade_new_markets.py",
    ], calls


def test_daily_run_failure_policy_critical_vs_noncritical():
    # Failure policy: a non-critical market step (SOT) failing records a
    # FAILED product but does not fail the run; a critical step
    # (corners) failing fails the run, and later steps still run.
    class _R:
        stdout = "ok"
        stderr = ""

        def __init__(self, rc):
            self.returncode = rc

    for script, want_code in (("model_sot.py", None),
                              ("model_corners_v3.py", 1)):
        sh, calls, restore = _shadow_env("success")
        try:
            def fake_run_py(s, *args, _fail=script):
                calls.append(f"py:{s}")
                return _R(1 if s == _fail else 0)

            sh._run_py = fake_run_py
            code, _out = _run_shadow(sh)
        finally:
            restore()
        assert code == want_code, (script, code)
        product = "sot" if script == "model_sot.py" else "corners"
        assert sh.PRODUCT_STATUS[product]["status"] == "FAILED"
        assert "archive" in calls, calls
        assert "py:grade_new_markets.py" in calls, calls


def test_full_pipeline_step_order_on_success():
    # The full (weekly refit) run is one ordered chain with dependency
    # gates; pin the observable step order and the completed status.
    import tempfile

    orch, rds = _stub_orchestrator({})
    order = []
    names = ["step_refresh_training_data", "step_check_data",
             "step_build_xg", "step_fit_models", "step_score_upcoming",
             "step_score_corners", "step_integrate_odds",
             "scrape_live_odds", "step_ta_model", "step_predict_cups",
             "step_validation"]
    for nm in names:
        setattr(orch, nm,
                (lambda nm: lambda: order.append(nm)
                 or {"status": "success"})(nm))
    with tempfile.TemporaryDirectory() as td:
        old = rds.BASE
        rds.BASE = td
        try:
            res = orch.run_full_pipeline()
        finally:
            rds.BASE = old
    assert order == names, order
    assert res["status"] == "completed", res
    assert "failed_steps" not in res, res


def test_incremental_run_step_order():
    # The incremental mode scrapes odds, scores, then builds TA markets.
    orch, _rds = _stub_orchestrator({})
    order = []
    for nm in ("scrape_live_odds", "step_score_upcoming",
               "step_ta_model"):
        setattr(orch, nm,
                (lambda nm: lambda: order.append(nm)
                 or {"status": "success"})(nm))
    res = orch.run_incremental()
    assert order == ["scrape_live_odds", "step_score_upcoming",
                     "step_ta_model"], order
    assert res["status"] == "completed", res


def test_daily_run_dispatch_daily_vs_full():
    # One interface: main() with no arguments is the daily chain;
    # main(["--run-all"]) and the other full-run flags go to the
    # full-run CLI. argv=None must never read the process arguments.
    import run_daily_shadow as rds

    calls = []
    old_daily, old_full = rds.run_daily, rds.full_main
    rds.run_daily = lambda: calls.append("daily")
    rds.full_main = lambda argv: calls.append(("full", argv))
    try:
        rds.main()
        rds.main([])
        rds.main(["--run-all"])
        rds.main(["--status"])
    finally:
        rds.run_daily, rds.full_main = old_daily, old_full
    assert calls == ["daily", "daily", ("full", ["--run-all"]),
                     ("full", ["--status"])], calls


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items())
           if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"{len(fns)} unit tests passed")
