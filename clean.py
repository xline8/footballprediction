"""Final cleaning: impossible cells -> empty (missing), WITHOUT dropping rows/genuine outliers.
Output: all_matches_clean.csv + re-verification."""
import os
import csv
from collections import defaultdict

# Directories from paths (single source of truth), the same pattern
# as download.py: a hard-coded ~/football-data only matches
# the project location thanks to the deployment symlink (round 9 audit).
try:
    from paths import BASE, DATA_CLEAN as DST, DATA_RAW as SRC
except Exception:
    BASE = os.path.join(os.path.expanduser("~"), "football-data")
    SRC = os.path.join(BASE, "all_matches.csv")
    DST = os.path.join(BASE, "all_matches_clean.csv")

def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None

# valid range per column; None = odds column (must be >1.0)
RANGES = {
    "HS": (0, 50), "AS": (0, 50), "HST": (0, 40), "AST": (0, 40),
    "HC": (0, 30), "AC": (0, 30), "HF": (0, 45), "AF": (0, 45),
    "HY": (0, 12), "AY": (0, 12), "HR": (0, 6), "AR": (0, 6),
}


def clean():
    """Rebuild all_matches_clean.csv from all_matches.csv. Return a dict."""
    with open(SRC, encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))

    # odds columns: ending in H/D/A (uppercase) or containing >/< — handicap SIZE columns are excluded
    ODDS_COLS = sorted(
        c for c in header
        if (c.endswith(("H", "D", "A")) or ">" in c or "<" in c)
        and not c.endswith(("AH", "AHh")) and c != "AHh"
        and c not in RANGES and c not in ("Div", "Season", "Date", "Time",
                                          "HomeTeam", "AwayTeam", "FTHG", "FTAG", "FTR")
    )

    fixes = defaultdict(int)
    rows = []
    with open(SRC, encoding="utf-8", newline="") as f:
        rdr = csv.DictReader(f)
        fieldnames = rdr.fieldnames
        for r in rdr:
            # 1) impossible statistics -> empty its pair
            for tot, tgt in (("HS", "HST"), ("AS", "AST")):
                v_t, v_g = num(r[tot]), num(r[tgt])
                if v_t is not None and v_g is not None and v_g > v_t:
                    r[tot] = ""; r[tgt] = ""; fixes[f"{tgt}>{tot}"] += 1
            # 2) invalid range
            for c, (lo, hi) in RANGES.items():
                v = num(r[c])
                if v is not None and not (lo <= v <= hi):
                    r[c] = ""; fixes[f"{c} luar rentang"] += 1
            # 3) odds: decimal odds must be >1.0; AHh (handicap size) is left untouched
            for c in ODDS_COLS:
                v = num(r[c])
                if v is not None and not (1.0 < v < 101):
                    r[c] = ""; fixes[f"odds {c}"] += 1
            rows.append(r)

    with open(DST, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    print(f"fixed/made missing: {sum(fixes.values())} cells")
    for k, v in sorted(fixes.items(), key=lambda kv: -kv[1]):
        print(f"  {k}: {v}")
    print(f"rows: {len(rows):,} (no rows dropped)")

    # ===== re-verify the rules on the clean file =====
    viol = 0
    for r in rows:
        hs, hst = num(r["HS"]), num(r["HST"])
        if hs is not None and hst is not None and hst > hs: viol += 1
        aso, ast = num(r["AS"]), num(r["AST"])
        if aso is not None and ast is not None and ast > aso: viol += 1
        for c, (lo, hi) in RANGES.items():
            v = num(r[c])
            if v is not None and not (lo <= v <= hi): viol += 1
        for c in ODDS_COLS:
            v = num(r[c])
            if v is not None and not (1.0 < v < 101): viol += 1
        h, a = num(r["FTHG"]), num(r["FTAG"])
        if h is None or a is None: viol += 1
    print(f"\nVERIFICATION: rows {len(rows):,} | remaining violations: {viol}")

    # check that important rows are not lost
    venlo = [r for r in rows if r["HomeTeam"] == "VVV Venlo" and r["AwayTeam"] == "Ajax"
             and r["Date"] == "2020-10-24"]
    if venlo:
        r = venlo[0]
        print(f"genuine outlier check retained: {r['HomeTeam']} {r['FTHG']}-{r['FTAG']} {r['AwayTeam']} OK")
    print(f"\nfile bersih: {DST} ({os.path.getsize(DST)/1e6:.1f} MB)")

    return {"rows": len(rows), "violations": viol}


if __name__ == "__main__":
    clean()
