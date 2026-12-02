"""Audit the matched workload and summarize timings on the Actions runner."""
from collections import defaultdict
import json
from math import ceil
import os
from pathlib import Path
from statistics import median
import sys

source, destination = map(Path, sys.argv[1:3])
data = json.loads(source.read_text())
variants = tuple(os.environ.get("BBGM_LONG_VARIANTS", "official,playground,playground-optimized,growth-k-integrated").split(","))
sizes = ("real", "extended")
requests = os.environ.get("BBGM_LONG_MODES", "day,week,month,season").split(",")
modes = tuple(m for m in requests if m != "season") + (("regular-season", "playoffs") if "season" in requests else ())
stage_names = ("GameSim", "idbCommitWait", "idbQueue", "nativeLeagueWrite",
               "historyEncoding", "uiRealtimeRoundTrip", "uiCoalescedRoundTrip", "toUI.realtimeUpdate",
               "checkpointClone.players", "playerJournalCompact", "playerJournalDiff", "youngRotation",
               "loadTeams", "advancedStats", "processDayOver", "checkOtherRosters")
errors = list(data["errors"])
rows_by_key = defaultdict(list)
for s in data["samples"]:
    rows_by_key[s["checkpoint"], s["mode"], s["variant"]].append(s)


def median_stat(values):
    values = sorted(x for x in values if x is not None)
    if not values:
        return None
    return {"n": len(values), "p50": round(median(values), 1),
            "p95": round(values[ceil(len(values) * 0.95) - 1], 1)}

def logical_opening(data):
    return {key: value for key, value in data.items() if key != "playerJournalEntries"}


groups = {}
paired = []
print("| History | Variant | Request | Games | Days | First score ms | Frame ms | GameSim ms | Commit wait ms | Write tx |")
print("|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
for size in sizes:
    for mode in modes:
        for variant in variants:
            samples = rows_by_key[size, mode, variant]
            if len(samples) != (3 if mode == "day" else 1):
                errors.append({"missingOrExtra": [size, mode, variant], "n": len(samples)})
                continue
            stages = {
                stage: median_stat([s["worker"]["stages"].get(stage, {}).get("ms") for s in samples])
                for stage in stage_names
            }
            tx = [s["worker"]["stages"].get("nativeLeagueWrite", {}).get("calls", 0) for s in samples]
            timing = {key: median_stat([s["timing"].get(key) for s in samples])
                      for key in ("scoreMs", "committedScoreMs", "pendingScoreMs", "frameMs", "replyMs", "replyFrameMs")}
            game_mu = sum(s["games"] for s in samples) / len(samples)
            row = {
                "games": [s["games"] for s in samples],
                "days": [s["dayCalls"] for s in samples],
                "nativeWriteTx": tx,
                "perGameFrameMs": median_stat([s["timing"]["frameMs"] / s["games"] for s in samples]),
                "timing": timing,
                "worker": stages,
            }
            if mode == "day":
                row["coldFrameMs"] = samples[0]["timing"]["frameMs"]
                row["warmFrameMs"] = median_stat([s["timing"]["frameMs"] for s in samples[1:]])
                diagnostics = rows_by_key[size, "day-diagnostic", variant]
                if len(diagnostics) != 1:
                    errors.append({"diagnosticCoverage": [size, variant], "n": len(diagnostics)})
                else:
                    row["diagnosticPlayerPutBytes"] = diagnostics[0]["worker"]["stages"].get(
                        "idb.players.put.jsonBytes", {}).get("calls")
            if mode == "week" and os.environ.get("BBGM_LONG_PARITY_PROFILE") == "1" and size == "extended":
                diagnostics = rows_by_key[size, "week-diagnostic", variant]
                if len(diagnostics) != 1:
                    errors.append({"weeklyStorageCoverage": [size, variant], "n": len(diagnostics)})
                else:
                    row["weeklyStorageRequests"] = {
                        name: entry["calls"] for name, entry in diagnostics[0]["worker"]["stages"].items()
                        if name.startswith(("idb.players.", "idb.playerDayJournal."))
                    }
            groups.setdefault(size, {}).setdefault(mode, {})[variant] = row
            score = timing["scoreMs"]["p50"] if timing["scoreMs"] else "—"
            frame = timing["frameMs"]["p50"]
            cpu = stages["GameSim"]["p50"]
            commit = stages["idbCommitWait"]["p50"] if stages["idbCommitWait"] else "—"
            print(f"| {size} | {variant} | {mode} | {game_mu:g} | {median(row['days']):g} | {score} | {frame} | {cpu} | {commit} | {median(tx):g} |")
        comparison_candidates = [("playground", "playground-optimized"),
                                 ("growth-k-integrated", "growth-k-parity"),
                                 ("parity-retained", "parity-hotspots")]
        comparison_candidates.extend(("playground-optimized", target)
                                     for target in ("combined-save", "daily-journal", "parity-candidate", "parity-retained"))
        comparisons = [(baseline, candidate) for baseline, candidate in comparison_candidates
                       if baseline in variants and candidate in variants]
        for baseline, candidate in comparisons:
            before = rows_by_key[size, mode, baseline]
            after = rows_by_key[size, mode, candidate]
            for left, right in zip(before, after):
                test = {
                    "size": size, "mode": mode, "repetition": left["repetition"], "candidate": candidate,
                    "workloadMatch": (
                        left["games"] == right["games"] and left["dayCalls"] == right["dayCalls"]
                        and logical_opening(left["before"]) == logical_opening(right["before"])
                    ),
                    "rngMatch": left["worker"]["draws"] == right["worker"]["draws"],
                }
                if "stores" in left["after"] and "stores" in right["after"]:
                    test["differentLogicalStores"] = [
                        k for k, value in left["after"]["stores"].items()
                        if value["hash"] != right["after"]["stores"].get(k, {}).get("hash")
                    ]
                paired.append(test)

summary = {
    "environment": data["environment"],
    "sharedOpening": data["checkpoints"],
    "workloads": data["workloads"],
    "groups": groups,
    "seasons": data["seasonRuns"],
    "seasonContinuations": data.get("seasonContinuations", []),
    "playgroundEquivalence": paired,
    "errors": errors,
}
destination.write_text(json.dumps(summary, indent=2) + "\n")
if errors:
    raise SystemExit(f"Coverage errors: {json.dumps(errors)}")
if "season" in requests and len(data["seasonRuns"]) != len(sizes) * len(variants):
    raise SystemExit(f"Incomplete season coverage: {len(data['seasonRuns'])}")
