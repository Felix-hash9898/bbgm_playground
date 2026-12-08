"""Estimate the depth effect of advancing each rookie's realized support gains."""
import argparse
import json
from pathlib import Path
import subprocess

import pandas as pd

from diagnose_careers import CELL, PERSON, rookie_depth, write_table
from rookie_opportunity import PICKS, age_bands

HERE = Path(__file__).resolve().parent
RATINGS = "hgt stre spd jmp endu ins dnk ft fg tp oiq diq drb pss reb".split()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--arm", default="ROLE")
    args = parser.parse_args()
    panel = pd.read_parquet(args.results / "native_ratings_and_stats.parquet")
    panel = panel[panel.arm.eq(args.arm) & panel.season_complete]
    _, depth = rookie_depth(panel)
    ratings = ["r_" + key for key in RATINGS]
    elapsed = panel.season.sub(panel.draft_year)
    future = panel[elapsed.eq(3) & panel.growth][[*PERSON, *ratings]]
    cohort = depth[depth["round"].eq(1) & depth.pick.between(1, 30) &
                   depth.draft_year.le(depth.start + 4) & depth.ninth_ovr.notna()]
    linked = cohort.merge(future, on=PERSON, suffixes=("", "_future"), how="left", validate="one_to_one")
    inputs = []
    for row in linked.itertuples(index=False):
        observed = pd.notna(row.r_spd_future)
        current = {key: int(getattr(row, "r_" + key)) for key in RATINGS}
        later = {key: int(getattr(row, "r_" + key + "_future")) for key in RATINGS} if observed else current
        inputs.append({
            "arm": row.arm, "start": row.start, "seed": row.seed, "pid": row.pid, "pick": row.pick,
            "draft_age": row.age - 1, "class_year": row.draft_year, "ovr": row.ovr, "ninth": row.ninth_ovr,
            "first_minutes": row.mp82, "later_observed": observed, "current": current, "future": later,
        })
    graded = subprocess.run(
        ["node", str(HERE / "grade_entry_timing.mjs")], input=json.dumps(inputs), check=True,
        text=True, stdout=subprocess.PIPE,
    )
    result = pd.DataFrame(json.loads(graded.stdout))
    result["pick_band"] = pd.cut(result.pick, [0, 10, 20, 30], labels=PICKS)
    result["draft_age_group"] = age_bands(result.draft_age)
    result["reached_ninth"] = result.hypothetical.ge(result.ninth)
    result["gap"] = result.ninth - result.hypothetical
    result["added_ovr"] = result.hypothetical - result.ovr
    groups = [*CELL, "draft_age_group", "pick_band", "scenario"]
    summary = result.groupby(groups, as_index=False, observed=True).agg(
        n=("pid", "size"), observed_future=("later_observed", "sum"), at_ninth=("reached_ninth", "mean"),
        median_gap=("gap", "median"), median_ovr_added=("added_ovr", "median"), actual_minutes=("first_minutes", "median"),
    )
    write_table(summary, args.results / "accelerated_entry_timing.csv")
    print(f"Checked existing OVR and four timing scenarios for {len(inputs)} first-round players.")


if __name__ == "__main__":
    main()
