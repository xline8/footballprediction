"""Product contract tests: paths.PRODUCTS is the single owner of
prediction product names, locations, and column sets."""

import ast
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import paths

ROOT = paths.BASE
MIGRATED_MODULES = (
    "run_daily_shadow.py",
    "pipeline_orchestrator.py",
    "api_server.py",
    "football.py",
    "model_cards.py",
    "model_corners_1h.py",
    "model_corners_halves.py",
    "model_corners_v3.py",
    "model_features_1x2.py",
    "model_goals_halves.py",
    "model_sot.py",
    "model_sot_halves_share.py",
    "model_state.py",
    "model_v2.py",
)
_CONTRACT_CALLS = {"product", "product_path", "product_filename"}


def _referenced_products(module):
    """Product names passed to contract helpers in a module, plus the
    names listed in its PRODUCT_FILES / MARKET_FILES / ARCHIVE_FILES
    name tuples."""
    with open(os.path.join(ROOT, module), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    names = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        func = node.func
        called = func.id if isinstance(func, ast.Name) else (
            func.attr if isinstance(func, ast.Attribute) else None)
        first = node.args[0]
        if called in _CONTRACT_CALLS and isinstance(first, ast.Constant):
            names.add(first.value)
    return names


def test_referenced_products_exist_in_contract():
    for module in MIGRATED_MODULES:
        for name in _referenced_products(module):
            assert name in paths.PRODUCTS, f"{module} references {name!r}"


def test_no_hardcoded_product_filenames_in_migrated_modules():
    filenames = {p.filename for p in paths.PRODUCTS.values()}
    basenames = {os.path.basename(name) for name in filenames}
    for module in MIGRATED_MODULES:
        with open(os.path.join(ROOT, module), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert node.value not in filenames | basenames, (
                    f"{module} hard-codes product file {node.value!r}; "
                    "use paths.PRODUCTS instead")


def test_declared_columns_match_snapshot_headers():
    checked = 0
    for product in paths.PRODUCTS.values():
        if not product.columns or not product.filename.endswith(".csv"):
            continue
        if not os.path.exists(product.path):
            continue
        with open(product.path, newline="", encoding="utf-8") as f:
            header = next(csv.reader(f), [])
        assert tuple(header) == product.columns, (
            f"{product.name}: snapshot header {header} != declared "
            f"columns {list(product.columns)}")
        checked += 1
    assert checked, "no product snapshots found to check"


def test_required_columns_are_declared_columns():
    for product in paths.PRODUCTS.values():
        if product.columns:
            assert set(product.required_columns) <= set(product.columns), (
                product.name)


def test_product_paths_stay_under_project_root():
    for product in paths.PRODUCTS.values():
        assert os.path.commonpath([product.path, ROOT]) == ROOT, product.name
        assert product.path == os.path.join(ROOT, product.filename)


def test_module_product_tables_match_contract():
    import football
    import run_daily_shadow

    filenames = {p.filename for p in paths.PRODUCTS.values()}
    for table in (run_daily_shadow.PRODUCT_FILES, football.MARKET_FILES):
        for name, filename in table.items():
            assert name in paths.PRODUCTS, name
            assert filename == paths.product_filename(name)
    for filename in run_daily_shadow.ARCHIVE_FILES:
        assert filename in filenames, filename
