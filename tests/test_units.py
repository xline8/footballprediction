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
    # garis bulat: total == line -> push (kedua sisi)
    assert settle_ou(3, 3.0, "Over") == "push"
    assert settle_ou(3, 3.0, "Under") == "push"
    assert settle_ou(4, 3.0, "Over") == "hit"


# ------------------------------------------------- audit ronde 7

def test_cur_season_label_is_month_aware():
    from datetime import date as _date

    from pipeline_orchestrator import PipelineOrchestrator
    f = PipelineOrchestrator._cur_season_label
    assert f(_date(2026, 10, 30)) == "2026/27"
    assert f(_date(2027, 1, 15)) == "2026/27"   # versi lama: "2027/28"
    assert f(_date(2027, 6, 30)) == "2026/27"
    assert f(_date(2027, 7, 1)) == "2027/28"


def test_clean_stats_counts_per_division():
    import tempfile

    from pipeline_orchestrator import PipelineOrchestrator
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

    import pipeline_orchestrator as po
    orch = po.PipelineOrchestrator.__new__(po.PipelineOrchestrator)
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
    return orch, po


def test_pipeline_gates_dependents_on_failed_refresh():
    import tempfile

    orch, po = _stub_orchestrator(
        {"step_refresh_training_data": {"status": "failed"}})
    with tempfile.TemporaryDirectory() as td:
        old = po.BASE_DIR
        po.BASE_DIR = td
        try:
            res = orch.run_full_pipeline()
        finally:
            po.BASE_DIR = old
        with open(os.path.join(td, "last_full_pipeline.json"),
                  encoding="utf-8") as f:
            import json
            rec = json.load(f)
    assert res["status"] == "failed"
    assert res["xg"]["status"] == "skipped"
    assert res["scoring"]["status"] == "skipped"
    assert res["ta_model"]["status"] == "success"  # TA independen
    assert rec["status"] == "failed" and rec["failed_steps"] == ["refresh"]


def test_pipeline_gates_scoring_on_partial_xg_only():
    orch, po = _stub_orchestrator(
        {"step_build_xg": {"status": "partial"}})
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        old = po.BASE_DIR
        po.BASE_DIR = td
        try:
            res = orch.run_full_pipeline()
        finally:
            po.BASE_DIR = old
    assert res["scoring"]["status"] == "skipped"
    assert res["model"]["status"] == "success"       # fit tak butuh xg step
    # Corner model TIDAK mengonsumsi output scoring liga — inputnya
    # produk refresh (histori laga, fixture, params terfit) — jadi ia
    # tetap jalan saat rantai scoring terblokir xG parsial. (PR #38
    # sempat menggantungkannya ke scoring berdasar premis yang salah;
    # audit ronde 17 mengembalikannya.)
    assert res["corner_model"]["status"] == "success"
    assert res["status"] == "failed"                  # partial = gagal


def test_pipeline_soft_partial_model_and_odds():
    import json
    import tempfile

    orch, po = _stub_orchestrator(
        {"step_fit_models": {"status": "partial"},
         "step_integrate_odds": {"status": "partial"}})
    with tempfile.TemporaryDirectory() as td:
        old = po.BASE_DIR
        po.BASE_DIR = td
        try:
            res = orch.run_full_pipeline()
        finally:
            po.BASE_DIR = old
        with open(os.path.join(td, "last_full_pipeline.json"),
                  encoding="utf-8") as f:
            rec = json.load(f)
    # Partial lunak: scoring tetap jalan, run tidak gagal,
    # tapi partial-nya tercatat di hasil dan di file status.
    assert res["scoring"]["status"] == "success"
    assert res["status"] == "completed"
    assert sorted(res["partial_steps"]) == ["model", "odds"]
    assert rec["failed_steps"] == []
    assert sorted(rec["partial_steps"]) == ["model", "odds"]


def test_pipeline_exception_step_is_named():
    import json
    import tempfile

    orch, po = _stub_orchestrator({})

    def boom():
        raise RuntimeError("data hilang")

    orch.step_check_data = boom
    with tempfile.TemporaryDirectory() as td:
        old = po.BASE_DIR
        po.BASE_DIR = td
        try:
            res = orch.run_full_pipeline()
        finally:
            po.BASE_DIR = old
        with open(os.path.join(td, "last_full_pipeline.json"),
                  encoding="utf-8") as f:
            rec = json.load(f)
    assert res["status"] == "failed"
    assert res["error_step"] == "data"
    assert rec["failed_steps"] == ["data"]
    assert rec["error_step"] == "data" and "data hilang" in rec["error"]


def test_cups_step_honors_inner_failed_status():
    import types

    import pipeline_orchestrator as po

    fake = types.ModuleType("predict_cups")
    fake.main = lambda: {"status": "failed", "n_gol": 0, "n_corner": 0,
                         "n_fixtures": 3}
    old = sys.modules.get("predict_cups")
    sys.modules["predict_cups"] = fake
    try:
        orch = po.PipelineOrchestrator.__new__(po.PipelineOrchestrator)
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
    """Arahkan paths ke tmp + stub modul refresh; kembalikan
    (orchestrator, restore). Untuk tes step_refresh_training_data
    tanpa menyentuh data asli."""
    import types

    import pipeline_orchestrator as po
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

    orch = po.PipelineOrchestrator.__new__(po.PipelineOrchestrator)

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
    # Kegagalan SEBELUM fase backup selesai (di sini _clean_stats
    # raise karena path file bersih berupa direktori) tidak boleh
    # membuat rollback menghapus file raw yang sudah ada: catatan
    # `existed` kini diisi lengkap sebelum try (audit ronde 9).
    import tempfile
    import types

    with tempfile.TemporaryDirectory() as td:
        orch, paths, restore = _refresh_env(td)
        try:
            os.makedirs(paths.DATA_CLEAN)  # direktori -> stats raise
            raws = {}
            for nm in ("E0_2627.csv", "D1_2627.csv"):
                p = os.path.join(paths.RAW_DIR, nm)
                with open(p, "w", encoding="utf-8") as f:
                    f.write(f"RAW-{nm}")
                raws[p] = f"RAW-{nm}"
            r = orch.step_refresh_training_data()
            assert r["status"] == "failed"
            for p, content in raws.items():
                assert os.path.exists(p), f"{p} terhapus rollback"
                with open(p, encoding="utf-8") as f:
                    assert f.read() == content
        finally:
            restore()


def test_refresh_post_commit_failure_is_a_step_result():
    # reload_data raise SETELAH data ter-commit: langkah harus
    # mengembalikan failed dengan committed=True, bukan melempar
    # exception keluar langkah (audit ronde 9).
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
            import pipeline_orchestrator as po
            for slug in po.XG_SLUGS:
                with open(os.path.join(paths.XGRAW, f"{slug}_2026.json"),
                          "w", encoding="utf-8") as f:
                    f.write("[1, 2]")

            def _clean():
                with open(paths.DATA_CLEAN, "w", encoding="utf-8") as f:
                    f.write(grown)
                return {}

            sys.modules["clean"].clean = _clean

            def boom():
                raise RuntimeError("loader rusak")

            orch.loader = types.SimpleNamespace(reload_data=boom)
            r = orch.step_refresh_training_data()
            assert r["status"] == "failed" and r["committed"] is True
            with open(paths.DATA_CLEAN, encoding="utf-8") as f:
                assert f.read() == grown  # data memang ter-commit
        finally:
            restore()


def test_fit_models_rollup_zero_divisions_fails():
    import types
    from collections import defaultdict

    import pipeline_orchestrator as po

    class FakeState:
        def __init__(self, div):
            pass

        def load(self):
            return True

    old_state = po.ModelState
    po.ModelState = FakeState
    try:
        orch = po.PipelineOrchestrator.__new__(po.PipelineOrchestrator)
        orch.loader = types.SimpleNamespace(
            get_matches_by_div=lambda div: [])
        orch.stats = defaultdict(int)
        r = orch.step_fit_models()
        assert r["status"] == "failed"
    finally:
        po.ModelState = old_state


def test_load_fixtures_drops_results_and_started_matches():
    # Loader liga hanya boleh memuat fixture prematch (audit GPT
    # 2026-10-31, A): laga selesai (isResult) dan laga yang kickoff
    # UTC-nya sudah tercapai pada tanggal yang sama harus gugur.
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
        item(now + timedelta(days=2), False, 1),   # masa depan: lolos
        item(now + timedelta(days=2), True, 2),    # sudah selesai: gugur
        item(now - timedelta(hours=1), False, 3),  # kickoff lewat: gugur
        item(now - timedelta(days=1), False, 4),   # kemarin: gugur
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
    # State yang di-fit atas data yang kemudian berubah (koreksi skor /
    # xG) harus dianggap basi lewat fingerprint (audit GPT, C).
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
            st.data_fp = "fingerprint-lama"
            assert st.data_stale() is True
            assert st.needs_fit([("Arsenal", "Chelsea")], None) is True
            # roundtrip save/load mempertahankan cap fingerprint
            st.data_fp = model_state.current_data_fingerprint()
            st.updated_at = "2026-10-31T00:00:00"
            st.save()
            st2 = model_state.ModelState("E0")
            assert st2.load() is True
            assert st2.data_fp == st.data_fp
        finally:
            model_state.CACHE_DIR = old


def test_refresh_clean_violations_block_commit():
    # violations dari clean() adalah gerbang pra-commit (audit GPT, D):
    # data cacat -> langkah gagal dan file bersih lama dipulihkan,
    # bukan ter-commit.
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
            import pipeline_orchestrator as po
            for slug in po.XG_SLUGS:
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
                assert f.read() == before  # rollback, bukan commit
        finally:
            restore()


def test_ta_parse_keeps_raw_status():
    # Status mentah AET/PEN dipertahankan walau status kanonis tetap FT
    # (audit GPT, E) — bukti untuk audit settlement 90 menit berikutnya.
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
    # Umur fixture dinilai dari file liga paling basi (audit GPT, G).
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
    # A12-1: cap fingerprint PR #32 menunjuk xg_matches.csv di root
    # proyek — file yang tidak pernah dibaca fit — sehingga komponen
    # xG permanen "absent". Tes ini mengunci path ke lokasi yang
    # benar-benar dikonsumsi: gol di root, xG di folder XGRAW (lokasi
    # yang sama yang dibaca features.py).
    import model_state
    from paths import BASE as _BASE, XGRAW as _XGRAW

    by_label = dict(model_state._FP_FILES)
    assert by_label["all_matches_clean.csv"] == os.path.join(
        _BASE, "all_matches_clean.csv")
    assert by_label["xg_matches.csv"] == os.path.join(
        _XGRAW, "xg_matches.csv")
    # Bila file xG nyata ada di mesin ini, komponennya tidak boleh
    # "absent" — inilah persis kegagalan yang lolos di PR #32.
    if os.path.exists(by_label["xg_matches.csv"]):
        fp = model_state.current_data_fingerprint()
        assert "xg_matches.csv:absent" not in fp, fp


def test_fingerprint_flips_on_xg_only_change():
    # Revisi xG-saja (tanpa perubahan gol) harus membatalkan cache:
    # fingerprint berubah dan data_stale() menyala.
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
    # B12-1: laga favorit kuat (Barcelona vs Alaves, angka audit ronde
    # 12). Matriks mentah di lambda DC sudah cocok dengan target dalam
    # 0,003; kalibrasi lama berakhir di total gol 7,81 dan BTS Yes
    # 0,8968. Pagar harus memakai matriks mentah dan menandainya.
    import ta_model as tm

    m, fell_back = tm.calibrate(2.957, 0.851, 0.7952, 0.1303, 0.0745)
    assert fell_back is True
    bts = tm.market_probs(m, "BTS")["Yes"][0]
    assert bts < 0.60, bts
    ph, pd, pa = tm.outcomes(m)
    assert max(abs(ph - 0.7952), abs(pd - 0.1303), abs(pa - 0.0745)) < 0.005


def test_calibrate_keeps_converged_result():
    # Laga seimbang: kalibrasi yang konvergen ke target tidak boleh
    # diganggu pagar.
    import ta_model as tm

    m, fell_back = tm.calibrate(1.60, 1.10, 0.50, 0.27, 0.23)
    assert fell_back is False
    ph, pd, pa = tm.outcomes(m)
    assert max(abs(ph - 0.50), abs(pd - 0.27), abs(pa - 0.23)) < 0.005


def test_refresh_returns_per_league_source():
    # A12-2 + rantai sumber 2026-11-03: pemanggil harus bisa
    # membedakan konten segar dari fallback disk — main()
    # mengembalikan {div: sumber}. Rantai sekarang: FotMob ->
    # TipsterArea -> Understat -> disk. Stub FotMob mati total di
    # tes ini, jadi E0 segar dari TA, SP1 segar dari Understat
    # (TA stub gagal), sisanya fallback disk. Semantik A12-2 tidak
    # berubah: hanya string sumber segar yang bertambah.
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
            raise RuntimeError("TA mati (stub tes)")

        def fake_fetch(slug):
            if slug == "La_liga":
                return [{"datetime": "2099-01-01 20:00:00",
                         "h": {"title": "A"}, "a": {"title": "B"}}]
            raise RuntimeError("sumber mati (stub tes)")

        def fake_fotmob(slug):
            raise RuntimeError("FotMob mati (stub tes)")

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
    assert "TA mati" in srcs["I1"] and "sumber mati" in srcs["I1"], srcs
    assert "FotMob mati" in srcs["I1"], srcs


def test_fetch_season_chain_prefers_fotmob():
    # Rantai musim utk refit: FotMob dulu, Understat cadangan;
    # label out_src harus menunjuk sumber yang benar-benar sukses.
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
            raise RuntimeError("fotmob jatuh")

        rf.fetch_fotmob = boom
        tag = [None]
        assert rf.fetch_season("EPL", out_src=tag) is rows_us
        assert tag[0] == "understat.com", tag

        rf.fetch = boom
        try:
            rf.fetch_season("EPL")
        except RuntimeError as e:
            assert "fotmob jatuh" in str(e), e  # error pertama diteruskan
        else:
            raise AssertionError("kedua sumber mati harus raise")
    finally:
        rf.fetch_fotmob, rf.fetch = old_fm, old_fetch


def test_fotmob_client_constructs_under_proxy_env():
    # Regresi bug VM 2026-11-03: httpx.Client polos crash mem-parse
    # no_proxy (entri IPv6 berkurung -> Invalid port ':1]') sehingga
    # fetch FotMob mati sebelum request apa pun. _make_client wajib
    # lolos konstruksi di env seperti itu (proxy eksplisit stealth).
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
    # Jalur FotMob di main(): selain file fixtures, dump musim
    # {slug}_2026.json + {slug}_2026_all.json (stok refit) wajib ikut
    # ditulis dari baris musim yang sama.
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
            raise RuntimeError("TA mati (stub tes)")

        def boom_fetch(slug):
            raise RuntimeError("Understat mati (stub tes)")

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
    # Parser halaman tanggal TA -> entri fixture: hanya laga NS liga
    # yang benar; laga FT dan liga lain gugur; template file lama
    # dipertahankan (id sama), datetime+numbers diganti dari TA.
    # "Parma" (TA) harus ketemu "Parma Calcio 1913" (title file).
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
    # Aturan jendela merge: TA menang untuk pasangan yang sama
    # (termasuk koreksi laga yang di file lama bertanggal SEBELUM
    # jendela), entri dalam jendela tanpa konfirmasi TA dibuang,
    # masa lalu + luar jendela dipertahankan.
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
    assert dropped == 1, dropped  # hanya Uncon-Firmed yang dibuang
    conf = [e for e in merged if e["h"]["title"] == "Conf"][0]
    assert conf.get("numbers") == {"marker": "dari-ta"}, conf
    pairs = [(e["h"]["title"], e["a"]["title"]) for e in merged]
    assert len(pairs) == len(set(pairs)), pairs  # tak ada duplikat


def test_ta_unmapped_names_and_pairs_are_skipped():
    # Tim tak dikenal dan pasangan yang tak ada templatenya harus
    # dilewati + dilaporkan, tidak ditebak masuk file.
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
    games = [game("atalanta", "tim fiktif"),      # nama tak terpetakan
             game("atalanta", "inter milan")]     # pasangan tak ada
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
    assert any("nama tak terpetakan" in u for u in unmapped), unmapped
    assert any("pasangan tak ada" in u for u in unmapped), unmapped


def test_ta_empty_window_fails_when_old_has_window_entries():
    # Halaman TA kosong untuk satu liga tidak boleh menghapus jadwal
    # liga itu: fetch_tipsterarea harus raise (rantai jatuh ke
    # Understat/disk). Bila file lama memang tak punya entri
    # jendela, hasil kosong sah.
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
            raise AssertionError("harus raise bila TA kosong & "
                                 "file lama punya entri jendela")
        merged, unmapped = rf.fetch_tipsterarea(
            "Serie_A", [], [], date(2026, 11, 2))
        assert merged == [] and unmapped == []
    finally:
        rf._ta_window_games = old_games
        rf._PAGE_CACHE.clear()


def test_ta_window_stops_at_stub_horizon():
    # Halaman stub (200 tanpa blok laga) = tanggal di luar horizon
    # terbit TA: jendela efektif berhenti di hari sebelumnya, BUKAN
    # kegagalan. Stub di hari ini = kegagalan; error jaringan =
    # kegagalan. (Kejadian nyata 2026-11-02: TA baru menerbitkan
    # s/d +3 hari; halaman +4/+5 stub 4,9 KB.)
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
            raise AssertionError("stub di hari ini harus raise")

        def boom(url, cache_name=None):
            raise RuntimeError("jaringan mati (stub tes)")

        ta_scrape.fetch = boom
        rf._PAGE_CACHE.clear()
        try:
            rf._ta_window_games(date(2026, 11, 2))
        except RuntimeError:
            pass
        else:
            raise AssertionError("kegagalan jaringan harus raise")
    finally:
        ta_scrape.fetch = old_fetch
        rf._PAGE_CACHE.clear()


def test_numbers_for_matches_real_fixture_entries():
    # Blok numbers diturunkan dari tiga entri nyata file fixture
    # (WIB = UTC+7 untuk komponen jam dinding, dateTime tetap UTC).
    import refresh_fixtures as rf

    n = rf._numbers_for("2026-11-02 20:00:00")  # Newcastle v Everton
    assert n == {"dateTime": "2026-11-02T20:00:00.000Z", "year": 2026,
                 "month": 11, "week": 45, "day": 3, "hours": "03",
                 "minutes": "00"}, n
    n = rf._numbers_for("2026-11-01 14:00:00")  # Atalanta v Parma (lama)
    assert (n["week"], n["day"], n["hours"], n["minutes"]) == \
        (44, 1, "21", "00"), n
    n = rf._numbers_for("2026-10-31 19:45:00")  # Lorient v Brest (lama)
    assert (n["month"], n["week"], n["day"], n["hours"], n["minutes"]) == \
        (11, 44, 1, "02", "45"), n


def test_save_date_page_persists_status_raw():
    # C12-2 + A12-5: status_raw tersimpan di fixtures.csv DAN
    # results.csv; pengisian status_raw belakangan (skor sama)
    # tetap memicu tulis ulang baris hasil.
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
    # C12-1: ejaan Understat dan TipsterArea untuk klub yang sama
    # harus bertemu di kunci yang sama.
    from refresh_fixtures import _ta_key_name

    assert _ta_key_name("FC Cologne") == _ta_key_name("FC Koln")
    assert _ta_key_name("Internazionale") == _ta_key_name("Inter Milan")
    assert _ta_key_name("Stade Rennais") == _ta_key_name("Rennais")
    assert _ta_key_name("Nottingham Forest") == _ta_key_name("Nottingham")
    assert _ta_key_name("RasenBallsport Leipzig") == \
        _ta_key_name("RB Leipzig")
    # Klub berbeda tidak boleh terlipat jadi satu.
    assert _ta_key_name("FC Cologne") != _ta_key_name("RB Leipzig")


def test_merge_bets_refreshes_open_rows_only():
    # Ronde 13 (MEDIUM siklus hidup best_bets): bet_id yang terbit
    # lagi memperbarui baris OPEN-nya; baris settle tidak berubah;
    # bet baru ditambahkan.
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
    assert r1["created_at"] == "T0", r1  # tanggal buat dipertahankan
    # L13-3: kickoff ikut diperbarui (laga bisa saja ditunda)
    assert r1["kickoff_utc"] == "2026-11-05T20:00", r1
    r2 = by_id["2|OU|2.5|Over"]
    assert r2["p_model"] == 0.5000 and r2["price"] == 2.50, r2
    assert r2["kickoff_utc"] == "2026-11-01T18:00", r2
    assert by_id["3|OU|2.5|Over"]["status"] == "OPEN"


def _undefined_names(path):
    """Nama yang dirujuk di dalam fungsi/kelas tetapi tidak terikat
    di mana pun: bukan lokal/parameter/impor di lingkupnya, bukan
    nama bebas (closure), bukan terikat di level modul, bukan
    builtin. Inilah kelas bug H13-1 (NameError dtf di loader corner):
    nama yatim yang hanya meledak saat jalur file-driven dijalankan,
    tak terlihat oleh tes yang hanya menguji predikatnya."""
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
    # D14-2: sapuan symtable stdlib untuk modul-modul rantai harian —
    # jaring murah bagi kelas bug nama-yatim yang lolos dari seluruh
    # suite di ronde 13 (mutasi H13-1 yang dibuat ulang terdeteksi
    # persis sebagai predict_upcoming:dtf saat audit ronde 14).
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = ["run_daily_shadow.py", "ta_model.py",
            "model_corners_v3.py", "predict_cups.py",
            "refresh_fixtures.py", "ta_scrape.py",
            "predict_upcoming_refactored.py", "grade_new_markets.py",
            "pipeline_orchestrator.py", "api_server.py"]
    for m in mods:
        bad = _undefined_names(os.path.join(root, m))
        assert not bad, (m, bad)


def test_undefined_names_helper_detects_orphans():
    # D15-2: sweep tanpa positive control bisa hijau vakum — bila
    # helper-nya rusak senyap (API symtable berubah, bug walk), tes
    # rantai di atas lolos dengan daftar kosong. Paksa helper
    # membuktikan ia MENANGKAP nama yatim yang diketahui, dan tidak
    # menandai kode yang bersih.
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
    # C14-1: arsip adalah snapshot pra-kickoff untuk grading; rerun
    # pasca-kickoff tidak boleh menimpanya (leg laga yang sudah main
    # lenyap dari snapshot -> tak ter-generate -> ter-pangkas yatim
    # tanpa dinilai). File yang hilang tetap dilengkapi.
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
            # sumber berubah (output pasca-kickoff) + satu file hilang
            with open(os.path.join(src, f1), "w") as f:
                f.write("h\npostkickoff\n")
            dest = os.path.join(arc, "2026-10-30")
            os.remove(os.path.join(dest, f2))
            r2 = mo._archive_snapshots(target_date=date(2026, 10, 30))
            assert r2["archived"] == [f2], r2      # hanya yang hilang
            assert r2["kept"] == [f1], r2
            with open(os.path.join(dest, f1)) as f:
                assert f.read() == "h\nprematch\n"  # tak tertimpa
            # L-2: arsip berisi header saja (run pertama terdegradasi)
            # boleh diperbaiki sumber yang punya baris data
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
    # Residu ronde 17: _load_corner_probs membaca file corner
    # tanpa cek kesegaran; peringatan orchestrator di PR #39
    # tidak menjangkau rantai harian yang memanggil build()
    # langsung. Kini gerbangnya di konsumen ini sendiri — satu
    # muara kedua rantai: file >36 jam diabaikan (pasar corner
    # kosong) dengan peringatan, pasar lain tak tersentuh.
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
            # segar: probabilitas termuat seperti biasa
            probs = ta_model._load_corner_probs()
            key = ("D1", "2027-01-10", "alpha", "beta")
            assert key in probs and probs[key][9.5] == 0.6, probs
            # basi (48 jam): diabaikan total + ada peringatan
            old = _time.time() - 48 * 3600
            os.utime(path, (old, old))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                probs = ta_model._load_corner_probs()
            assert probs == {}, probs
            assert "basi" in buf.getvalue(), buf.getvalue()
            # tepat di bawah ambang (35 jam): tetap termuat
            recent = _time.time() - 35 * 3600
            os.utime(path, (recent, recent))
            assert key in ta_model._load_corner_probs()
            # file tidak ada: kosong, tanpa error (perilaku lama)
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
            raise AssertionError("parameter basi harus ditolak")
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
    # Ronde 17 (M-1 lanjutan): peringatan kesegaran corner di
    # step_ta_model orchestrator. ta_model distub total supaya tes
    # tidak menyentuh data nyata; log ditangkap via monkeypatch.
    import types

    import pipeline_orchestrator as po

    stub = types.ModuleType("ta_model")
    stub.build = lambda: 0
    stub.grade = lambda: None
    old_mod = sys.modules.get("ta_model")
    old_log = po.log
    msgs = []
    po.log = lambda msg, level="INFO": msgs.append((level, msg))
    sys.modules["ta_model"] = stub
    try:
        orch = po.PipelineOrchestrator.__new__(po.PipelineOrchestrator)
        orch._run_results = {"corner_model": {"status": "skipped"}}
        assert orch.step_ta_model()["status"] == "success"
        assert any("TIDAK diperbarui" in m for _, m in msgs), msgs
        msgs.clear()
        orch._run_results = {"corner_model": {"status": "success"}}
        assert orch.step_ta_model()["status"] == "success"
        assert not any("TIDAK diperbarui" in m for _, m in msgs), msgs
        # di luar run_all (tanpa _run_results): diam, tetap sukses
        del orch._run_results
        assert orch.step_ta_model()["status"] == "success"
        assert not any("TIDAK diperbarui" in m for _, m in msgs), msgs
    finally:
        po.log = old_log
        if old_mod is None:
            sys.modules.pop("ta_model", None)
        else:
            sys.modules["ta_model"] = old_mod


def test_atomic_writes_preserve_mode_and_original():
    # D-L1 ronde 17 + L-A1/L-A2: penulisan atomik PR #38 tidak
    # teruji; hasil mkstemp selalu 0600 sehingga mode file lama
    # (0660) hilang pada penulisan atomik pertama, dan fd hasil
    # mkstemp bocor bila os.fdopen yang gagal.
    import stat as _stat
    import tempfile

    import model_corners_v3 as mc
    import model_state as ms

    with tempfile.TemporaryDirectory() as td:
        # helper corner: mode lama dipertahankan, isi terganti utuh
        p = os.path.join(td, "out.csv")
        with open(p, "w") as f:
            f.write("OLD\n")
        os.chmod(p, 0o664)
        mc._atomic_text_write(p, lambda f: f.write("NEW\n"))
        with open(p) as f:
            assert f.read() == "NEW\n"
        # Windows tidak punya mode POSIX (chmod di sana hanya
        # mengatur bit read-only; stat melaporkan 0666), jadi
        # asersi mode persis hanya berlaku di POSIX. CI repo
        # berjalan di Ubuntu.
        if os.name != "nt":
            assert _stat.S_IMODE(os.stat(p).st_mode) == 0o664, oct(
                _stat.S_IMODE(os.stat(p).st_mode))
        # writer meledak di tengah: file asli utuh, nol temp tersisa
        def bad_writer(f):
            f.write("SEBAGIAN")
            raise RuntimeError("mati di tengah")
        with open(p, "w") as f:
            f.write("UTUH\n")
        try:
            mc._atomic_text_write(p, bad_writer)
            raise AssertionError("harus raise")
        except RuntimeError:
            pass
        with open(p) as f:
            assert f.read() == "UTUH\n"
        assert [x for x in os.listdir(td) if x.endswith(".tmp")] == []
        # file baru (belum ada target): mode default 0644, bukan 0600
        p2 = os.path.join(td, "baru.csv")
        mc._atomic_text_write(p2, lambda f: f.write("X\n"))
        if os.name != "nt":
            assert _stat.S_IMODE(os.stat(p2).st_mode) == 0o644
        # ModelState.save: roundtrip + mode default di direktori tmp
        old_dir = ms.CACHE_DIR
        ms.CACHE_DIR = td
        try:
            st = ms.ModelState("E0")
            st.save(force=True)  # instance segar belum punya updated_at
            fp = os.path.join(td, "model_E0.pkl")
            assert os.path.exists(fp), os.listdir(td)
            if os.name != "nt":
                assert _stat.S_IMODE(os.stat(fp).st_mode) == 0o644
            assert ms.ModelState("E0").load() is True
        finally:
            ms.CACHE_DIR = old_dir


def test_api_prediction_missing_columns_and_corner_floats():
    # D-L1 ronde 17: dua perubahan api_server PR #38 (penjaga
    # r.get kolom blend + prob_over float) masuk titik buta API
    # yang memang nol tes. Endpoint dipanggil in-process dengan
    # BASE_DIR diarahkan ke direktori tmp.
    import asyncio
    import json as _json
    import tempfile
    import types

    # api_server memanggil get_loader() di level modul, yang
    # membangun MatchCache dari all_matches_clean.csv — artefak
    # runtime gitignored yang tidak ada di checkout bersih (CI
    # merah di impor ini, bukan di asersinya). Stub data_loader
    # selama impor lalu pulihkan; endpoint yang diuji membaca CSV
    # dari BASE_DIR saja dan tidak menyentuh loader.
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
            # CSV prediksi TANPA kolom blend/ph_dc sama sekali:
            # versi lama KeyError -> 500; kini semua None.
            with open(os.path.join(td, "predictions_upcoming.csv"),
                      "w", newline="") as f:
                f.write("div,date,home,away,pd_dc,pa_dc\n"
                        "D1,2027-01-10,alpha,beta,0.25,0.20\n")
            resp = asyncio.run(api.get_prediction_for_match(
                "D1", "2027-01-10", "alpha", "beta"))
            body = _json.loads(resp.body)
            assert body["ph_dc"] is None and body["pd_dc"] == 0.25, body
            assert body["ph_bl"] is None and "b365h" not in body, body
            # corners: prob_over harus float, bukan string CSV
            with open(os.path.join(td, "predictions_corners_upcoming.csv"),
                      "w", newline="") as f:
                f.write("div,date,home,away,mu_shots_cs,r_cs,rec_line,"
                        "rec_side,recommendation,rec_prob,p_gt_9.5\n"
                        "D1,2027-01-10,alpha,beta,10.1,0.3,9.5,over,"
                        "Over 9.5,0.61,0.61\n")
            resp = asyncio.run(api.get_corner_predictions())
            body = _json.loads(resp.body)
            assert body, "corner kosong"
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
                raise AssertionError("file prediksi hilang harus 503")
            except api.HTTPException as exc:
                assert exc.status_code == 503 and "tidak ada" in exc.detail

            with open(path, "w", newline="") as f:
                f.write("div,date,home,away\nD1,2027-01-10,alpha,beta\n")
            old = _time.time() - 72 * 3600
            os.utime(path, (old, old))
            try:
                api.load_predictions()
                raise AssertionError("file prediksi 72 jam harus 503")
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
    # D-L1 ronde 17: hitungan tim per divisi (fix data_loader PR
    # #38; nilai lama selalu 0) tidak teruji. Cache palsu minimal.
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
    # D16-3: tangkapan UnicodeDecodeError di kedua pembaca arsip
    # (lipatan L3 ronde 15) tidak punya tambat tes — mutasi yang
    # membuangnya tetap hijau. File latin-1 harus diperlakukan
    # tak-berdata / tanpa vonis, bukan meledak.
    import tempfile

    import run_daily_shadow as mo

    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "predictions_upcoming.csv")
        with open(p, "wb") as f:
            f.write("date,home,away\r\n2026-10-30,Montréal,Real\r\n"
                    .encode("latin-1"))
        assert mo._has_data_rows(p) is False


def test_purge_bogus_spares_issued_and_settled_rows():
    # Audit-diri ronde 13: purge harga mustahil tidak boleh membuang
    # baris yang build saat ini terbitkan sendiri (produk > 1,02 di
    # sana = ketidaksepakatan model-pasar yang sah; membuangnya
    # membuat build berikutnya menerbitkan ulang — churn abadi) dan
    # tidak boleh menyentuh riwayat settle.
    from datetime import datetime

    from ta_model import _purge_bogus

    def row(bid, status, price, pmkt, ko):
        return {"bet_id": bid, "status": status, "price": price,
                "p_market": pmkt, "kickoff_utc": ko}

    now = datetime(2026, 10, 31, 12, 0)
    rows = [
        # 1,08, kickoff lewat > 2 hari, bukan terbitan kini: dibuang
        row("a", "OPEN", 4.50, 0.24, "2026-10-28T20:00"),
        # 1,08 tapi diterbitkan build ini -> disimpan
        row("b", "OPEN", 4.50, 0.24, "2026-10-28T20:00"),
        # riwayat settle -> tak pernah dibuang
        row("c", "SETTLED", 4.50, 0.24, "2026-10-28T20:00"),
        # 0,80: wajar
        row("d", "OPEN", 2.00, 0.40, "2026-10-28T20:00"),
        # A14-1: 1,08, berhenti diterbitkan ulang, tapi kickoff masih
        # di masa depan -> posisi masih bisa dinilai, disimpan
        row("e", "OPEN", 4.50, 0.24, "2026-11-05T20:00"),
        # kickoff tak ter-parse -> tanpa pengecualian, dibuang
        row("f", "OPEN", 4.50, 0.24, ""),
        # L-1 audit-diri: kickoff baru lewat 16 jam — hasil mungkin
        # belum tersinkron, grading belum sempat terjadi -> tenggang
        # 2 hari menyimpannya
        row("g", "OPEN", 4.50, 0.24, "2026-10-30T20:00"),
        # F1 ronde 15: price non-numerik -> korup, dibuang (dulu
        # TypeError dan build mati)
        row("h", "OPEN", "", 0.24, "2026-11-05T20:00"),
        # F2 ronde 15: kickoff jauh di masa depan (> 14 hari) tidak
        # memberi pengecualian tenggang -> dibuang
        row("i", "OPEN", 4.50, 0.24, "2027-06-01T20:00"),
        # D15-1 ronde 15: tambat tenggang PERSIS 2 hari — 47 jam
        # yang lalu masih di dalam tenggang (disimpan), 49 jam
        # sudah di luar (dibuang). Apitan lama hanya 16 vs 64 jam,
        # sehingga regresi tenggang ke 1 hari lolos tak tertangkap.
        row("j", "OPEN", 4.50, 0.24, "2026-10-29T13:00"),
        row("k", "OPEN", 4.50, 0.24, "2026-10-29T11:00"),
        # L5 audit-diri ronde 15: tambat batas horizon PERSIS —
        # tepat now+14 hari masih terlindungi, semenit sesudahnya
        # tidak.
        row("l", "OPEN", 4.50, 0.24, "2026-11-14T12:00"),
        row("m", "OPEN", 4.50, 0.24, "2026-11-14T12:01"),
    ]
    kept, n = _purge_bogus(rows, {"b"}, now)
    assert n == 6, n
    assert [r["bet_id"] for r in kept] == ["b", "c", "d", "e", "g",
                                           "j", "l"], kept


def test_build_end_to_end_sandbox():
    # Titik buta teratas grup D ronde 15: build() tidak pernah
    # dipanggil suite — hanya unit-unitnya. Sandbox TA/PRED temporer:
    # (1) fixtures kosong -> rc 1 dan model_markets tidak ditulis;
    # (2) best_bets lama berisi baris OPEN korup non-numerik ->
    # build TIDAK crash (F1 di jalur nyata) dan baris korup
    # ter-purge dari file hasil, baris sehat bertahan.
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
    # D12-10/ronde 13: predikat filter prematch piala + corner liga
    # diekstrak dari loader supaya teruji unit (wilayah kode ini
    # menghasilkan temuan di dua ronde audit berurutan).
    from datetime import date, datetime

    from model_corners_v3 import _kickoff_in_future
    from predict_cups import _fixture_still_open

    now = datetime(2026, 10, 31, 19, 0)
    d = date(2026, 10, 31)
    assert _fixture_still_open(d, "20:00", now) is True
    assert _fixture_still_open(d, "18:00", now) is False
    assert _fixture_still_open(d, "19:00", now) is False  # tepat kickoff
    assert _fixture_still_open(d, "", now) is True        # jam kosong
    assert _fixture_still_open(d, "xx", now) is True      # jam rusak
    assert _fixture_still_open(d, None, now) is True

    assert _kickoff_in_future(datetime(2026, 10, 31, 20, 0), now) is True
    assert _kickoff_in_future(datetime(2026, 10, 31, 18, 0), now) is False
    assert _kickoff_in_future(datetime(2026, 10, 31, 19, 0), now) is False


def _shadow_env(pred_status):
    """Stub semua langkah run_daily_shadow untuk tes gerbang.

    Mengembalikan (modul shadow, daftar panggilan tercatat, restore).
    Pola stub sys.modules yang sama dengan _refresh_env.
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
    # Pemeriksaan kesegaran file corner membandingkan mtime dengan
    # waktu mulai langkah: buat file corner terlihat baru ditulis.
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
    # Gerbang pred_ok (audit GPT B) tidak pernah punya tes integrasi:
    # sandbox PR #32 manual dan hilang. Prediksi gagal -> semua
    # konsumen prediksi dilewati, arsip tidak dibuat, run keluar 1;
    # langkah independen prediksi (corner/piala/sync TA/grading TA)
    # tetap jalan.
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
    # Jalur sukses: semua konsumen jalan, termasuk build ta_model
    # harian SEBELUM arsip snapshot.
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
    # A14-2: build() mengembalikan 1 (ta/fixtures.csv kosong) tanpa
    # menulis model_markets — shadow harus menandai run gagal, bukan
    # mencetak selesai. Pipeline tetap lanjut ke arsip, sesuai
    # desain langkahnya.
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
    # Status per produk corners/cups/ta_sync dulu dihitung dari delta
    # `failed == _f0`: bila run SUDAH gagal di langkah lebih awal,
    # kegagalan langkah-langkah itu tercatat OK di run_status JSON
    # (baris FAILED tercetak dan exit code tetap benar — hanya JSON
    # yang salah). Kini flag lokal per langkah. Tes ini menumpuk
    # kegagalan: prediksi gagal lebih dulu, lalu corner (rc 1), piala
    # (status failed), dan ta_sync (rc 1) ikut gagal — status JSON
    # ketiganya harus FAILED.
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
              if ln.startswith("# PRODUK GAGAL:")]
    assert banner, out[-2000:]
    for name in ("corners", "cups", "ta_sync"):
        assert name in banner[0], banner


def test_shadow_prints_archive_skipped():
    # D16-4: cabang cetak file ter-skip di langkah arsip tidak
    # dicakup tes mana pun (semua stub gerbang mengembalikan hasil
    # arsip tanpa "skipped"). Ganti stub arsip sesudah _shadow_env
    # dan asersi baris peringatannya muncul di output run.
    sh, calls, restore = _shadow_env("success")
    try:
        sh._archive_snapshots = (
            lambda: {"date": "2026-10-31", "archived": [], "kept": [],
                     "skipped": ["predictions_upcoming.csv"]})
        code, out = _run_shadow(sh)
    finally:
        restore()
    assert code is None, code
    assert "file dilewati (generasi tanggal lain)" in out, out
    assert "predictions_upcoming.csv" in out, out


def test_shadow_fallback_flagged_when_refresh_raises_mid_loop():
    # Ronde 13: refresh mati di tengah loop sesudah satu liga ditulis
    # dari fallback disk -> run tetap ditandai gagal dan liga disebut,
    # walau jalur sukses A12-2 tidak tercapai. Sumber per liga dibaca
    # dari refresh_fixtures.LAST_SOURCES.
    import types

    sh, calls, restore = _shadow_env("success")
    try:
        rf = types.ModuleType("refresh_fixtures")

        def _boom():
            raise RuntimeError("jaringan mati di tengah loop")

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
    assert "pred" in calls, calls  # prediksi tetap jalan (umur <= 48j)
    assert "E0" in out and "fallback" in out, out[-2000:]


def test_corner_stats_window_golden():
    # D12-1: fungsi corner yang tersaji tidak pernah tersentuh tes.
    # Nilai golden dihitung dari implementasi saat ini pada histori
    # sintetis tetap — perubahan rumus apa pun harus menabrak tes ini
    # secara sadar.
    from datetime import date

    import model_corners_v3 as mc

    games = [("A", "B", 6, 4, 12, 9, date(2026, 1, 28)),
             ("C", "A", 5, 5, 10, 11, date(2026, 1, 21)),
             ("B", "C", 7, 3, 14, 8, date(2026, 1, 10))]
    bh, ba, bmu, r_base, L = mc.stats_window(games, date(2026, 1, 31))
    assert abs(bh - 5.990688) < 1e-5, bh
    assert abs(ba - 4.009312) < 1e-5, ba
    assert abs(L - 10.662552) < 1e-5, L
    # Jendela kosong: nol, bukan ZeroDivisionError.
    assert mc.stats_window([], date(2026, 1, 31)) == (0.0,) * 5
    mu = mc.mu_cs({"base_h": 5.2, "base_a": 4.6, "fhp": 1.1,
                   "fhc": 0.9, "fap": 1.05, "fac": 0.95}, 0.15)
    assert abs(mu - 9.795578) < 1e-5, mu
    pmf = mc.pmf_k(10.4, 8.0)
    assert abs(sum(pmf) - 1.0) < 1e-9
    assert abs(sum(pmf[10:]) - 0.525424) < 1e-5


def test_corner_cups_parity_golden():
    # D12-2/B12-3: logika corner piala adalah duplikat logika liga —
    # kunci fungsi bersama (pmf_k identik byte-for-byte hasilnya) dan
    # mu piala pada histori sintetis tetap, supaya drift salah satu
    # sisi tertangkap.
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
    # Golden dihitung pada gamma 0,15: pin eksplisit (ronde 13) —
    # tanpa pin, refit corner_params.json yang ter-commit akan
    # menggeser golden tanpa perubahan rumus apa pun dan kegagalannya
    # terlihat seperti regresi rumus.
    saved_gamma = pc._gamma_cache
    pc._gamma_cache = 0.15
    try:
        mu = pc.corner_mu(ms, "Arsenal", "Chelsea", "E0", "E0",
                          date(2026, 2, 1))
    finally:
        pc._gamma_cache = saved_gamma
    assert abs(mu - 10.768281) < 1e-5, mu


def test_feature_rows_do_not_leak_own_result():
    # D12-3: baris fitur sebuah laga tidak boleh bergantung pada
    # hasil laga itu sendiri. Bangun dua kali dengan skor laga kedua
    # yang berbeda — fitur pra-laga untuk laga kedua harus identik.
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
    # Dan nilainya memang hanya mencerminkan laga pertama:
    # Chelsea kalah tandang -> 0 poin form, selisih gol -3, 1 laga.
    assert ra["form_pts_h"] == 0.0
    assert ra["goals_diff_h"] == -3.0
    assert ra["n_played_h"] == 1


def test_fitmodel_stats_come_from_train_only():
    # D12-4: imputasi/standarisasi T3 dihitung HANYA dari data latih
    # (termasuk penanganan NaN-nya) dan tidak berubah saat prediksi.
    import numpy as np

    from model_features_1x2 import FitModel

    Xtr = np.array([[1.0, 10.0], [3.0, np.nan], [5.0, 30.0],
                    [7.0, 40.0]])
    ytr = np.array([0, 1, 2, 0])
    m = FitModel(Xtr, ytr, epochs=2)
    assert np.allclose(m.med, [4.0, 30.0])          # median train
    imputed = np.array([[1.0, 10.0], [3.0, 30.0], [5.0, 30.0],
                        [7.0, 40.0]])
    assert np.allclose(m.mu, imputed.mean(axis=0))  # mean sesudah imputasi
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
        # Snapshot pasca-tanggal-laga tidak boleh dipakai: baris SOT
        # yang sama dengan prob berbeda di arsip 2026-11-08 (laga
        # 2026-11-07) harus diabaikan, dan laga yang HANYA muncul di
        # arsip pasca-tanggal (Liverpool-Everton) tidak dinilai.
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
        # Dedup alias: laga SP1 yang sama muncul sebagai "Ath Bilbao"
        # di arsip 2026-11-05 dan "Athletic Bilbao" di arsip
        # 2026-11-06 (keduanya <= tanggal laga) -> satu baris nilai,
        # snapshot terakhir menang.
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
        # SOT total aktual 10 > 8.5 Over -> hit; kartu total 3 < 3.5
        # Under -> hit; corner 1H total 4 < 4.5 Over -> lose.
        assert by[("sot", "2026-11-07")]["status"] == "hit"
        assert by[("sot", "2026-11-07")]["actual"] == 10.0
        # Snapshot pasca-laga (prob 0.99) diabaikan: prob tetap 0.60.
        assert by[("sot", "2026-11-07")]["prob"] == 0.60
        assert by[("cards", "2026-11-07")]["status"] == "hit"
        assert by[("corners_1h", "2026-11-07")]["status"] == "lose"
        assert by[("sot", "2999-01-01")]["status"] == "pending"
        # Laga yang hanya ada di snapshot pasca-tanggal tidak dinilai.
        assert not any(r["home"] == "Liverpool" for r in rows)
        # Dedup alias: satu baris SP1, snapshot 2026-11-06 menang,
        # total kartu aktual 5 > 3.5 Over -> hit.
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
    # model_goals_halves: Poisson murni pada total babak + porsi
    # konstan beku per sisi. Probabilitas Over cocok dengan rumus
    # Poisson tertutup; ekspektasi babak menjumlah kembali ke
    # lambda FT; baris tanpa lambda terbaca dilewati.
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
    # Langkah [9/15] goal halves adalah konsumen prediksi murni:
    # jalan pada run sukses, dilewati (DILEWATI) saat prediksi liga
    # gagal — tidak boleh menulis pecahan dari lambda basi.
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
    assert "[9/15] DILEWATI goal halves" in out, out


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items())
           if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"{len(fns)} unit tests passed")
