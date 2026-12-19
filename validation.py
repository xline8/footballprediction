#!/usr/bin/env python3
"""validation.py — proper scoring rules & shared evaluation for all models.

A single source for the metrics used by the prediction pipeline (1X2/OU/AH/corner):
- Brier score (strictly proper)
- Log loss (strictly proper), including per-class (draw is often the hardest)
- Accuracy (only as a companion, not the main metric)
- Calibration table (reliability)
- Walk-forward splitter (expanding-window, time-series) — not random K-Fold

Usage:
    from validation import eval_1x2, calibration_table, walk_forward_groups
"""

import math
from collections import defaultdict

YIDX = {"H": 0, "D": 1, "A": 2}
EPS = 1e-12


def brier3(p, yi):
    """Brier score for 3-class classification (0 = perfect)."""
    return sum((p[k] - (1.0 if k == yi else 0.0)) ** 2 for k in range(3))


def logloss3(p, yi):
    """3-class log loss (strictly proper)."""
    return -math.log(max(p[yi], EPS))


def accuracy3(p, yi):
    """Accuracy (companion only)."""
    return int(max(range(3), key=lambda k: p[k]) == yi)


def eval_1x2(pairs):
    """Evaluate 1X2: Brier, total & per-class log loss, accuracy.

    Args:
        pairs: iterable of ((ph, pd, pa), yi). yi in {0,1,2}.
    Returns:
        summary dict.
    """
    n = 0
    brier = ll = acc = 0.0
    cls_ll = [0.0, 0.0, 0.0]
    cls_n = [0, 0, 0]
    cm = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]  # [true][pred]
    for p, yi in pairs:
        n += 1
        brier += brier3(p, yi)
        ll += logloss3(p, yi)
        acc += accuracy3(p, yi)
        cls_ll[yi] += logloss3(p, yi)
        cls_n[yi] += 1
        cm[yi][max(range(3), key=lambda k: p[k])] += 1
    if not n:
        return {"n": 0}

    # Per-class + macro F1 (the draw class is usually highly imbalanced).
    per_class_f1 = {}
    for i, k in enumerate(("H", "D", "A")):
        tp = cm[i][i]
        fp = sum(cm[j][i] for j in range(3)) - tp
        fn = sum(cm[i][j] for j in range(3)) - tp
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        per_class_f1[k] = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    macro_f1 = (sum(per_class_f1.values()) / 3.0
                if per_class_f1 else float("nan"))

    return {
        "n": n,
        "brier": brier / n,
        "log_loss": ll / n,
        "accuracy": acc / n,
        "brier_benchmark": 0.6667,  # constant prediction (1/3,1/3,1/3)
        "macro_f1": macro_f1,
        "per_class_f1": per_class_f1,
        "per_class_log_loss": {
            k: (cls_ll[i] / cls_n[i] if cls_n[i] else float("nan"))
            for i, k in enumerate(("H", "D", "A"))
        },
        "per_class_n": dict(zip(("H", "D", "A"), cls_n)),
    }


def calibration_table(entries, nbins=10):
    """Reliability table for binary probabilities.

    Args:
        entries: iterable of (prob_predicted, binary_label) with the label in {0,1}.
    Returns:
        list of (lo, hi, n, mean_pred, observed_freq).
    """
    bins = [[] for _ in range(nbins)]
    for p, y in entries:
        idx = min(int(p * nbins), nbins - 1)
        bins[idx].append((p, 1.0 if y else 0.0))
    out = []
    for i, sel in enumerate(bins):
        if not sel:
            continue
        lo, hi = i / nbins, (i + 1) / nbins
        mean_p = sum(x[0] for x in sel) / len(sel)
        freq = sum(x[1] for x in sel) / len(sel)
        out.append((lo, hi, len(sel), mean_p, freq))
    return out


def walk_forward_groups(matches, by_div, seasons, freq="m"):
    """Expanding-window splitter for time-series CV (not K-Fold).

    Each group = one (division, period) from the `seasons` seasons. The model is trained
    only on matches whose date is < the date of the first match in the group.
    freq: 'm' = monthly, 'w' = weekly, else = daily.
    Returns:
        dict: key -> list of match indices (in `matches`).
    """
    groups = defaultdict(list)
    for i, m in enumerate(matches):
        if m["season"] not in seasons:
            continue
        d = m["date"]
        if freq == "m":
            key = (m["div"], d.year, d.month)
        elif freq == "w":
            iso = d.isocalendar()
            key = (m["div"], iso[0], iso[1])
        else:
            key = (m["div"], d.year, d.month, d.day)
        groups[key].append(i)
    return dict(groups)
