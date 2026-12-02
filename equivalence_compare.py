"""Equivalence gate for bisect builds: random draws and logical store contents.

usage: equivalence_compare.py longitudinal.json dumps_dir output.json reference [order...]

Each candidate is compared with the reference build and with the build listed
just before it. Builds named <x>r are reruns of <x> and test determinism.
Exit status is non-zero when any pair that must match differs.
"""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import sys

source, dumps, destination = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
reference = sys.argv[4]
order = sys.argv[5:]
data = json.loads(source.read_text())
samples = defaultdict(dict)
for s in data["samples"]:
    samples[s["checkpoint"], s["mode"], s["repetition"]][s["variant"]] = s


def load(variant, key, store):
    path = dumps / variant / f"{key[0]}-{key[1]}-{key[2]}" / f"{store}.jsonl.gz"
    if not path.exists():
        return None
    rows = {}
    with gzip.open(path, "rt") as handle:
        for line in handle:
            k, row = json.loads(line)
            rows[json.dumps(k)] = row
    return rows


def stores_for(variant, key):
    path = dumps / variant / f"{key[0]}-{key[1]}-{key[2]}"
    return sorted(p.name.removesuffix(".jsonl.gz") for p in path.glob("*.jsonl.gz")) if path.exists() else []


def deep_diff(a, b, path="", out=None, limit=12):
    out = [] if out is None else out
    if len(out) >= limit:
        return out
    if type(a) is not type(b):
        out.append([path, short(a), short(b)])
    elif isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append([f"{path}.{k}", short(a.get(k, "<missing>")), short(b.get(k, "<missing>"))])
            elif a[k] != b[k]:
                deep_diff(a[k], b[k], f"{path}.{k}", out, limit)
            if len(out) >= limit:
                break
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append([f"{path}.length", len(a), len(b)])
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                deep_diff(x, y, f"{path}[{i}]", out, limit)
            if len(out) >= limit:
                break
    elif a != b:
        out.append([path, a, b])
    return out


def short(value):
    text = json.dumps(value)
    return value if len(text) <= 160 else text[:160] + "…"


def stage_draws(sample):
    return {k: v.get("draws") for k, v in sample["worker"]["stages"].items() if v.get("draws")}


def compare(left_name, right_name, key):
    left, right = samples[key].get(left_name), samples[key].get(right_name)
    if left is None or right is None:
        return {"missing": [n for n, s in ((left_name, left), (right_name, right)) if s is None]}
    result = {
        "games": [left["games"], right["games"]],
        "days": [left["dayCalls"], right["dayCalls"]],
        "draws": [left["worker"]["draws"], right["worker"]["draws"]],
        "openingMatch": {k: v for k, v in left["before"].items() if k != "playerJournalEntries"}
        == {k: v for k, v in right["before"].items() if k != "playerJournalEntries"},
    }
    result["workloadMatch"] = result["openingMatch"] and left["games"] == right["games"] and left["dayCalls"] == right["dayCalls"]
    result["rngMatch"] = left["worker"]["draws"] == right["worker"]["draws"]
    lg, rg = left["worker"].get("gameDraws") or [], right["worker"].get("gameDraws") or []
    first = next((i for i, (x, y) in enumerate(zip(lg, rg)) if x != y), None)
    if first is None and len(lg) != len(rg):
        first = min(len(lg), len(rg))
    if first is not None:
        result["firstGameDrawDiff"] = {"index": first, "left": lg[first:first + 3], "right": rg[first:first + 3],
                                       "gamesLeft": len(lg), "gamesRight": len(rg)}
    lb, rb = left["worker"].get("boundaries") or [], right["worker"].get("boundaries") or []
    day = next((i for i, (x, y) in enumerate(zip(lb, rb)) if x.get("draws") != y.get("draws") or x.get("games") != y.get("games")), None)
    if day is not None:
        result["firstDayBoundaryDiff"] = {"day": day, "left": lb[day], "right": rb[day]}
    ls, rs = stage_draws(left), stage_draws(right)
    stage_diff = {k: [ls.get(k), rs.get(k)] for k in sorted(set(ls) | set(rs)) if ls.get(k) != rs.get(k)}
    if stage_diff:
        result["stageDrawDiff"] = stage_diff
    if "stores" in left["after"] and "stores" in right["after"]:
        result["differentStoreHashes"] = [k for k, v in left["after"]["stores"].items()
                                          if v["hash"] != right["after"]["stores"].get(k, {}).get("hash")]
    names = sorted(set(stores_for(left_name, key)) | set(stores_for(right_name, key)))
    if names:
        logical = {}
        for name in names:
            a, b = load(left_name, key, name), load(right_name, key, name)
            if a is None or b is None:
                logical[name] = {"missingDump": [a is None, b is None]}
                continue
            only_left = [k for k in a if k not in b]
            only_right = [k for k in b if k not in a]
            changed = [k for k in a if k in b and a[k] != b[k]]
            if only_left or only_right or changed:
                field_counts = defaultdict(int)
                for k in changed:
                    for field in set(a[k]) | set(b[k]):
                        if a[k].get(field) != b[k].get(field):
                            field_counts[field] += 1
                logical[name] = {
                    "rows": [len(a), len(b)], "onlyLeft": len(only_left), "onlyRight": len(only_right),
                    "changed": len(changed), "changedTopFields": dict(sorted(field_counts.items(), key=lambda x: -x[1])[:15]),
                    "examples": [{"key": k, "diff": deep_diff(a[k], b[k])} for k in changed[:4]],
                    "onlyLeftKeys": only_left[:5], "onlyRightKeys": only_right[:5],
                }
        result["logicalStoreDiff"] = logical
        result["logicalMatch"] = not logical
    return result


report = {"reference": reference, "order": order, "pairs": [], "errors": data.get("errors", [])}
failures = []
for key in sorted(samples):
    present = [v for v in order if v in samples[key]]
    for i, variant in enumerate(present):
        targets = []
        if variant != reference:
            targets.append(reference)
        if variant.endswith("r") and variant[:-1] in samples[key]:
            targets.append(variant[:-1])
        elif i > 0 and present[i - 1] != reference:
            targets.append(present[i - 1])
        for target in dict.fromkeys(targets):
            row = {"checkpoint": key[0], "mode": key[1], "repetition": key[2], "left": target, "right": variant,
                   **compare(target, variant, key)}
            report["pairs"].append(row)
            ok = row.get("workloadMatch") and row.get("rngMatch") and row.get("logicalMatch", True)
            if not ok:
                failures.append([key, target, variant])
report["failures"] = failures
destination.write_text(json.dumps(report, indent=1, default=str) + "\n")
print("| sample | left | right | workload | rng | logical | first game draw diff | stage draw diff | stores |")
print("|---|---|---|---|---|---|---|---|---|")
for row in report["pairs"]:
    stores = ",".join(f"{k}:{v.get('changed', '?')}+{v.get('onlyLeft', 0)}/{v.get('onlyRight', 0)}"
                      for k, v in (row.get("logicalStoreDiff") or {}).items())
    print(f"| {row['checkpoint']} {row['mode']} {row['repetition']} | {row['left']} | {row['right']} | "
          f"{row.get('workloadMatch')} | {row.get('rngMatch')} {row.get('draws')} | {row.get('logicalMatch', '—')} | "
          f"{json.dumps(row.get('firstGameDrawDiff'))} | {json.dumps(row.get('stageDrawDiff'))[:200]} | {stores[:200]} |")
if failures:
    raise SystemExit(f"{len(failures)} non-equivalent pairs")
