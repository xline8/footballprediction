#!/usr/bin/env python3
"""model_state.py — Persistence and caching system for the Dixon-Coles model.

Stores model state (team ratings, rho, configuration) per division.
Supports:
- Save/load model state
- Incremental updates
- Version control (timestamp, last fit date)
"""

import hashlib
import os
import pickle
import json
import tempfile
from datetime import datetime, date
from typing import Optional, Tuple, Dict
from collections import defaultdict

from paths import MODEL_CACHE, BASE as PROJ_BASE, XGRAW

CACHE_DIR = MODEL_CACHE
MAX_TRAIN = 4000
RHO_GRID = (0.0, -0.05, -0.10, -0.15)

# Data files consumed by the DC fit: goals (all_matches_clean.csv in the project
# root) and xG. The xG file the fit actually reads is
# xg_raw/xg_matches.csv — features.py reads it from there and
# data_enrichment/build_xg_matches.py writes it there. The first version of
# this stamp (PR #32) pointed at xg_matches.csv in the root, a file that never
# existed, so the xG component was permanently "absent" and xG-only
# revisions never invalidated the cache (round 12 audit, A12-1).
# Paths are declared as (label, absolute path) so tests can
# verify that each path really resolves to the file that is
# consumed, not merely a similarly named one.
_FP_FILES = (
    ("all_matches_clean.csv", os.path.join(PROJ_BASE, "all_matches_clean.csv")),
    ("xg_matches.csv", os.path.join(XGRAW, "xg_matches.csv")),
)
_fp_memo: Dict[str, Tuple[Tuple[int, int], str]] = {}


def current_data_fingerprint() -> str:
    """Hash of the training data file contents; memoised per (mtime, size) per file."""
    parts = []
    for name, p in _FP_FILES:
        try:
            st = os.stat(p)
            key = (st.st_mtime_ns, st.st_size)
        except OSError:
            parts.append(f"{name}:absent")
            continue
        memo = _fp_memo.get(p)
        if memo and memo[0] == key:
            parts.append(f"{name}:{memo[1]}")
            continue
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        _fp_memo[p] = (key, h.hexdigest())
        parts.append(f"{name}:{h.hexdigest()}")
    return "|".join(parts)


class ModelState:
    """Dixon-Coles model state persistence per division."""

    def __init__(self, div: str):
        self.div = div
        self.version = "1.0"
        self.created_at = datetime.now().isoformat()
        self.updated_at = None
        self.last_fit_date = None  # Date the model was last fitted
        self.last_update = None    # Date of the last update (after incremental)
        self.half_life = 270.0     # Default from config
        self.dc_fit_mode = None    # DC fit mode that produced the state ("goals"/"blend")
        self.data_fp = None        # training data fingerprint when the state was fitted

        # Model parameters
        self.attack: Dict[str, float] = defaultdict(float)  # team -> attack strength
        self.defense: Dict[str, float] = defaultdict(float) # team -> defense Strength
        self.home_advantage: float = 0.28
        self.rho: float = -0.07

        # Training metadata
        self.n_matches_trained: int = 0
        self.training_cutoff: Optional[date] = None
        self.training_window_days: int = 0

        # Cache for prediction results
        self._prediction_cache: Dict[Tuple[str, str], Dict] = {}  # (home, away) -> probs
        self._team_list: set = set()
        self._initialized = False

    def save(self, force: bool = False):
        """Save the model state to a file."""
        if not force and not self.updated_at:
            return  # Only save if there is an update

        os.makedirs(CACHE_DIR, exist_ok=True)
        filepath = self._get_filepath()

        # Extract defaultdicts to regular dicts for serialisation
        data = {
            "version": self.version,
            "div": self.div,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_fit_date": self.last_fit_date.isoformat() if self.last_fit_date else None,
            "last_update": self.last_update.isoformat() if self.last_update else None,
            "half_life": self.half_life,
            "dc_fit_mode": self.dc_fit_mode,
            "data_fp": self.data_fp,
            "attack": dict(self.attack),
            "defense": dict(self.defense),
            "home_advantage": self.home_advantage,
            "rho": self.rho,
            "n_matches_trained": self.n_matches_trained,
            "training_cutoff": self.training_cutoff.isoformat() if self.training_cutoff else None,
            "training_window_days": self.training_window_days,
            "initialized": self._initialized
        }

        # Publish the complete pickle in one rename so readers never observe
        # a truncated state while it is being written.
        fd, tmp_path = tempfile.mkstemp(
            prefix=f".model_{self.div}.", suffix=".tmp", dir=CACHE_DIR)
        try:
            try:
                f = os.fdopen(fd, 'wb')
            except Exception:
                os.close(fd)
                raise
            with f:
                pickle.dump(data, f, protocol=pickle.HIGHEST_PROTOCOL)
                f.flush()
                os.fsync(f.fileno())
            # mkstemp files are 0600; keep the replaced file's mode
            # (round 17, L-A1) instead of silently tightening it.
            try:
                os.chmod(tmp_path, os.stat(filepath).st_mode & 0o777)
            except OSError:
                os.chmod(tmp_path, 0o644)
            os.replace(tmp_path, filepath)
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def load(self) -> bool:
        """Load the model state from a file. Return True if successful."""
        filepath = self._get_filepath()
        if not os.path.exists(filepath):
            return False

        try:
            with open(filepath, 'rb') as f:
                data = pickle.load(f)

            self.version = data.get("version", self.version)
            self.created_at = data.get("created_at", self.created_at)
            self.updated_at = data.get("updated_at")
            self.last_fit_date = self._parse_date(data.get("last_fit_date"))
            self.last_update = self._parse_date(data.get("last_update"))
            self.half_life = data.get("half_life", self.half_life)
            self.dc_fit_mode = data.get("dc_fit_mode")
            self.data_fp = data.get("data_fp")
            self.attack = defaultdict(float, data.get("attack", {}))
            self.defense = defaultdict(float, data.get("defense", {}))
            self.home_advantage = data.get("home_advantage", self.home_advantage)
            self.rho = data.get("rho", self.rho)
            self.n_matches_trained = data.get("n_matches_trained", 0)
            self.training_cutoff = self._parse_date(data.get("training_cutoff"))
            self.training_window_days = data.get("training_window_days", 0)
            self._initialized = data.get("initialized", False)
            return True
        except Exception as e:
            print(f"Warning: Failed to load model state {self.div}: {e}")
            return False

    def update_from_model(self, dc_model, fit_date: date, hl: float):
        """Update the state from a DC model object."""
        self.attack = defaultdict(float, dict(dc_model.a))
        self.defense = defaultdict(float, dict(dc_model.d))
        self.home_advantage = dc_model.h
        self.rho = dc_model.rho
        self.half_life = hl
        try:
            from model_v2 import DC_FIT_MODE
            self.dc_fit_mode = DC_FIT_MODE
        except Exception:
            self.dc_fit_mode = None
        self.last_fit_date = fit_date
        # Stamp the fingerprint of the data this fit has just consumed —
        # the next data change is detected by data_stale().
        self.data_fp = current_data_fingerprint()
        # Number of training matches from the batch fit (DC.fit has recorded it since
        # the round 6 audit); previously this field only grew via the
        # online update_with_result path, which the batch does not use,
        # so /api/models always showed 0.
        _n = getattr(dc_model, "n_trained", None)
        if _n:
            self.n_matches_trained = _n
        self.last_update = datetime.now()
        # updated_at MUST be set here: save() refuses to save if
        # updated_at is empty, and the old version never filled it on
        # this path — refits from the prediction path (staleness/mode flip)
        # were silently discarded and the next run refitted again from
        # the same stale state (re-audit 2026-10-29).
        self.updated_at = datetime.now().isoformat()
        self._initialized = True
        self._team_list = set(self.attack.keys()) | set(self.defense.keys())

        # Update training metadata
        cutoff_str = fit_date.isoformat()
        if self.training_cutoff:
            self.training_window_days = abs((fit_date - self.training_cutoff).days)
        self.training_cutoff = fit_date

        # Mark cache as stale
        self._prediction_cache.clear()
        self.save()

    def incremental_update(self, team: str, opp: str, goals_for: int,
                           goals_against: int, is_home: bool, weight: float):
        """Update team ratings incrementally based on a new match result."""
        if not self._initialized:
            return

        # Simple Elo-like adjustment
        # attack rating adjustment
        k_factor = 0.7 * weight
        exp_goals = self._expected_goals(team, opp, is_home)

        # Update attack/defense
        if is_home:
            self.attack[team] += k_factor * ((goals_for - exp_goals[0]) / max(exp_goals[0], 0.1))
            self.defense[opp] += k_factor * ((goals_against - exp_goals[1]) / max(exp_goals[1], 0.1))
        else:
            self.attack[team] += k_factor * ((goals_for - exp_goals[1]) / max(exp_goals[1], 0.1))
            self.defense[opp] += k_factor * ((goals_against - exp_goals[0]) / max(exp_goals[0], 0.1))

        self.last_update = datetime.now()
        self.updated_at = datetime.now().isoformat()
        self.n_matches_trained += 1
        self._prediction_cache.clear()  # Clear prediction cache

    def _expected_goals(self, team: str, opp: str, is_home: bool) -> Tuple[float, float]:
        """Estimate expected goals (home_goals, away_goals)."""
        import math
        lh = math.exp(self.attack[team] + self.defense[opp] + self.home_advantage)
        la = math.exp(self.attack[opp] + self.defense[team])
        return (lh, la) if is_home else (la, lh)

    def get_lambda(self, home: str, away: str) -> Tuple[float, float]:
        """Get the lambda (expected goals) for a match."""
        import math
        lh = math.exp(self.attack[home] + self.defense[away] + self.home_advantage)
        la = math.exp(self.attack[away] + self.defense[home])
        return (max(lh, 0.03), max(la, 0.03))

    def get_known_teams(self) -> set:
        """Get all teams known to the model."""
        return self._team_list if self._team_list else (
            set(self.attack.keys()) | set(self.defense.keys()))

    def clear_prediction_cache(self):
        """Clear the prediction cache (called when the model is updated)."""
        self._prediction_cache.clear()

    def _get_filepath(self) -> str:
        """Model state file path."""
        return os.path.join(CACHE_DIR, f"model_{self.div}.pkl")

    @staticmethod
    def _parse_date(s: Optional[str]) -> Optional[date]:
        if not s:
            return None
        try:
            return datetime.fromisoformat(s).date()
        except (ValueError, TypeError):
            return None

    def is_stale(self, current_date: date, max_age_days: int = 10) -> bool:
        """Check whether the model is too outdated.

        The basis is updated_at (when this state was actually written by
        the last fit), NOT last_fit_date: that field holds the fit horizon
        (e.g. end of season), so the old comparison declared the
        model permanently stale throughout the season (round 6 audit).
        A 10-day threshold gives headroom above the weekly refit cadence.
        """
        if not self.updated_at:
            return True
        upd = self._parse_date(str(self.updated_at)[:10])
        if upd is None:
            return True
        return (current_date - upd).days > max_age_days

    def mode_mismatch(self) -> bool:
        """True if the stored DC fit mode differs from the active mode.

        Old state (mode unrecorded) is considered a mismatch only when the active mode is
        'blend' — so a default flip forces a refit, but the old 'goals' behaviour
        (state without a stamp) does not change.
        """
        try:
            from model_v2 import DC_FIT_MODE
        except Exception:
            return False
        if self.dc_fit_mode == DC_FIT_MODE:
            return False
        return self.dc_fit_mode is not None or DC_FIT_MODE == "blend"

    def data_stale(self) -> bool:
        """True if the training data has changed since this state was fitted (or
        the old state has no fingerprint stamp at all)."""
        return self.data_fp != current_data_fingerprint()

    def needs_fit(self, games_history: list, cutoff: date) -> bool:
        """Check whether a refit is needed (new teams or a changed training window)."""
        if not self._initialized:
            return True
        if self.data_stale():
            return True

        known_teams = self.get_known_teams()
        for game in games_history[-MAX_TRAIN:]:
            if game[0] not in known_teams or game[1] not in known_teams:
                return True

        return False


def load_model_state(div: str) -> ModelState:
    """Load or create a new ModelState for a division."""
    state = ModelState(div)
    state.load()
    return state


def save_model_state(state: ModelState):
    """Save the model state."""
    state.save(force=True)


def clear_model_cache(div: str = None):
    """Clear the model cache for one division or all of them."""
    if div:
        path = os.path.join(CACHE_DIR, f"model_{div}.pkl")
        if os.path.exists(path):
            os.remove(path)
    else:
        if os.path.exists(CACHE_DIR):
            for f in os.listdir(CACHE_DIR):
                if f.endswith('.pkl'):
                    os.remove(os.path.join(CACHE_DIR, f))


def get_model_cache_info() -> dict:
    """Get model cache info."""
    info = {}
    if not os.path.exists(CACHE_DIR):
        return {"exists": False}

    files = [f for f in os.listdir(CACHE_DIR) if f.endswith('.pkl')]
    info["exists"] = True
    info["cache_dir"] = CACHE_DIR
    info["n_models"] = len(files)
    info["models"] = []

    for f in sorted(files):
        path = os.path.join(CACHE_DIR, f)
        size = os.path.getsize(path)
        stat = ModelState(f.replace("model_", "").replace(".pkl", ""))
        if stat.load():
            info["models"].append({
                "div": stat.div,
                "file": f,
                "size_kb": round(size / 1024, 1),
                "initialized": stat._initialized,
                "last_fit": stat.last_fit_date.isoformat() if stat.last_fit_date else None,
                "n_teams": len(stat.get_known_teams()),
                "n_matches": stat.n_matches_trained
            })

    return info


if __name__ == "__main__":
    # Test model state
    print("Testing model_state module...")

    # Create and save a test state
    state = ModelState("TEST")
    state.attack["team_a"] = 0.5
    state.defense["team_a"] = -0.3
    state.save(force=True)

    # Load it back
    loaded = load_model_state("TEST")
    print(f"Loaded: {loaded.div}, teams: {list(loaded.get_known_teams())}")
    print(f"Lambda: {loaded.get_lambda('team_a', 'unknown_team')}")

    # Test cache info
    info = get_model_cache_info()
    print(f"Cache info: {json.dumps(info, indent=2)}")

    # Clean up
    clear_model_cache()
    print("Cleaned up test cache")

    print("Done!")
