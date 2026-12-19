"""paths.py — centralised file locations and the prediction product contract.

All modules should import these constants rather than hard-coding
paths, and refer to published prediction products through ``PRODUCTS``
(by name) rather than repeating their file names. Each product entry
owns its file name, its location relative to the project root, and
its column set, so producers and consumers cannot drift apart.
"""

import os
from dataclasses import dataclass

BASE = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(BASE, "raw")
XGRAW = os.path.join(BASE, "xg_raw")
CACHE_DIR = os.path.join(BASE, ".cache")
MODEL_CACHE = os.path.join(CACHE_DIR, "models")
LEDGER_DIR = os.path.join(BASE, "ledger")
LOGS_DIR = os.path.join(BASE, "logs")
TA_DIR = os.path.join(BASE, "ta")

DATA_RAW = os.path.join(BASE, "all_matches.csv")
DATA_CLEAN = os.path.join(BASE, "all_matches_clean.csv")

CONFIG = os.path.join(BASE, "v2_config.json")


@dataclass(frozen=True)
class Product:
    """One published file: name, location, and column contract.

    ``filename`` is relative to the project root. ``columns`` is the
    full declared column set in file order (empty when the product
    has no fixed column set, e.g. JSON products); ``required_columns``
    is the subset a consumer needs present to read the product.
    """

    name: str
    filename: str
    columns: tuple = ()
    required_columns: tuple = ()

    @property
    def path(self):
        return os.path.join(BASE, self.filename)


def _product(name, filename, columns=(), required_columns=()):
    return Product(name, filename, tuple(columns), tuple(required_columns))


_IDENTITY = ("div", "date", "home", "away")

PRODUCTS = {p.name: p for p in (
    _product("predictions", "predictions_upcoming.csv",
             ("div", "date", "time", "home", "away", "lam_h", "lam_a",
              "ph_dc", "pd_dc", "pa_dc", "ph_t3", "pd_t3", "pa_t3",
              "ph_bl", "pd_bl", "pa_bl", "p_over_dc", "p_over15_dc",
              "p_over35_dc", "p_over_bl", "p_btts",
              "p_dc_1x", "p_dc_x2", "p_dc_12"),
             _IDENTITY),
    _product("corners", "predictions_corners_upcoming.csv",
             ("div", "date", "home", "away", "mu_shots_cs", "r_cs",
              "p_gt_6.5", "p_gt_7.5", "p_gt_8.5", "p_gt_9.5",
              "p_gt_10.5", "p_gt_11.5"),
             _IDENTITY),
    _product("corners_legacy", "predictions_corners.csv",
             (), _IDENTITY),
    _product("corners_shots", "predictions_corners_shots.csv",
             ("div", "date", "season", "home", "away", "hc", "ac",
              "y_total", "mu_base_cb", "mu_shots_cs", "r_cb", "r_cs",
              "p_gt_cb_9.5", "p_gt_cs_9.5", "p_gt_cs_6.5", "p_gt_cs_7.5",
              "p_gt_cs_8.5", "p_gt_cs_9.5", "p_gt_cs_10.5",
              "p_gt_cs_11.5")),
    _product("sot", "predictions_sot_upcoming.csv",
             ("div", "date", "time", "home", "away", "exp_sot_home",
              "exp_sot_away", "exp_sot_total", "p_over_6.5", "p_over_7.5",
              "p_over_8.5", "p_over_9.5", "p_over_10.5", "p_over_11.5")),
    _product("sot_halves", "predictions_sot_halves_upcoming.csv",
             ("date", "div", "home", "away", "exp_sot_1h_home",
              "exp_sot_1h_away", "exp_sot_1h_total", "exp_sot_2h_home",
              "exp_sot_2h_away", "exp_sot_2h_total", "p_over_1h_2.5",
              "p_over_1h_3.5", "p_over_1h_4.5", "p_over_1h_5.5",
              "p_over_2h_3.5", "p_over_2h_4.5", "p_over_2h_5.5",
              "p_over_2h_6.5")),
    _product("cards", "predictions_cards_upcoming.csv",
             ("div", "date", "time", "home", "away", "exp_cards_home",
              "exp_cards_away", "exp_cards_total", "p_over_2.5",
              "p_over_3.5", "p_over_4.5", "p_over_5.5", "p_over_6.5")),
    _product("corners_1h", "predictions_corners_1h_upcoming.csv",
             ("div", "date", "home", "away", "exp_corners_1h_home",
              "exp_corners_1h_away", "exp_corners_1h_total", "p_over_2.5",
              "p_over_3.5", "p_over_4.5", "p_over_5.5", "p_over_6.5")),
    _product("corner_halves", "predictions_corners_halves_upcoming.csv",
             ("date", "div", "home", "away", "exp_corners_1h_home",
              "exp_corners_1h_away", "exp_corners_1h_total",
              "exp_corners_2h_total", "exp_corners_ft_total",
              "p_over_1h_3.5", "p_over_1h_4.5", "p_over_1h_5.5",
              "p_over_2h_4.5", "p_over_2h_5.5", "p_over_2h_6.5")),
    _product("goals_halves", "predictions_goals_halves_upcoming.csv",
             ("date", "div", "home", "away", "exp_goals_1h_home",
              "exp_goals_1h_away", "exp_goals_1h_total",
              "exp_goals_2h_home", "exp_goals_2h_away",
              "exp_goals_2h_total", "p_over_1h_0.5", "p_over_1h_1.5",
              "p_over_1h_2.5", "p_over_2h_0.5", "p_over_2h_1.5",
              "p_over_2h_2.5")),
    _product("cups", "predictions_cups_upcoming.csv",
             ("div", "date", "time", "home", "away", "game_id",
              "competition", "div_home", "div_away", "lam_h", "lam_a",
              "ph_dc", "pd_dc", "pa_dc", "p_over_dc", "p_over15_dc",
              "p_over35_dc", "p_btts", "p_dc_1x", "p_dc_x2", "p_dc_12",
              "p_adv_h", "p_adv_a", "b365h", "b365d", "b365a")),
    _product("corners_cups", "predictions_corners_cups.csv",
             ("div", "date", "home", "away", "game_id", "competition",
              "div_home", "div_away", "mu_shots_cs", "r_cs", "rec_line",
              "rec_side", "recommendation", "rec_prob", "p_gt_6.5",
              "p_gt_7.5", "p_gt_8.5", "p_gt_9.5", "p_gt_10.5",
              "p_gt_11.5")),
    _product("predictions_v2", "predictions_v2.csv",
             ("div", "date", "season", "home", "away", "ftr", "yh", "ya",
              "lam_h", "lam_a", "ph_dc", "pd_dc", "pa_dc", "ph_bl",
              "pd_bl", "pa_bl", "p_over_dc", "p_over_bl", "p_btts",
              "ahh", "p_ah_home", "p_ah_push", "mkt_ph", "mkt_pd",
              "mkt_pa", "mkt_open_ph", "mkt_open_pd", "mkt_open_pa",
              "mkt_ou", "mkt_ah")),
    _product("corner_params", "ta/corner_params.json"),
    _product("ta_sync", "ta/results.csv"),
    _product("ta_model", "ta/model_markets.csv",
             ("game_id", "date", "home", "away", "market", "line",
              "selection", "p_model", "p_push", "p_market", "odds_best",
              "book_best", "ev", "ev_shrunk", "fair_odds", "tier",
              "n_books", "captured_at")),
    _product("ta_fixtures", "ta/fixtures.csv"),
    _product("xg_matches", "xg_raw/xg_matches.csv"),
    _product("run_manifest", "logs/run_manifest.json"),
    _product("last_full_pipeline", "last_full_pipeline.json"),
)}


def product(name):
    """The contract entry for a product name (KeyError if unknown)."""
    return PRODUCTS[name]


def product_path(name, base=None):
    """Absolute path of a product file, under ``base`` instead of the
    project root when given (callers with their own base directory,
    e.g. tests pointing a module at a temporary directory)."""
    if base is None:
        return PRODUCTS[name].path
    return os.path.join(base, PRODUCTS[name].filename)


def product_filename(name):
    """File name of a product, relative to the project root."""
    return PRODUCTS[name].filename


def run_manifest_path(day=None, base=None):
    """Latest run manifest, or the dated copy for ``day`` (a date)."""
    if day is None:
        return product_path("run_manifest", base)
    logs = LOGS_DIR if base is None else os.path.join(base, "logs")
    return os.path.join(logs, f"run_manifest_{day.isoformat()}.json")


def run_status_path(day, base=None):
    """Dated per-product run status file for ``day`` (a date)."""
    logs = LOGS_DIR if base is None else os.path.join(base, "logs")
    return os.path.join(logs, f"run_status_{day.isoformat()}.json")
