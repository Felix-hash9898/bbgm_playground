"""Validate fresh native runs and the frozen code used to produce them."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
from collections import Counter
from itertools import product

STUDY = Path("analysis/player-aging-calibration")
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
STARTS = (2011, 2016, 2018)
ARMS = ("OLD", "PD9U")
SEEDS = (11, 29)
RATINGS = (
    "hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft",
    "fg", "tp", "oiq", "diq", "drb", "pss", "reb",
)
OLD = "fb38275a0620da10cad5aef1955cf86ce4e45931"
FROZEN = "a95cfd740b4f01407317c0600273b347b4a9905f"
SOURCE = Path("src/worker/core/player")
DRAFT = Path("src/worker/core/draft/genPlayersWithoutSaving.ts")
CANDIDATE = STUDY / "cloud/pd"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_payload(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def hash_lines(lines):
    return dict((path, digest) for digest, path in (s.split(maxsplit=1) for s in lines))


def expected_source(repo, arm, commit):
    expected = {
        str(DRAFT): sha(git(repo, "show", f"{OLD}:{DRAFT}")),
        str(SOURCE / "genRatings.basketball.ts"): sha(
            git(repo, "show", f"{OLD}:{SOURCE}/genRatings.basketball.ts")
        ),
        str(CANDIDATE / "pd-audit.test.ts"): sha(
            git(repo, "show", f"{commit}:{CANDIDATE}/pd-audit.test.ts")
        ),
    }
    if arm == "OLD":
        for file in ("develop.ts", "developSeason.basketball.ts"):
            p = SOURCE / file
            expected[str(p)] = sha(git(repo, "show", f"{OLD}:{p}"))
    else:
        mappings = {
            "develop.ts": (FROZEN, CANDIDATE / "develop.pd.ts"),
            "developSeason.basketball.ts": (commit, CANDIDATE / "pd9u-audit-adapter.ts"),
            "growthAuditOld.basketball.ts": (OLD, SOURCE / "developSeason.basketball.ts"),
            "growthAuditPD9U.basketball.ts": (FROZEN, CANDIDATE / "developSeason.pd.basketball.ts"),
            "growthPD.basketball.json": (FROZEN, CANDIDATE / "PD9U.json"),
            "entryPD.basketball.json": (FROZEN, CANDIDATE / "NONE.json"),
            "genPD.basketball.json": (FROZEN, CANDIDATE / "NONEG.json"),
        }
        for file, (ref, p) in mappings.items():
            expected[str(SOURCE / file)] = sha(git(repo, "show", f"{ref}:{p}"))
    return expected


def load_verified(root, repo, commit):
    audits, openings, receipts = {}, {}, []
    src = git(repo, "rev-parse", f"{OLD}:src").decode().strip()
    require(src == git(repo, "rev-parse", f"{FROZEN}:src").decode().strip(), "Base and candidate src trees differ")
    for path in ("data", "package.json", "pnpm-lock.yaml"):
        hashes = {git(repo, "rev-parse", f"{ref}:{path}") for ref in (OLD, FROZEN, commit)}
        require(len(hashes) == 1, f"Mismatched simulation inputs at {path}")
    processed = sorted(root.glob("*/source.txt"))
    ids = set()
    for source_file in processed:
        directory = source_file.parent
        run, arm, start, seed, years, mode = (directory / "cell.txt").read_text().split()
        start, seed, years = int(start), int(seed), int(years)
        identity = (start, seed, arm)
        ids.add(run)
        require(directory.name == f"{mode}__{arm}__{start}__{seed}", f"Wrong directory for {identity}")
        received_commit, received_src, *code_checksums = source_file.read_text().splitlines()
        require((received_commit, received_src) == (commit, src), f"source tree at {directory}")
        require(hash_lines(code_checksums) == expected_source(repo, arm, commit), f"source hashes at {directory}")
        checksums = hash_lines((directory / "sha256.txt").read_text().splitlines())
        for name, digest in checksums.items():
            require(sha((directory / name).read_bytes()) == digest, f"checksum mismatch {directory / name}")
        require("1 passed" in (directory / "vitest.log").read_text(), f"native Vitest output at {directory}")
        beat = [json.loads(s) for s in (directory / "heartbeat.jsonl").read_text().splitlines()]
        require(not any(b["event"] in {"error", "failed"} for b in beat), f"native worker failure in {directory}")
        if years == 0:
            require(mode == "candidate" and arm == "PD9U" and "probe.json" in checksums, f"invalid probe {identity}")
            payload = json.loads((directory / "probe.json").read_text())
            require(payload["games"] > 0 and identity not in openings, f"probe did not play {identity}")
            openings[identity] = payload
            draft_counts, trace_counts = None, None
        else:
            file = f"full__{start}__{arm}__{seed}.json.gz"
            require(years == 10 and mode == "shared" and file in checksums, f"invalid full run {identity}")
            payload = read_payload(directory / file)
            require(payload["years"] == years and payload["selfTest"]["ok"], f"invalid self-test {identity}")
            require(identity not in audits, f"duplicate run {identity}")
            targets = list(range(start + 1, start + 11))
            require([x["season"] for x in payload["snapshots"]] == targets, f"missing target seasons {identity}")
            require([x["season"] for x in beat if x["event"] == "completed"] == targets, f"missing completion beat {identity}")
            require([x["season"] for x in payload["draftClasses"]] == [start] + targets, f"missing draft cohorts {identity}")
            require(all(len(s["teamRecords"]) == 30 for s in payload["snapshots"]), f"missing teams {identity}")
            require(all(all(row[1] + row[2] >= 60 for row in s["teamRecords"]) for s in payload["snapshots"]), f"incomplete games {identity}")
            require(payload["opening"]["env"]["realPlayerDeterminism"] == 0, f"historical rating override {identity}")
            trace = [dict(zip(payload["developmentTraceKeys"], row, strict=True)) for row in payload["developmentTrace"]]
            trace_counts = dict(sorted(Counter(x["season"] for x in trace).items()))
            require(list(trace_counts) == targets and min(trace_counts.values()) > 300, f"incomplete rating trace {identity}")
            require(len({(x["pid"], x["season"]) for x in trace}) == len(trace), f"duplicate transitions {identity}")
            for x in trace:
                before, after = x["before"], x["after"]
                require(len(before) == len(after) == len(RATINGS), f"incomplete transition values {identity}")
                require(all(0 <= r <= 100 and int(r) == r for r in before + after), f"invalid rating {identity}")
                require(after[0] - before[0] in (0, 1, 2) and (x["age"] <= 21 or after[0] == before[0]), f"height invariant {identity}")
                require(not x["locked"] or before == after, f"locked rating change {identity}")
            draft_counts = {
                d["season"]: {
                    "real": sum(bool(p["real"] and p["srID"]) for p in d["prospects"]),
                    "total": len(d["prospects"]),
                }
                for d in payload["draftClasses"]
            }
            audits[identity] = payload
        require((payload["start"], payload["seed"], payload["arm"]) == identity, f"mixed payload {directory}")
        require(tuple(payload["ratingKeys"]) == RATINGS, f"rating key mismatch {identity}")
        receipts.append(
            {"run": run, "cell": directory.name, "source": received_commit, "game_source": src,
             "opening": payload["opening"], "trace_counts": trace_counts, "draft_counts": draft_counts,
             "checksums": checksums}
        )
    expected = {(s, s * 100 + i, arm) for s, i, arm in product(STARTS, SEEDS, ARMS)}
    require(len(ids) == 1, f"unexpected run IDs {ids}")
    require(set(audits) == expected, f"missing or unexpected run cells {expected ^ set(audits)}")
    require(set(openings) == {(s, s * 100 + SEEDS[0], "PD9U") for s in STARTS}, "missing natural opening probes")
    for start, offset in product(STARTS, SEEDS):
        seed = start * 100 + offset
        a, b = (audits[start, seed, arm] for arm in ARMS)
        for key in ("opening", "openingAbility", "openingMarket"):
            require(a[key] == b[key], f"{start}/{seed} opening differs in {key}")
        require(a["draftClasses"][0] == b["draftClasses"][0], f"{start}/{seed} opening draft class differs")
    return audits, openings, receipts


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("artifact_directory", type=Path)
    cli.add_argument("commit")
    cli.add_argument("--git", type=Path, default=REPO, help="Clone containing the audit commit")
    cli.add_argument("--out", type=Path, default=HERE / "tables" / "integrity.json")
    args = cli.parse_args()
    cells, probes, receipts = load_verified(args.artifact_directory, args.git, args.commit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"cells": receipts, "paired_openings": len(cells) // 2}, indent=2) + "\n")
    print(f"Verified {len(cells)} native ten-season cells, {len(cells) // 2} identical paired openings and {len(probes)} natural opening probes.")
