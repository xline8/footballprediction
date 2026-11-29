#!/usr/bin/env python3
import argparse
import json
import math
from pathlib import Path


def read_jsonl(path):
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def log_loss(probability, outcome):
    probability = min(max(probability, 1e-15), 1 - 1e-15)
    return -(outcome * math.log(probability) + (1 - outcome) * math.log(1 - probability))


def collect_predictions(root, from_date):
    picks = {}
    for path in sorted((root / "league").glob("*/predictions/ledger.jsonl")):
        league = path.parent.parent.name
        for row in read_jsonl(path):
            if (
                row.get("market") == "sot"
                and row.get("primary_line") == 8.5
                and row.get("run_date", "") >= from_date
            ):
                picks[(league, row["match_id"])] = {
                    "league": league,
                    "match_id": row["match_id"],
                    "p_ship": row["p_over_primary"],
                }
    return [pick for pick in picks.values() if pick["p_ship"] > 0.5]


def collect_settlements(root):
    settlements = {}
    for path in sorted((root / "league").glob("*/reports/grading_ledger.jsonl")):
        league = path.parent.parent.name
        for row in read_jsonl(path):
            if row.get("market") == "sot":
                settlements[(league, row["match_id"])] = row
    return settlements


def calculate(root, from_date):
    scoped = collect_predictions(root, from_date)
    settlements = collect_settlements(root)
    settled = []
    join_mismatches = 0
    for pick in scoped:
        grading = settlements.get((pick["league"], pick["match_id"]))
        if grading is None or "actual_total" not in grading:
            continue
        outcome = int(grading["actual_total"] > 8.5)
        if grading.get("chosen_side") == "over" and grading.get("primary_line") == 8.5:
            if bool(grading.get("hit")) != bool(outcome):
                join_mismatches += 1
        pick = dict(pick)
        pick["outcome"] = outcome
        pick["p_adj"] = min(pick["p_ship"] + 0.07, 0.97)
        settled.append(pick)

    n = len(settled)
    hit_rate = sum(row["outcome"] for row in settled) / n if n else None
    mean_p_ship = sum(row["p_ship"] for row in settled) / n if n else None
    mean_p_adj = sum(row["p_adj"] for row in settled) / n if n else None
    gap_ship = hit_rate - mean_p_ship if n else None
    gap_adj = hit_rate - mean_p_adj if n else None
    ll_ship = sum(log_loss(row["p_ship"], row["outcome"]) for row in settled) / n if n else None
    ll_adj = sum(log_loss(row["p_adj"], row["outcome"]) for row in settled) / n if n else None
    se_adj = math.sqrt(hit_rate * (1 - hit_rate) / n) if n else None
    leg_i = n >= 150 and abs(gap_adj) <= se_adj and abs(gap_adj) < abs(gap_ship)
    leg_ii = n >= 150 and ll_adj <= ll_ship
    gate = {
        "status": "PENDING" if n < 150 else ("PASS" if leg_i and leg_ii else "FAIL"),
        "leg_i": leg_i if n >= 150 else None,
        "leg_ii": leg_ii if n >= 150 else None,
    }
    return {
        "from_date": from_date,
        "n_scoped_total": len(scoped),
        "n_settled": n,
        "join_mismatches": join_mismatches,
        "stats": {
            "hit_rate": hit_rate,
            "mean_p_ship": mean_p_ship,
            "calibration_gap_ship": gap_ship,
            "mean_log_loss_ship": ll_ship,
            "mean_p_adj": mean_p_adj,
            "calibration_gap_adj": gap_adj,
            "mean_log_loss_adj": ll_adj,
            "se_adj_gap": se_adj,
        },
        "gate": gate,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-date", default="2026-11-30")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--replay-check", action="store_true")
    args = parser.parse_args()
    from_date = "2026-11-09" if args.replay_check else args.from_date
    state = calculate(args.root, from_date)
    output = args.root / "league" / "shadow_q1" / ("state_replay.json" if args.replay_check else "state.json")
    output.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    stats = state["stats"]
    hit_rate = "n/a" if stats["hit_rate"] is None else f"{stats['hit_rate']:.4f}"
    mean_p_ship = "n/a" if stats["mean_p_ship"] is None else f"{stats['mean_p_ship']:.4f}"
    print(
        f"Q1 {state['gate']['status']}: n={state['n_settled']} settled "
        f"of {state['n_scoped_total']} scoped, hit_rate={hit_rate} "
        f"mean_p_ship={mean_p_ship}"
    )
    if args.replay_check:
        print(
            f"replay settled cell: n={state['n_settled']}, "
            f"hit rate={hit_rate}, mean p_ship={mean_p_ship}"
        )


if __name__ == "__main__":
    main()
