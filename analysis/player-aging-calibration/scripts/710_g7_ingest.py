"""Growth round 7, study 10: ingest native candidate runs into the independent audit's player-year format.

usage: 710_g7_ingest.py RUN_DIR [RUN_DIR ...]
       G7_INGEST_OUT=results/g7/holdout_player_years.parquet G7_NO_BASE=1 710_g7_ingest.py HOLDOUT_RUN_DIR
         (held-out seeds: OLD and PD9U come from the same run, so the audit's rows are not appended)
Each RUN_DIR holds the downloaded artifacts <opening>__<arm>__<start>__<seed>/ of one workflow run. Checks per cell:
sha256 receipts, Vitest '1 passed', no error heartbeat, self-test ok, ten consecutive target seasons, source commit
recorded. Rows are rebuilt with the audit's own reconstruct() and rates_and_positions() (player_paths/build_paths.py),
then appended to the audit's OLD / PD9U rows (same openings and seeds) as results/g7/native_player_years_g7.parquet.
"""
import gzip
import hashlib
import json
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PP = ROOT / "results/pd9u_independent/player_paths"
sys.path.insert(0, str(PP))
sys.path.insert(0, str(PP.parent))
import build_paths as B  # noqa: E402


def check_cell(d: Path):
    run, arm, start, seed, years, mode = (d / "cell.txt").read_text().split()
    assert d.name == f"{mode}__{arm}__{start}__{seed}", d
    for line in (d / "sha256.txt").read_text().splitlines():
        digest, name = line.split()
        assert hashlib.sha256((d / name).read_bytes()).hexdigest() == digest, f"checksum {d / name}"
    assert "1 passed" in (d / "vitest.log").read_text(), f"vitest {d}"
    beats = [json.loads(s) for s in (d / "heartbeat.jsonl").read_text().splitlines()]
    assert not any(b["event"] in {"error", "failed"} for b in beats), f"heartbeat {d}"
    commit = (d / "source.txt").read_text().splitlines()[0]
    payload = B.read_payload(d / f"full__{start}__{arm}__{seed}.json.gz")
    assert payload["selfTest"]["ok"] and payload["years"] == int(years) in (10, 20), f"self-test {d}"
    assert [x["season"] for x in payload["snapshots"]] == list(range(int(start) + 1, int(start) + int(years) + 1)), f"seasons {d}"
    return payload, {"run": run, "arm": arm, "start": int(start), "seed": int(seed), "commit": commit}


def main(dirs):
    rows, receipts = [], []
    for root in dirs:
        for d in sorted(Path(root).glob("shared__*")):
            payload, rec = check_cell(d)
            r, people, used = B.reconstruct(payload)
            rows.extend(r)
            receipts.append({**rec, "rows": len(r), "direct_growth_rows": used})
            print(rec, len(r), used)
    new = B.rates_and_positions(rows)
    base = pd.read_parquet(PP / "tables/native_player_years.parquet")
    new = new[base.columns.intersection(new.columns)]
    out = new if os.environ.get("G7_NO_BASE") else pd.concat([base, new], ignore_index=True)
    assert not out.duplicated(["arm", "start", "seed", "pid", "season"]).any()
    dest = Path(os.environ.get("G7_INGEST_OUT") or ROOT / "results/g7/native_player_years_g7.parquet")
    out.to_parquet(dest, index=False)
    json.dump(receipts, open(dest.with_name(dest.stem.replace("player_years", "receipts") + ".json"), "w"), indent=1)
    print(out.groupby("arm").size().to_dict())


if __name__ == "__main__":
    main(sys.argv[1:])
