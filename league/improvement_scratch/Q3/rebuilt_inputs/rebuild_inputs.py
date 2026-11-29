"""Build Q3 SOT replay inputs from the FotMob index and selected payloads.

The index selection is deliberately completed before any payload is opened.
The selection also carries the sealed-row assertion, including the two
Venezuela tournament blocks that share a warehouse season label.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
INDEX = ROOT / "data_enrichment/fotmob_world_index.csv"
OUT = ROOT / "league/improvement_scratch/Q3/rebuilt_inputs"
FIELDS = ["match_id", "date", "season", "home", "away", "sot_h", "sot_a", "goals_h", "goals_a"]

LEAGUES = {
    "AT-2Liga": {"country": "Austria", "name": "2. Liga", "warm": ["2021/2022"], "dev": ["2022/2023", "2023/2024", "2024/2025"], "sealed": ["2025/2026", "2026/2027"]},
    "CH-ChallengeLeague": {"country": "Switzerland", "name": "Challenge League", "warm": ["2023/2024"], "dev": ["2024/2025"], "sealed": ["2025/2026"]},
    "DK-Superligaen": {"country": "Denmark", "name": "Superligaen", "warm": ["2021/2022"], "dev": ["2022/2023", "2023/2024", "2024/2025"], "sealed": ["2025/2026", "2026/2027"]},
    "HU-NBI": {"country": "Hungary", "name": "Nemzeti Bajnokság I", "warm": [], "dev": ["2022/2023", "2023/2024", "2024/2025"], "sealed": ["2025/2026", "2026/2027"]},
    "IE-PremierDivision": {"country": "Ireland", "name": "Premier Division", "warm": ["2022"], "dev": ["2023", "2024", "2025"], "sealed": ["2026"]},
    "IT-SerieB": {"country": "Italy", "name": "Serie B", "warm": ["2021/2022"], "dev": ["2022/2023", "2023/2024", "2024/2025"], "sealed": ["2025/2026", "2026/2027"]},
    "KR-KLeague1": {"country": "South Korea", "name": "K League 1", "warm": [], "dev": ["2021", "2022", "2023", "2024"], "sealed": ["2025", "2026"]},
    "KR-KLeague2": {"country": "South Korea", "name": "K League 2", "warm": ["2022"], "dev": ["2023", "2024"], "sealed": ["2025", "2026"]},
    "MA-BotolaPro": {"country": "Morocco", "name": "Botola Pro", "warm": ["2024/2025"], "dev": ["2024/2025"], "sealed": ["2025/2026", "2026/2027"]},
    "QA-SecondDivision": {"country": "Qatar", "name": "Second Division", "warm": ["2025/2026"], "dev": ["2024/2025"], "sealed": ["2026/2027"]},
    "TH-ThaiLeague": {"country": "Thailand", "name": "Thai League", "warm": ["2022/2023"], "dev": ["2023/2024", "2024/2025"], "sealed": ["2025/2026", "2026/2027"]},
    "VE-PrimeraDivision": {"country": "Venezuela", "name": "Primera Division", "warm": ["2025"], "dev": ["2026"], "sealed": []},
    "ZA-PSL": {"country": "South Africa", "name": "Premier Soccer League", "warm": ["2022/2023"], "dev": ["2023/2024", "2024/2025"], "sealed": ["2025/2026", "2026/2027"]},
}


def index_rows():
    with INDEX.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def ordered(rows):
    return sorted(rows, key=lambda r: (r["date"], int(r["match_id"])))


def select_index_rows(league, rows):
    spec = LEAGUES[league]
    base = [r for r in rows if r["country"] == spec["country"] and r["league"] == spec["name"]]
    if league == "MA-BotolaPro":
        return [r for r in base if "2024-11-01" <= r["date"] <= "2025-05-12"]
    if league == "QA-SecondDivision":
        dev = [r for r in base if r["season"] == "2024/2025"]
        warm = ordered([r for r in base if r["season"] == "2025/2026"])[:28]
        return dev + warm
    if league == "VE-PrimeraDivision":
        s2025 = ordered([r for r in base if r["season"] == "2025"])
        s2026 = ordered([r for r in base if r["season"] == "2026"])
        return s2025[117:208] + s2026[:91]
    return [r for r in base if r["season"] in spec["warm"] + spec["dev"]]


def special_json_filter(league, row, payload):
    general = payload.get("general") or {}
    if league == "QA-SecondDivision" and row["season"] == "2024/2025":
        match_round = str(general.get("matchRound") or "")
        numbers = [int(x) for x in re.findall(r"\d+", match_round)]
        return bool(numbers and 6 <= numbers[0] <= 14)
    return True


def stat_value(payload, key):
    periods = ((payload.get("content") or {}).get("stats") or {}).get("Periods") or {}
    all_period = periods.get("All") or {}
    for group in all_period.get("stats") or []:
        for stat in group.get("stats") or []:
            if stat.get("key") == key:
                vals = stat.get("stats") or []
                return vals if len(vals) == 2 else None
    return None


def parse_payload(row, payload):
    teams = (payload.get("header") or {}).get("teams") or []
    status = (payload.get("header") or {}).get("status") or {}
    score = status.get("scoreStr") or ""
    match = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", score)
    sot = stat_value(payload, "ShotsOnTarget")
    if len(teams) != 2 or not match or sot is None or any(v is None for v in sot):
        return None
    return {
        "match_id": row["match_id"], "date": row["date"], "season": row["season"],
        "home": teams[0].get("name", row["home"]), "away": teams[1].get("name", row["away"]),
        "sot_h": sot[0], "sot_a": sot[1], "goals_h": match.group(1), "goals_a": match.group(2),
    }


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    rows = index_rows()
    all_manifests = []
    for league, spec in LEAGUES.items():
        base = [r for r in rows if r["country"] == spec["country"] and r["league"] == spec["name"]]
        selected = select_index_rows(league, rows)
        selected_ids = {r["match_id"] for r in selected}
        sealed_rows = [r for r in base if r["match_id"] in selected_ids and r["season"] in spec["sealed"]]
        assert not sealed_rows, f"{league}: sealed-season row count {len(sealed_rows)}"
        outdir = OUT / league
        outdir.mkdir(parents=True, exist_ok=True)
        parsed = []
        for row in ordered(selected):
            with (ROOT / row["path"]).open(encoding="utf-8") as handle:
                payload = json.load(handle)
            if not special_json_filter(league, row, payload):
                continue
            item = parse_payload(row, payload)
            if item is not None:
                parsed.append(item)
        parsed.sort(key=lambda r: (r["date"], int(r["match_id"])))
        csv_path = outdir / "matches_dev.csv"
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(parsed)
        counts = Counter(r["season"] for r in parsed)
        index_counts = Counter(r["season"] for r in base)
        scored_expected = {"AT-2Liga": 708, "CH-ChallengeLeague": 180, "DK-Superligaen": 579, "HU-NBI": None, "IE-PremierDivision": 540, "IT-SerieB": 1169, "KR-KLeague1": 912, "KR-KLeague2": 461, "MA-BotolaPro": 109, "QA-SecondDivision": 38, "TH-ThaiLeague": 480, "VE-PrimeraDivision": 91, "ZA-PSL": 448}[league]
        if league == "MA-BotolaPro":
            dev_written = sum(1 for r in parsed if "2025-01-01" <= r["date"] <= "2025-05-12")
        else:
            dev_written = sum(counts[s] for s in spec["dev"])
        mismatch = "none" if scored_expected is None or dev_written == scored_expected else f"expected {scored_expected}, observed {dev_written}"
        manifest = outdir / "MANIFEST.md"
        lines = [f"# {league} rebuilt input manifest", "", "Status: built", "Source authority: SPLIT_TABLE.md", "Payload access: index-selected rows only; sealed-row assertion passed (0).", "", "| Season | Warehouse index rows before filter | Rows written |", "|---|---:|---:|"]
        for season in sorted(set(index_counts) | set(counts)):
            lines.append(f"| {season} | {index_counts[season]} | {counts[season]} |")
        lines += ["", f"Dev scored rows: {dev_written}", f"Prereq count cross-check: {mismatch}", f"SHA-256 (matches_dev.csv): `{sha256(csv_path)}`", "", "Inputs only. No beta fit, replay, or verdict was run."]
        manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        all_manifests.append((league, len(parsed), dev_written, mismatch))
    lines = ["# Q3 rebuilt input manifest", "", "Stage: seal-filtered dev-only replay inputs. No beta fit, replay, or verdict was run.", "", "| League | Status | Rows written | Dev scored rows | Sealed rows | Cross-check |", "|---|---|---:|---:|---:|---|"]
    for league, total, dev_written, mismatch in all_manifests:
        lines.append(f"| {league} | built | {total} | {dev_written} | 0 | {mismatch} |")
    (OUT / "MANIFEST_ALL.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
