"""Follow named careers across paired native cells and actual NBA seasons."""
import argparse
from pathlib import Path
import sys

import pandas as pd

from audit_native import AXES, CELL, HERE, STUDY, table

sys.path.insert(0, str(STUDY))
from nba_evidence import DATA, division, nba_panel

SELECTED = {
    "youngtr01": "established young creator",
    "brownja02": "two-way wing and rising usage",
    "mathube01": "same-team severe technical loss",
    "barnesc01": "minutes hold while tools decline",
    "banede01": "later first-round growth",
    "brunsja01": "second-round creator",
    "vanvlfr01": "undrafted creator",
    "bowmaky01": "rare four-year mature rating breakout",
    "jamesle01": "older primary creator",
    "lopezbr01": "older spacing and rim protection",
    "jordade01": "older interior finisher",
    "korveky01": "older shooting specialist",
}


def native_cases(paths):
    columns = [*CELL, "pid", "slug", "name", "age", "season", "mp82", "ovr", "pot", "first_team", "last_team",
               "regular_record", "season_complete", "gp", "min", "pts", "fga", "tpa", "tp", "fta", "ft", "tov", "ast",
               "fgAtRim", "fgaAtRim", "fgMidRange", "fgaMidRange", "g_usage", "g_dribbling",
               *["r_" + k for k in AXES], *["d_" + k for k in AXES]]
    all_rows = []
    for file in paths:
        x = pd.read_parquet(file, columns=columns)
        x = x[x.slug.isin(SELECTED) & x.ovr.notna()].copy()
        all_rows.append(x)
    d = pd.concat(all_rows, ignore_index=True)
    assert not d.duplicated([*CELL, "pid", "season"]).any()
    return d


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--native", action="append", required=True, type=Path)
    cli.add_argument("--out", type=Path, default=HERE / "results/context")
    a = cli.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    x = native_cases(a.native)
    n = nba_panel(DATA)
    n = n[n.slug.isin(SELECTED)].rename(columns={
        "fg_rim": "fgAtRim", "fga_rim": "fgaAtRim",
        "fg_mid": "fgMidRange", "fga_mid": "fgaMidRange",
    }).assign(arm="NBA", regular_record=True, season_complete=True)
    d = pd.concat([x, n], ignore_index=True)
    d["case"] = d.slug.map(SELECTED)
    for volume in ["pts", "fga", "tpa", "fta", "ast", "fgaAtRim", "fgaMidRange"]:
        d[volume + "36"] = 36 * division(d[volume], d["min"])
    d["plays36"] = 36 * division(d.fga + .44 * d.fta + d.tov, d["min"])
    d["TS"] = division(d.pts, 2 * (d.fga + .44 * d.fta))
    for shots, made, attempts in [
        ("Rim", "fgAtRim", "fgaAtRim"), ("Mid", "fgMidRange", "fgaMidRange"),
        ("Three", "tp", "tpa"), ("FT", "ft", "fta"),
    ]:
        d["pct" + shots] = division(d[made], d[attempts])
    table(d.sort_values(["slug", *CELL, "season"]), a.out, "named_careers")


if __name__ == "__main__":
    main()
