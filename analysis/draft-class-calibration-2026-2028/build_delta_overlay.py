#!/usr/bin/env python3
"""Build source-versioned rating deltas from League 13 exports and v0.2 patches."""
from __future__ import annotations

import json
import gzip
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESEARCH = ROOT / "analysis/draft-class-calibration-2026-2028"
SOURCE = RESEARCH / "source-v0.2"
EXPORTS = Path(os.environ.get("BBGM_LEAGUE_EXPORTS", Path.home() / "Downloads"))
GROWTH_EXPORT = EXPORTS / "BBGM_League_13_2027_regular_season_22-10.json.gz"
KEYS = ("hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "diq", "oiq", "drb", "pss", "reb")

def read_export(year: int) -> dict[str, dict]:
    path = EXPORTS / f"BBGM_draft_class_League_13_{year}{'-2' if year == 2026 else ''}.json"
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return {
        p["srID"]: {"draftYear": p.get("draft", {}).get("year"), "ratings": p["ratings"][-1]}
        for p in data["players"]
        if p.get("srID") and p.get("ratings")
    }

output = {"version": "2026-2028-v0.2-delta1", "sourceCommit": "358dfaf71b48c80260d9c6b658bd07c4de640cbf", "keys": list(KEYS), "classes": {}}
growth_league = json.load(gzip.open(GROWTH_EXPORT, "rt", encoding="utf-8"))
growth_2026 = {
    p["srID"]: {key: p["ratings"][-1][key] for key in KEYS}
    for p in growth_league["players"]
    if p.get("srID")
    and p.get("draft", {}).get("year") == 2026
    and p.get("ratings", [{}])[-1].get("season") == 2027
}
seen_patch_ids: dict[str, int] = {}
for year in (2026, 2027, 2028):
    patch = json.loads((SOURCE / f"{year}-v0.2__patch.json").read_text())
    baseline = read_export(year)
    players = {}
    zero_delta_players = []
    unmatched_patch_ids = sorted(set(patch) - set(baseline))
    if unmatched_patch_ids:
        raise ValueError(f"{year} patch IDs absent from baseline export: {unmatched_patch_ids}")
    for srid, target in patch.items():
        source = baseline[srid]
        if source["draftYear"] != year:
            raise ValueError(f"{year} patch ID {srid} has baseline draft year {source['draftYear']}")
        previous_year = seen_patch_ids.get(srid)
        if previous_year is not None:
            raise ValueError(f"Duplicate patch ID {srid} in {previous_year} and {year}")
        seen_patch_ids[srid] = year
        deltas = {key: target[key] - source["ratings"][key] for key in KEYS if key in target and target[key] != source["ratings"][key]}
        if deltas:
            players[srid] = deltas
        else:
            zero_delta_players.append(srid)
    output["classes"][str(year)] = {
        "baselineExport": f"BBGM_draft_class_League_13_{year}{'-2' if year == 2026 else ''}.json",
        "playerCount": len(baseline),
        "patchPlayerCount": len(patch),
        "unmatchedPatchIds": unmatched_patch_ids,
        "zeroDeltaPlayers": sorted(zero_delta_players),
        "changedPlayers": len(players),
        "changedAttributes": sum(map(len, players.values())),
        "deltas": players,
    }
(RESEARCH / "candidate-deltas-v0.2.json").write_text(json.dumps(output, indent=2) + "\n")
runtime_data = {
    "version": output["version"],
    "sourceCommit": output["sourceCommit"],
    "classes": {
        year: {
            "baseline": {
                srid: {key: read_export(int(year))[srid]["ratings"][key] for key in KEYS}
                for srid in details["deltas"]
            },
            "growthBaseline": {
                srid: growth_2026[srid]
                for srid in details["deltas"]
                if int(year) == 2026 and srid in growth_2026
            },
            "deltas": details["deltas"],
        }
        for year, details in output["classes"].items()
    },
}
expected_growth_ids = set(output["classes"]["2026"]["deltas"])
missing_growth_ids = expected_growth_ids - set(runtime_data["classes"]["2026"]["growthBaseline"])
if missing_growth_ids:
    raise ValueError(f"Missing 2027 Growth G9 source rows: {sorted(missing_growth_ids)}")
runtime_path = ROOT / "src/worker/core/realRosters/draftProspectCalibration.2026_2028.json"
runtime_path.write_text(json.dumps(runtime_data, separators=(",", ":")) + "\n")
print(json.dumps({year: {k:v for k,v in obj.items() if k!="deltas"} for year,obj in output["classes"].items()}, indent=2))
