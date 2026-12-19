#!/usr/bin/env python3
"""Combined morning health summary: API + top-5 chain + league runner.

The sole job of this script is to READ the state already
produced by other pipelines (health endpoint, logs/run_status_<date>.json,
league/runner/run_log.jsonl, key file ages) and print one short
summary in English. It writes nothing and runs no
pipeline. Used by the football-health-summary cron (±10:07 WIB, after both
morning reports are published) and can be run manually at any time:

    .venv/bin/python health_summary.py
"""

import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BASE = os.path.dirname(os.path.abspath(__file__))
WIB = ZoneInfo("Asia/Jakarta")
CORNER_PARAMS_MAX_AGE_DAYS = 14.0   # model_corners_v3 fail-fast gate
CORNER_PARAMS_WARN_DAYS = 11.0
PREDICTIONS_MAX_AGE_HOURS = 48.0    # API MAX_PREDICTIONS_AGE_HOURS gate


def _age_hours(path, now):
    return (now.timestamp() - os.path.getmtime(path)) / 3600.0


def main():
    now = datetime.now(WIB)
    today = now.date()
    lines = [f"SYSTEM HEALTH SUMMARY — {today.isoformat()}"]
    warnings = []

    # --- API -------------------------------------------------------------
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/api/health",
                                    timeout=10) as resp:
            body = json.loads(resp.read().decode())
        if body.get("status") == "healthy":
            lines.append("• API: healthy")
        else:
            lines.append(f"• API: responding but status={body.get('status')!r}")
            warnings.append("API does not report healthy status")
    except Exception as exc:  # API dead / not responding
        lines.append(f"• API: NOT RESPONDING ({exc.__class__.__name__})")
        warnings.append("API is dead — the 10-minute watchdog should "
                        "revive it; check the football-prediction service")

    # --- Top-5 chain ------------------------------------------------------
    status_path = os.path.join(BASE, "logs", f"run_status_{today}.json")
    if os.path.exists(status_path):
        st = json.load(open(status_path))
        products = st.get("products", {})
        failed = [name for name, p in products.items()
                  if p.get("status") != "OK"]
        if st.get("run_ok") and not failed:
            lines.append(f"• Top-5 chain: OK — {len(products)}/"
                         f"{len(products)} products OK")
        else:
            lines.append(f"• Top-5 chain: {len(products) - len(failed)}/"
                         f"{len(products)} products OK; failed: "
                         f"{', '.join(failed) if failed else '-'}")
            warnings.append("top-5 products failed: "
                            + (", ".join(failed) if failed else "run_ok=false"))
    else:
        lines.append("• Top-5 chain: no status for today yet "
                     "(morning run not finished / not started)")
        warnings.append("today's run_status not found")

    # --- League runner -------------------------------------------------------
    log_path = os.path.join(BASE, "league", "runner", "run_log.jsonl")
    start_utc = datetime(today.year, today.month, today.day,
                         tzinfo=WIB).astimezone(timezone.utc)
    end_utc = start_utc + timedelta(days=1)
    leagues_done, n_errors, n_pred, n_settled = set(), 0, 0, 0
    if os.path.exists(log_path):
        with open(log_path) as fh:
            for line in fh:
                try:
                    d = json.loads(line)
                    ts = datetime.fromisoformat(d["ts"])
                except Exception:
                    continue
                if not (start_utc <= ts < end_utc):
                    continue
                if d.get("step") == "summary":
                    leagues_done.add(d.get("league"))
                n_errors += len(d.get("errors") or [])
                n_pred += d.get("predicted") or 0
                n_settled += d.get("settled") or 0
    if leagues_done:
        n_pred_id = f"{n_pred:,}".replace(",", ".")
        lines.append(f"• League runner: {len(leagues_done)} leagues finished, "
                     f"{n_errors} errors, {n_pred_id} new predictions, "
                     f"{n_settled} settlement")
        if n_errors:
            warnings.append(f"league runner recorded {n_errors} errors today")
    else:
        lines.append("• League runner: no league has finished today yet")
        warnings.append("league runner has not produced a summary today yet")

    # --- Key file freshness ----------------------------------------------
    pred_path = os.path.join(BASE, "predictions_upcoming.csv")
    if os.path.exists(pred_path):
        age_h = _age_hours(pred_path, now)
        lines.append(f"• Top-5 prediction file: age {age_h:.1f} hours "
                     f"(API limit {PREDICTIONS_MAX_AGE_HOURS:.0f} hours)")
        if age_h > PREDICTIONS_MAX_AGE_HOURS:
            warnings.append("prediction file exceeds the API staleness limit (48 hours)")
    else:
        lines.append("• Top-5 prediction file: MISSING")
        warnings.append("predictions_upcoming.csv is missing")

    cp_path = os.path.join(BASE, "ta", "corner_params.json")
    if os.path.exists(cp_path):
        age_d = _age_hours(cp_path, now) / 24.0
        lines.append(f"• Corner parameters: age {age_d:.1f} days "
                     f"(gate fails at {CORNER_PARAMS_MAX_AGE_DAYS:.0f} "
                     "days; manual refit)")
        if age_d >= CORNER_PARAMS_MAX_AGE_DAYS:
            warnings.append("corner parameters have ALREADY passed the 14-day gate "
                            "— the corner step will fail; refit manually now")
        elif age_d >= CORNER_PARAMS_WARN_DAYS:
            warnings.append(f"corner parameters are {age_d:.1f} days old — "
                            "refit manually before reaching 14 days")
    else:
        lines.append("• Corner parameters: MISSING")
        warnings.append("ta/corner_params.json is missing")

    # --- Warnings ----------------------------------------------------------
    if warnings:
        lines.append("⚠ Warnings: " + "; ".join(warnings))
    else:
        lines.append("✓ No warnings — all paths healthy.")

    print("\n".join(lines))


if __name__ == "__main__":
    main()
