"""Hash pin and shim tests for the shared cards model.

league/shared/cards_model.py is the frozen cards method for the five
leagues listed in league/shared/README.md. Changing it is a new method
(Gate Zero and a re-gate per league, or a fork), never a refactor, so its
exact bytes are pinned here: an edit fails this test until the pin is
updated together with the gate evidence.

The per-league engine/cards/model.py files are re-export shims. These tests
load each shim by file path, the way the daily runner does, and check the
names and interface shape the runner and the league harnesses probe.
"""
import ast
import hashlib
import importlib.util
import inspect
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SHARED = ROOT / "league" / "shared" / "cards_model.py"
LEAGUES = ["BE-FirstDivisionA", "DK-1Division", "CN-SuperLeague",
           "NO-Eliteserien", "KR-KLeague1"]
PUBLIC_NAMES = ["HL", "K_PRIOR", "K_REF", "FB_MU_H", "FB_MU_A", "Decayed",
                "Team", "State", "nb_over", "estimate_r", "Online"]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _ast_hash(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            if (node.body and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)):
                node.body = node.body[1:] or [ast.Pass()]
    return hashlib.md5(ast.dump(tree).encode()).hexdigest()


def test_shared_cards_model_hash_pin():
    assert hashlib.md5(SHARED.read_bytes()).hexdigest() == \
        "1cd1f7918d9ded0fabd1d6e267fe37b8"
    # Docstring-stripped AST identity with the original per-league modules.
    assert _ast_hash(SHARED) == "7544846abb68a88b4cdfee83a5a0f353"


@pytest.mark.parametrize("league", LEAGUES)
def test_cards_shim_reexports_runner_interface(league):
    shim = _load(f"cards_shim_{league}",
                 ROOT / "league" / league / "engine" / "cards" / "model.py")
    for name in PUBLIC_NAMES:
        assert hasattr(shim, name), f"{league} shim missing {name}"
    # The runner dispatches on these probes in predict_cards: a no-argument
    # Online constructor, prediction(row, arm), and estimate_r present.
    assert len(inspect.signature(shim.Online.__init__).parameters) == 1
    online = shim.Online()
    assert hasattr(online, "prediction")
    prediction = online.prediction(
        {"home_id": 1, "away_id": 2, "day": 730000}, "gate_zero")
    assert prediction["model"] == shim.FB_MU_H + shim.FB_MU_A
    assert shim.nb_over(4.0, 10.0, 3.5) == pytest.approx(0.5340391631067967)
    assert shim.estimate_r([{"y": 4, "model": 3.5}], "model") == 500.0


def test_cards_shims_are_identical_and_share_one_implementation():
    digests = {
        hashlib.md5((ROOT / "league" / league / "engine" / "cards"
                     / "model.py").read_bytes()).hexdigest()
        for league in LEAGUES
    }
    assert digests == {"a1ce9db484d2ec38b133679db80e4cd1"}
    onlines = {
        _load(f"cards_shim_identity_{league}",
              ROOT / "league" / league / "engine" / "cards" / "model.py").Online
        for league in LEAGUES
    }
    assert len(onlines) == 1
