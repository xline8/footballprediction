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
    """Tanggal acuan run: UTC, sama dengan tanggal fixture di seluruh
    pipeline. date.today() lokal bisa berbeda sehari dari tanggal UTC
    fixture (audit ronde 7)."""
    return datetime.now(timezone.utc).date()


class _SkipStep(Exception):
    """Lewati satu langkah tanpa menandai run gagal (dependensi tidak
    terpenuhi — audit GPT 2026-10-31, B)."""


# Status per produk untuk hasil run (audit Codex 2026-11-08, Major 3):
# dulu run bisa berakhir "OK" walau produk non-kritis (SOT, kartu,
# corner 1H, pecahan babak) gagal — monitoring tidak bisa membedakan
# run lengkap dari run parsial. Kini setiap langkah mencatat status
# produknya di sini; di akhir run ditulis ke
# logs/run_status_<tanggal>.json dan produk yang gagal disebut
# namanya di ringkasan akhir, juga saat run tetap exit 0.
PRODUCT_STATUS = {}


def _prod(name, ok, error=None):
    PRODUCT_STATUS[name] = {
        "status": "OK" if ok else "FAILED",
        "error": None if ok else (str(error) if error else "gagal"),
        "detail": str(error) if error else ("ok" if ok else "gagal"),
    }


# Satu file kanonik bila langkah memang menghasilkan satu artefak. Langkah
# agregat (mis. cups/recommendations/archive) sengaja None karena mempunyai
# beberapa output atau tidak menerbitkan produk file tunggal.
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
                print(f"# WARNING: baris manifest gagal dihitung untuk "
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
    """Tulis logs/run_manifest.json (terbaru) + salinan bertanggal,
    atomik, dari keadaan produk yang nyata (audit senior 2026-11-13,
    temuan 8: kontrak produsen->konsumen)."""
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
    """Tulis status per produk ke logs/run_status_<tanggal>.json
    (atomik) dan kembalikan daftar nama produk yang FAILED."""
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
        print(f"# WARNING: status per produk gagal ditulis: {e!r}")
    try:
        _write_run_manifest()
    except Exception as e:
        print(f"# WARNING: run manifest gagal ditulis: {e!r}")
    return failed_products


FIXTURE_SLUGS = ("EPL", "La_liga", "Bundesliga", "Serie_A", "Ligue_1")
FIXTURE_FRESH_H = 12.0        # di bawah ini refresh fixture dilewati
FIXTURE_MAX_STALE_H = 48.0    # di atas ini prediksi tidak boleh jalan


def _fixtures_age_h():
    """Umur (jam) file fixture liga paling basi; inf bila ada yang hilang.
    Chain repo dulu tidak pernah me-refresh atau memeriksa umur fixture
    (audit GPT 2026-10-31, G) — kesegaran hanya datang dari pemanggil
    eksternal."""
    now = time.time()
    ages = []
    for slug in FIXTURE_SLUGS:
        p = os.path.join(BASE, "xg_raw", f"{slug}_2026_fixtures.json")
        if not os.path.exists(p):
            return float("inf")
        ages.append((now - os.path.getmtime(p)) / 3600.0)
    return max(ages)


class _Tee:
    """Duplikasi stdout ke file log: output shadow dulu hanya hidup di
    stdout pemanggil (cron), jadi klaim per langkah (mis. failed_dates
    di log langkah) tidak bisa diverifikasi ulang dari disk (audit ronde 7)."""

    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            try:
                st.write(s)
            except Exception:
                pass
        # Flush semua stream selain stdout asli: tanpa ini log di
        # disk kosong sampai buffer penuh / proses selesai, padahal
        # gunanya justru dibaca saat run masih berjalan.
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

    # [1/15] Kesegaran fixture liga (audit GPT 2026-10-31, G): refresh di
    # dalam chain bila file paling basi melewati ambang, dan jangan
    # jalankan prediksi sama sekali bila fixture tetap terlalu basi —
    # jadwal/postponement basi meracuni semua produk hilir.
    fixtures_ok = True
    try:
        age = _fixtures_age_h()
        if age <= FIXTURE_FRESH_H:
            print(f"[1/15] fixtures: segar ({age:.1f} jam), refresh dilewati")
        else:
            print(f"[1/15] fixtures: umur {age:.1f} jam > "
                  f"{FIXTURE_FRESH_H:.0f} jam — refresh jadwal "
                  f"(TipsterArea/Understat)")
            import refresh_fixtures
            srcs = refresh_fixtures.main() or {}
            age = _fixtures_age_h()
            print(f"[1/15] fixtures: umur sesudah refresh {age:.1f} jam")
            # A12-2: liga yang sumbernya fallback disk TIDAK segar —
            # kontennya dump beku yang mtime-nya baru ditulis ulang,
            # jadi cek umur di bawah tidak boleh membacanya sebagai
            # refresh berhasil. Prediksi tetap jalan di jadwal terakhir
            # yang diketahui (dump memuat semusim penuh), tapi run
            # ditandai gagal supaya sumber yang mati terlihat.
            fb = sorted(d for d, s in srcs.items()
                        if str(s).startswith("fallback"))
            if fb:
                failed = True
                print(f"[1/15] FAILED fixtures: liga {', '.join(fb)} "
                      f"disegarkan dari fallback disk (konten beku), "
                      f"bukan dari sumber segar — run ditandai gagal, "
                      f"prediksi lanjut di jadwal terakhir")
        if age > FIXTURE_MAX_STALE_H:
            fixtures_ok = False
            failed = True
            print(f"[1/15] FAILED fixtures: file fixture basi "
                  f"({age:.1f} jam > {FIXTURE_MAX_STALE_H:.0f} jam) dan "
                  f"refresh tidak memperbaikinya — prediksi dilewati")
    except Exception as e:
        # A12-6: handler ini tidak boleh ikut runtuh — _fixtures_age_h
        # yang gagal stat di sini dulu bisa membunuh shadow sebelum
        # banner kegagalan dan langkah grading. Default inf = basi.
        try:
            age = _fixtures_age_h()
        except Exception:
            age = float("inf")
        # Ronde 13: refresh bisa mati DI TENGAH loop setelah sebagian
        # liga sempat ditulis dari fallback disk — jalur sukses A12-2
        # tidak tercapai, tapi sumber liga yang sempat selesai tercatat
        # di refresh_fixtures.LAST_SOURCES; liga fallback itu tetap
        # harus menandai run gagal dan disebut namanya.
        fb = []
        try:
            import refresh_fixtures as _rf
            fb = sorted(d for d, s in (_rf.LAST_SOURCES or {}).items()
                        if str(s).startswith("fallback"))
        except Exception:
            fb = []
        if fb:
            failed = True
            print(f"[1/15] FAILED fixtures: liga {', '.join(fb)} "
                  f"disegarkan dari fallback disk (konten beku) "
                  f"sebelum refresh gagal ({e!r}) — run ditandai "
                  f"gagal, prediksi lanjut di jadwal terakhir")
        if age > FIXTURE_MAX_STALE_H:
            fixtures_ok = False
            failed = True
            print(f"[1/15] FAILED fixtures: refresh gagal ({e!r}) dan "
                  f"file basi ({age:.1f} jam) — prediksi dilewati")
        elif not fb:
            print(f"[1/15] WARNING fixtures: refresh gagal ({e!r}); "
                  f"lanjut dengan file umur {age:.1f} jam")

    if not fixtures_ok:
        _prod("fixtures", False,
              "file fixture basi dan refresh tidak memperbaikinya")
    elif failed:
        _prod("fixtures", False,
              "sebagian liga disegarkan dari fallback disk (konten beku)")
    else:
        _prod("fixtures", True)

    # pred_ok adalah gerbang konsumen prediksi (audit GPT 2026-10-31, B):
    # dulu kegagalan/partial di [2/15] hanya menandai exit code, sementara
    # konsumen prediksi tetap membaca file sukses run sebelumnya
    # dan archive menyalinnya ke
    # folder tanggal baru — arsip basi itu lalu dinilai grading run
    # berikutnya seolah rekomendasi hari ini.
    pred_ok = False
    if not fixtures_ok:
        print("[2/15] DILEWATI predictions: fixture tidak cukup segar")
    else:
        try:
            from predict_upcoming_refactored import generate_predictions
            res = generate_predictions()
            print(f"[2/15] predictions: {res.get('n_output_rows', 0)} rows "
                  f"(status {res.get('status')})")
            if res.get('t3_status') not in (None, 'ok'):
                print(f"[2/15] PERINGATAN T3: status "
                      f"{res.get('t3_status')} ({res.get('t3_error')}) — "
                      f"kolom T3 kosong; jalur meta tidak dapat dibedakan "
                      f"dari nol sah tanpa baris ini (audit GPT H)")
            if res.get('status') != 'success':
                failed = True
                print(f"[2/15] FAILED predictions: status internal "
                      f"{res.get('status')!r}; konsumen prediksi dilewati, "
                      f"file lama tidak dikonsumsi/diarsipkan")
            else:
                pred_ok = True
        except Exception as e:
            failed = True
            print(f"[2/15] FAILED predictions: {e!r}")
    _prod("predictions", pred_ok,
          None if pred_ok else "prediksi liga tidak sukses pada run ini")

    # Status produk memakai flag lokal _ok (pola langkah 4-8), BUKAN
    # delta terhadap `failed` global: dengan delta, kegagalan langkah
    # ini tercatat OK di run_status bila run sudah gagal lebih dulu.
    _ok = True
    try:
        _t_corner = time.time()
        r = _run_py("model_corners_v3.py", "--predict")
        print(f"[3/15] corner predictions: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            failed = True
            _ok = False
        else:
            # rc=0 dengan file corner KOSONG padahal ada prediksi liga
            # adalah kegagalan diam (lolos terus di versi lama).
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
                print("[3/15] FAILED corner predictions: file corner "
                      "kosong padahal prediksi liga ada")
            else:
                # Kesegaran: script bisa keluar rc=0 TANPA menulis
                # (corner_params.json hilang / tak ada fixture) sehingga
                # file basi lolos terus. Cermin cek orchestrator.
                _cf = os.path.join(BASE, "predictions_corners_upcoming.csv")
                if os.path.exists(_cf) and \
                        os.path.getmtime(_cf) < _t_corner - 5:
                    failed = True
                    _ok = False
                    print("[3/15] FAILED corner predictions: file corner "
                          "basi (tidak ditulis ulang oleh run ini)")
    except Exception as e:
        failed = True
        _ok = False
        print(f"[3/15] FAILED corner predictions: {e!r}")
    _prod("corners", _ok,
          None if _ok else "langkah corner gagal (detail di log [3/15])")

    # [4/15] Prediksi tembakan ke gawang (SOT) untuk fixture mendatang
    # (model_sot.py, resep v5 regresi+NB+BB dari experiments/sot_model).
    # Langkah mandiri seperti corner — membaca fixture + data bersih,
    # tidak tergerbang pred_ok — tapi produknya baru dan belum punya
    # konsumen hilir, jadi kegagalannya hanya WARNING dan tidak
    # menandai run gagal (pola langkah non-kritis).
    _ok, _err = True, None
    try:
        _t_sot = time.time()
        r = _run_py("model_sot.py", "--predict")
        print(f"[4/15] sot predictions: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            _ok, _err = False, f"rc={r.returncode}"
            print(f"[4/15] WARNING sot predictions: rc={r.returncode} "
                  f"(lanjut pipeline; run tidak ditandai gagal)")
        else:
            # rc=0 tanpa menulis ulang = file basi lolos diam-diam
            # (cermin cek kesegaran corner di [3/15], tapi di sini
            # hanya warning).
            _sf = os.path.join(BASE, "predictions_sot_upcoming.csv")
            if not os.path.exists(_sf) or \
                    os.path.getmtime(_sf) < _t_sot - 5:
                _ok, _err = False, "file tidak ditulis ulang oleh run ini"
                print("[4/15] WARNING sot predictions: file SOT tidak "
                      "ditulis ulang oleh run ini")
    except Exception as e:
        _ok, _err = False, repr(e)
        print(f"[4/15] WARNING sot predictions gagal: {e!r} "
              f"(lanjut pipeline; run tidak ditandai gagal)")
    _prod("sot", _ok, _err)

    # [5/15] Pecahan babak (1H/2H) dari prediksi SOT produksi
    # (model_sot_halves_share.py): total v5 dipecah dengan porsi liga
    # konstan beku S=0,4563 — pemenang validasi v9 atas pecahan yang
    # dimodelkan per laga (RESULTS_V9_HALVES_PRODUCT.md). Langkah
    # non-kritis seperti SOT [4/15]: kegagalannya hanya WARNING,
    # tidak menandai run gagal.
    _ok, _err = True, None
    try:
        _t_soth = time.time()
        r = _run_py("model_sot_halves_share.py")
        print(f"[5/15] sot halves split: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            _ok, _err = False, f"rc={r.returncode}"
            print(f"[5/15] WARNING sot halves split: rc={r.returncode} "
                  f"(lanjut pipeline; run tidak ditandai gagal)")
        else:
            _shf = os.path.join(BASE, "predictions_sot_halves_upcoming.csv")
            if not os.path.exists(_shf) or \
                    os.path.getmtime(_shf) < _t_soth - 5:
                _ok, _err = False, "file tidak ditulis ulang oleh run ini"
                print("[5/15] WARNING sot halves split: file pecahan "
                      "tidak ditulis ulang oleh run ini")
    except Exception as e:
        _ok, _err = False, repr(e)
        print(f"[5/15] WARNING sot halves split gagal: {e!r} "
              f"(lanjut pipeline; run tidak ditandai gagal)")
    _prod("sot_halves", _ok, _err)

    # [6/15] Prediksi total kartu kuning untuk fixture mendatang
    # (model_cards.py, resep experiments/cards_model yang lolos gerbang
    # audit §3C 2026-11-07). Langkah non-kritis seperti SOT [4/15]:
    # kegagalannya hanya WARNING, tidak menandai run gagal.
    _ok, _err = True, None
    try:
        _t_cards = time.time()
        r = _run_py("model_cards.py", "--predict")
        print(f"[6/15] cards predictions: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            _ok, _err = False, f"rc={r.returncode}"
            print(f"[6/15] WARNING cards predictions: rc={r.returncode} "
                  f"(lanjut pipeline; run tidak ditandai gagal)")
        else:
            _kf = os.path.join(BASE, "predictions_cards_upcoming.csv")
            if not os.path.exists(_kf) or \
                    os.path.getmtime(_kf) < _t_cards - 5:
                _ok, _err = False, "file tidak ditulis ulang oleh run ini"
                print("[6/15] WARNING cards predictions: file kartu tidak "
                      "ditulis ulang oleh run ini")
    except Exception as e:
        _ok, _err = False, repr(e)
        print(f"[6/15] WARNING cards predictions gagal: {e!r} "
              f"(lanjut pipeline; run tidak ditandai gagal)")
    _prod("cards", _ok, _err)

    # [7/15] Prediksi corner BABAK PERTAMA untuk fixture mendatang
    # (model_corners_1h.py, resep experiments/half_corners yang lolos
    # gerbang formal audit §2C C-2 2026-11-07 — margin atas baseline
    # naif hanya 0.0001, praktis seri; lihat RESULTS.md eksperimen).
    # Langkah non-kritis seperti SOT [4/15]: kegagalannya hanya
    # WARNING, tidak menandai run gagal. Belum ada sumber odds 1H.
    _ok, _err = True, None
    try:
        _t_c1h = time.time()
        r = _run_py("model_corners_1h.py")
        print(f"[7/15] 1h-corner predictions: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            _ok, _err = False, f"rc={r.returncode}"
            print(f"[7/15] WARNING 1h-corner predictions: rc={r.returncode} "
                  f"(lanjut pipeline; run tidak ditandai gagal)")
        else:
            _hf = os.path.join(BASE, "predictions_corners_1h_upcoming.csv")
            if not os.path.exists(_hf) or \
                    os.path.getmtime(_hf) < _t_c1h - 5:
                _ok, _err = False, "file tidak ditulis ulang oleh run ini"
                print("[7/15] WARNING 1h-corner predictions: file corner 1H "
                      "tidak ditulis ulang oleh run ini")
    except Exception as e:
        _ok, _err = False, repr(e)
        print(f"[7/15] WARNING 1h-corner predictions gagal: {e!r} "
              f"(lanjut pipeline; run tidak ditandai gagal)")
    _prod("corners_1h", _ok, _err)

    # [8/15] Penyajian corner per babak (model_corners_halves.py):
    # babak 1 memakai ulang output model corner 1H teradopsi di
    # langkah sebelumnya; babak 2 diturunkan dengan pengurangan dari
    # mu FT produksi (sudah termasuk pengali teritorial) — BUKAN model
    # baru dan tidak punya validasi sendiri. Langkah non-kritis
    # seperti [7/15]: kegagalannya hanya WARNING. Belum ada sumber
    # odds corner per babak.
    _ok, _err = True, None
    try:
        _t_ch = time.time()
        r = _run_py("model_corners_halves.py")
        print(f"[8/15] corner halves: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            _ok, _err = False, f"rc={r.returncode}"
            print(f"[8/15] WARNING corner halves: rc={r.returncode} "
                  f"(lanjut pipeline; run tidak ditandai gagal)")
        else:
            _chf = os.path.join(BASE, "predictions_corners_halves_upcoming.csv")
            if not os.path.exists(_chf) or \
                    os.path.getmtime(_chf) < _t_ch - 5:
                _ok, _err = False, "file tidak ditulis ulang oleh run ini"
                print("[8/15] WARNING corner halves: file corner "
                      "halves tidak ditulis ulang oleh run ini")
    except Exception as e:
        _ok, _err = False, repr(e)
        print(f"[8/15] WARNING corner halves gagal: {e!r} "
              f"(lanjut pipeline; run tidak ditandai gagal)")
    _prod("corner_halves", _ok, _err)

    # [9/15] Pecahan babak (1H/2H) dari prediksi GOL produksi
    # (model_goals_halves.py): lambda FT produksi dipecah dengan
    # porsi konstan beku (babak 1: kandang 0,4419, tandang 0,4440),
    # Poisson murni, TANPA koreksi dan tanpa pemodelan babak per
    # laga — desain nol yang angkanya terverifikasi di eksperimen
    # halves 3 di bawah harness refit setia-produksi (kalibrasi
    # Over 1.5 +0,22pp babak 1 / -0,71pp babak 2, n = 5.255;
    # RESULTS_HALVES_GOALS_V3.md, keputusan tayang user
    # 2026-11-08). Konsumen murni dari prediksi liga, jadi ter-gate
    # pred_ok seperti konsumen lain; langkah non-kritis seperti
    # [8/15]: kegagalannya hanya WARNING. Belum ada sumber odds
    # gol per babak.
    try:
        if not pred_ok:
            raise _SkipStep("prediksi liga tidak sukses pada run ini")
        _t_gh = time.time()
        r = _run_py("model_goals_halves.py")
        print(f"[9/15] goal halves: rc={r.returncode} | {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            _prod("goals_halves", False, f"rc={r.returncode}")
            print(f"[9/15] WARNING goal halves: rc={r.returncode} "
                  f"(lanjut pipeline; run tidak ditandai gagal)")
        else:
            _ghf = os.path.join(BASE, "predictions_goals_halves_upcoming.csv")
            if not os.path.exists(_ghf) or \
                    os.path.getmtime(_ghf) < _t_gh - 5:
                _prod("goals_halves", False,
                      "file tidak ditulis ulang oleh run ini")
                print("[9/15] WARNING goal halves: file pecahan "
                      "tidak ditulis ulang oleh run ini")
            else:
                _prod("goals_halves", True)
    except _SkipStep as e:
        _prod("goals_halves", False, f"dilewati: {e}")
        print(f"[9/15] DILEWATI goal halves: {e}")
    except Exception as e:
        _prod("goals_halves", False, repr(e))
        print(f"[9/15] WARNING goal halves gagal: {e!r} "
              f"(lanjut pipeline; run tidak ditandai gagal)")

    # Flag lokal _ok, bukan delta `failed` global — lihat catatan
    # di langkah corner [3/15].
    _ok = True
    try:
        import predict_cups
        rc = predict_cups.main()
        print(f"[10/15] cup predictions: {rc.get('n_gol', 0)} gol, "
              f"{rc.get('n_corner', 0)} corner")
        if rc.get('status') == 'failed':
            failed = True
            _ok = False
            print("[10/15] FAILED cup predictions: fixture piala ada "
                  "tapi nol prediksi gol terpetakan")
    except Exception as e:
        failed = True
        _ok = False
        print(f"[10/15] FAILED cup predictions: {e!r}")
    _prod("cups", _ok,
          None if _ok else "langkah piala gagal (detail di log [10/15])")

    # Sinkronisasi hasil tipsterarea untuk tanggal kemarin + H-2 secara eksplisit
    # (sebelum grading). --fresh memaksa fetch jaring (cache halaman tanggal
    # 20 menit dilewati) agar laga yang selesai larut ikut masuk. Kegagalan
    # jaringan tidak menggagalkan pipeline — catat warning, lanjutkan.
    # Flag lokal _ok, bukan delta `failed` global — lihat catatan
    # di langkah corner [3/15].
    _ok = True
    try:
        y = _today() - timedelta(days=1)
        y2 = _today() - timedelta(days=2)
        r = _run_py("ta_scrape.py", y.isoformat(), y2.isoformat(), "--fresh")
        out = (r.stdout or "").strip()
        err = (r.stderr or "").strip()
        shown = out[-300:] if out else err[-300:]
        # Kegagalan parsial (satu tanggal gagal, tanggal lain berhasil)
        # membuat CLI keluar 0 dan peringatannya hanya ada di stderr —
        # tampilkan konteks penanda gagalnya agar tanggal yang hilang
        # tidak senyap (audit ronde 5). Konteks di sekitar penanda,
        # bukan ekor: penanda yang >300 karakter dari akhir stderr
        # dulu lolos dari potongan ekor (audit ronde 7).
        if err and "gagal" not in shown and "GAGAL" not in shown:
            _i = err.find("gagal")
            if _i < 0:
                _i = err.find("GAGAL")
            if _i >= 0:
                shown += f" | stderr: ...{err[max(0, _i - 40):_i + 160]}"
        print(f"[11/15] tipsterarea hasil sync: rc={r.returncode} | {shown}")
        if r.returncode != 0:
            failed = True
            _ok = False
            print(f"[11/15] FAILED ta sync rc={r.returncode} "
                  f"(lanjut pipeline, tapi run ditandai gagal)")
    except Exception as e:
        failed = True
        _ok = False
        print(f"[11/15] FAILED ta sync: {e!r} "
              f"(lanjut pipeline, tapi run ditandai gagal)")
    _prod("ta_sync", _ok,
          None if _ok else "sinkronisasi hasil TA gagal (detail di log [11/15])")

    # [12/15] Grading bet TA (ta/best_bets.csv) dari results.csv yang
    # baru tersinkron di [11/15]. grade() ada sejak lama tapi tidak
    # pernah dipanggil rantai mana pun, jadi bet OPEN menumpuk tak
    # dinilai berminggu-minggu (audit ronde 7). Idempoten; bet corner
    # tanpa data aktual dibiarkan OPEN oleh grade() sendiri.
    # Kegagalan = warning (pembukuan, bukan data).
    try:
        import ta_model
        ta_model.grade()
        print("[12/15] ta bet grading: selesai")
        _prod("ta_bet_grading", True)
    except Exception as e:
        _prod("ta_bet_grading", False, repr(e))
        print(f"[12/15] WARNING ta bet grading gagal: {e!r}")

    # Build TA model markets (ta_model): model_markets.csv from
    # today's predictions and the latest synced market snapshots.
    # Gated on pred_ok like other prediction consumers; failure
    # marks the run failed.
    try:
        if not pred_ok:
            raise _SkipStep("prediksi liga tidak sukses pada run ini")
        import ta_model
        if ta_model.build():
            # build() returns 1 without writing model_markets when
            # ta/fixtures.csv is empty; without this check the step
            # would record success on a stale file.
            raise RuntimeError("ta_model.build() rc != 0 "
                               "(ta/fixtures.csv kosong?)")
        print("[13/15] ta_model build: selesai")
        _prod("ta_model", True)
    except _SkipStep as e:
        _prod("ta_model", False, f"dilewati: {e}")
        print(f"[13/15] DILEWATI ta_model build: {e}")
    except Exception as e:
        failed = True
        _prod("ta_model", False, repr(e))
        print(f"[13/15] FAILED ta_model build: {e!r} "
              f"(lanjut pipeline, tapi run ditandai gagal)")

    # Archive daily prediction snapshots. The archive is the input
    # for later calibration grading, so stale files must not be
    # copied into a new date folder; this step is gated on pred_ok.
    try:
        if not pred_ok:
            raise _SkipStep("prediksi liga tidak sukses pada run ini")
        ar = _archive_snapshots()
        print(f"[14/15] archive {ar['date']}: {len(ar['archived'])} file"
              f" (+{len(ar.get('kept', []))} sudah ada, write-once)")
        if ar.get("skipped"):
            print(f"[14/15] ! file dilewati (generasi tanggal lain): "
                  f"{ar['skipped']}")
        _prod("archive", True)
    except _SkipStep as e:
        _prod("archive", False, f"dilewati: {e}")
        print(f"[14/15] DILEWATI archive: {e}")
    except Exception as e:
        failed = True
        _prod("archive", False, repr(e))
        print(f"[14/15] FAILED archive: {e!r} "
              f"(lanjut pipeline, tapi run ditandai gagal)")

    # [15/15] Grading pasar baru (SOT total, kartu total, corner 1H)
    # dari snapshot arsip -> ledger/new_market_grades.jsonl +
    # new_market_summary.json (grade_new_markets.py). Aditif: tidak
    # menyentuh ledger/kalibrasi rekomendasi yang sudah ada. Langkah
    # non-kritis seperti produk yang dinilainya: kegagalan hanya
    # WARNING dan tidak menandai run gagal, tapi tercatat FAILED di
    # status per produk.
    try:
        r = _run_py("grade_new_markets.py")
        out = (r.stdout or r.stderr or "").strip()
        print(f"[15/15] grading pasar baru: rc={r.returncode} | {out[-300:]}")
        if r.returncode != 0:
            _prod("new_market_grading", False, f"rc={r.returncode}")
            print("[15/15] WARNING grading pasar baru gagal "
                  "(lanjut; run tidak ditandai gagal)")
        else:
            _prod("new_market_grading", True)
    except Exception as e:
        _prod("new_market_grading", False, repr(e))
        print(f"[15/15] WARNING grading pasar baru gagal: {e!r} "
              f"(lanjut; run tidak ditandai gagal)")

    _failed_products = _write_run_status(failed)
    if _failed_products:
        print(f"# PRODUK GAGAL: {', '.join(_failed_products)}")
    else:
        print("# SEMUA PRODUK OK")
    if failed:
        print("# LIVE SHADOW: ADA LANGKAH GAGAL")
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
