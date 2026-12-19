"""Per-league cards engine: re-export of the shared frozen mechanics.

The implementation lives in league/shared/cards_model.py; see
league/shared/README.md for provenance and the change rule. This shim keeps
the engine/cards/model.py path that the daily runner loads by file path and
that this league's harness imports from the engine directory, and re-exports
every public name of the original per-league module.
"""
import importlib.util as _ilu
import sys as _sys
from pathlib import Path as _Path

_NAME = "league_shared_cards_model"
if _NAME in _sys.modules:
    _shared = _sys.modules[_NAME]
else:
    _spec = _ilu.spec_from_file_location(
        _NAME, _Path(__file__).resolve().parents[3] / "shared" / "cards_model.py")
    _shared = _ilu.module_from_spec(_spec)
    _sys.modules[_NAME] = _shared
    _spec.loader.exec_module(_shared)

HL = _shared.HL
K_PRIOR = _shared.K_PRIOR
K_REF = _shared.K_REF
FB_MU_H = _shared.FB_MU_H
FB_MU_A = _shared.FB_MU_A
Decayed = _shared.Decayed
Team = _shared.Team
State = _shared.State
nb_over = _shared.nb_over
estimate_r = _shared.estimate_r
Online = _shared.Online

__all__ = ["HL", "K_PRIOR", "K_REF", "FB_MU_H", "FB_MU_A", "Decayed", "Team",
           "State", "nb_over", "estimate_r", "Online"]
