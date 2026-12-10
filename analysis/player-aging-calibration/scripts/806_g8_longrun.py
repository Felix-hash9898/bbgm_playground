"""Growth G8, study 806: 20-season drift of the league under OLD and the G8 candidate (2011 and 2018 openings, seeds
93 and 97, native 20-season runs), by 5-season block, with the real NBA age structure as reference.
  n70 / n60 / n80   players with OVR >= 70 / 60 / 80 who played, per season
  ovr_max           best OVR per season;  top100        mean OVR of the 100 players with most minutes
  age_min           minute-weighted age;  u23 / o33     minute shares at <= 23 / >= 33
  team_sd           sd across teams of the mean OVR of each team's top 8 by minutes
  bpm_max           best BPM (1000+ minutes)
  r_<k>             minute-weighted league mean of each of the 15 ratings (regulars, 1000+ minutes)
usage: 806_g8_longrun.py OUT_CSV PANEL...   (G8_LONG_CELLS=start:seed,... overrides the four long cells)
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
AB = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
CELLS = ({tuple(map(int, c.split(":"))) for c in os.environ["G8_LONG_CELLS"].split(",")} if os.environ.get("G8_LONG_CELLS")
         else {(y, y * 100 + s) for y in (2011, 2018) for s in (93, 97)})
ARMS = os.environ.get("G8_LONG_ARMS", "OLD,PX8k").split(",")


def season_measures(x):
    played = x[x.mp82 > 0]
    o = {"n70": (played.ovr >= 70).sum(), "n60": (played.ovr >= 60).sum(), "n80": (played.ovr >= 80).sum(),
         "ovr_max": played.ovr.max(),
         "top100": played.nlargest(100, "mp82").ovr.mean(),
         "age_min": np.average(played.age, weights=played.mp82),
         "u23": played[played.age <= 23].mp82.sum() / played.mp82.sum(),
         "o33": played[played.age >= 33].mp82.sum() / played.mp82.sum()}
    top8 = played[played.last_team.notna()].sort_values("mp82", ascending=False).groupby("last_team").head(8)
    o["team_sd"] = top8.groupby("last_team").ovr.mean().std()
    reg = played[played.mp82 >= 1000]
    for lo, hi in ((19, 22), (23, 26), (27, 30), (31, 34), (35, 45)):
        band = played[played.age.between(lo, hi)]
        o[f"ovr_a{lo}"] = band.ovr.mean()  # everyone on a roster at that age (not only the minutes-holders)
        o[f"top_a{lo}"] = band.ovr.quantile(.9) if len(band) else np.nan
        o[f"n_a{lo}"] = len(band)
        o[f"reg_a{lo}"] = (band.mp82 >= 1000).sum()
    first = played[played.age <= 22]
    o["prospect_ovr"] = x[(x.season == x.draft_year + 1)].ovr.mean() if "draft_year" in x else np.nan
    o["bpm_max"] = reg.bpm.max() if len(reg) else np.nan
    for k in AB:
        o[f"r_{k}"] = np.average(reg[f"r_{k}"], weights=reg.mp82) if len(reg) else np.nan
    return o


def main(out_csv, paths):
    cols = ["arm", "start", "seed", "pid", "season", "age", "mp82", "ovr", "bpm", "last_team", "draft_year"] + [f"r_{k}" for k in AB]
    parts = []
    for p in paths:
        t = pd.read_parquet(p, columns=cols, filters=[("arm", "in", ARMS)])
        parts.append(t[pd.Series(list(zip(t.start, t.seed)), index=t.index).isin(CELLS)])
    s = pd.concat(parts, ignore_index=True).drop_duplicates(["arm", "start", "seed", "pid", "season"])
    rows = []
    for (arm, start, seed, season), x in s.groupby(["arm", "start", "seed", "season"]):
        if season - start > 19 or x.mp82.sum() <= 0:
            continue
        rows.append({"arm": arm, "start": start, "seed": seed, "k": season - start, **season_measures(x)})
    T = pd.DataFrame(rows)
    T["block"] = pd.cut(T.k, [-1, 4, 9, 14, 19], labels=["1-5", "6-10", "11-15", "16-20"])
    B = T.groupby(["arm", "block"], observed=True).mean(numeric_only=True).drop(columns=["start", "seed", "k"])
    # NBA age structure by the same calendar blocks (2011 opening only, data permitting)
    r = pd.read_parquet(ROOT / "data/nba_player_seasons.parquet")
    g = r.groupby(["slug", "season"], as_index=False).agg(age=("age", "first"), min=("min", "sum"))
    for lo in (2011, 2016, 2021):
        w = g[g.season.between(lo, lo + 4)]
        B.loc[("NBA", f"{lo}-{lo + 4}"), ["age_min", "u23", "o33"]] = [
            np.average(w.age, weights=w["min"]), w[w.age <= 23]["min"].sum() / w["min"].sum(),
            w[w.age >= 33]["min"].sum() / w["min"].sum()]
    B.to_csv(out_csv)
    T.to_csv(str(out_csv).replace(".csv", "_seasons.csv"), index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    print(B.round(2).T.to_string())
    print("cells:", T.groupby("arm")[["start", "seed"]].apply(lambda q: sorted(set(zip(q.start, q.seed)))).to_dict())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
