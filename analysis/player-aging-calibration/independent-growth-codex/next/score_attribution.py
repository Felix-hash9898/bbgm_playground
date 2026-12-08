"""Verify fixed native matchups and show rotation and per-minute effects."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

import pandas as pd


def score(artifact, commit, out, profiles=6):
    source, tree = (artifact / "source.txt").read_text().splitlines()
    assert source == commit and tree == "e57386bdde1509a7427c5c4033beb61aa24a6a7b"
    checksum, filename = (artifact / "sha256.txt").read_text().split()
    assert filename == "attribution.json"
    raw = (artifact / filename).read_bytes()
    assert sha256(raw).hexdigest() == checksum
    log = re.sub(r"\x1b\[[0-9;]*m", "", (artifact / "vitest.log").read_text())
    assert "2 passed" in log
    payload = json.loads(raw)
    rows = pd.DataFrame(payload["rows"])
    assert rows.id.nunique() == profiles and len(rows) == profiles * 6 * 2 * 12
    assert rows.groupby(["id", "arm", "mode"]).replicate.nunique().eq(12).all()
    keys = ["id", "mode", "replicate"]
    before = rows[rows.arm.eq("opening")].set_index(keys)
    ages = rows[rows.arm.eq("age only")].set_index(keys)
    assert before.drop(columns=["arm", "age"]).equals(ages.drop(columns=["arm", "age"]))

    group = rows.groupby(["id", "mode", "arm"], as_index=False)
    table = group.agg(
        n=("replicate", "size"), age=("age", "first"), ovr=("ovr", "first"), mean_rank=("teamRank", "mean"),
        target_minutes=("plan", "mean"), minutes=("min", "mean"), total_minutes=("min", "sum"),
        **{k: (k, "sum") for k in ("pts", "fga", "tpa", "fta", "ast", "tov", "trb", "won")},
    )
    for stat in ("pts", "fga", "tpa", "fta", "ast", "tov", "trb"):
        table[stat + "_per36"] = table[stat].mul(36).div(table.total_minutes.where(table.total_minutes.gt(0)))
    table["three_share"] = table.tpa.div(table.fga.where(table.fga.gt(0)))
    out.mkdir(parents=True, exist_ok=True)
    table.to_csv(out / "fixed_game_effects.csv", index=False, float_format="%.6f")
    pd.DataFrame(payload["retirement"]).to_csv(out / "fixed_retirement_risk.csv", index=False, float_format="%.6f")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("artifact", type=Path)
    cli.add_argument("--commit", required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--profiles", type=int, default=6)
    args = cli.parse_args()
    score(args.artifact, args.commit, args.out, args.profiles)


if __name__ == "__main__":
    main()
