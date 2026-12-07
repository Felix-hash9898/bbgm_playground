"""Normalize the public NBA Stats draft releases to actual draft calendar years."""

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from nba_evidence import END, HERE, START

URL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/nba_stats_draft/"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("downloads", type=Path)
    cli.add_argument("--out", type=Path, default=HERE / "nba")
    args = cli.parse_args()
    rows, sources = [], []
    for draft_year in range(START, END - 4):
        # Release assets use the end year of the season following the draft.
        path = args.downloads / f"draft_{draft_year + 1}.csv"
        x = pd.read_csv(path).query("draft_type == 'Draft' and round_number in [1, 2]").copy()
        assert x.season.eq(draft_year + 1).all()
        n = len(x)
        assert 57 <= n <= 60 and set(range(1, n + 1)) == set(x.overall_pick)
        assert not x.duplicated(["round_number", "round_pick"]).any()
        x["draftYear"] = draft_year
        x = x.rename(columns={"round_number": "draftRound", "round_pick": "draftPick"})
        rows.append(x[["person_id", "player_name", "draftYear", "draftRound", "draftPick", "overall_pick"]])
        sources.append({"draft_year": draft_year, "url": URL + path.name,
                        "picks": n, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    args.out.mkdir(parents=True, exist_ok=True)
    pd.concat(rows, ignore_index=True).to_csv(args.out / "draft_slots.csv", index=False)
    (args.out / "draft_sources.json").write_text(json.dumps(sources, indent=2) + "\n")


if __name__ == "__main__":
    main()
