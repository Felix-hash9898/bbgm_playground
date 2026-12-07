"""Growth round 6, study 70: minutes at equal performance by age (rotation check, same seasons as the league tables).
Player-seasons with >= 300 min, seasons start+5..start+9 (real: same calendar seasons <= 2025).  BPM relative to the
league-season regular mean, binned; mean minutes per bin and age band.  If young players earn fewer minutes than
veterans at the same BPM in the sim but not in the real league, the age structure gap is rotation (frozen).
Output: results/g6/minutes_by_age_at_equal_bpm.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tab(d, cell, w):
    reg = d["min"] >= 1000 * d.gscale
    d = d.assign(rbpm=d.bpm - d[cell].map(d[reg].groupby(cell).bpm.mean()))
    d = d[d["min"] >= 300 * d.gscale]
    d["ab"] = pd.cut(d.age, [0, 23, 26, 30, 34, 99], labels=["<=23", "24-26", "27-30", "31-34", "35+"])
    d["bb"] = pd.cut(d.rbpm, [-99, -3, -1, 1, 3, 99], labels=["<-3", "-3..-1", "-1..1", "1..3", ">3"])
    t = d.groupby(["bb", "ab"], observed=False)["min"].mean().unstack().round(0)
    t["world"] = w
    return t


def main():
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet")); s["gscale"] = 1.0
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r["gscale"] = (r.team_games / 82).clip(.5, 1).fillna(1)
    seas = sorted({st + k for st in (2011, 2016, 2018) for k in range(5, 10) if st + k <= 2025})
    r = r[r.season.isin(seas)].copy(); r["cell"] = r.season
    out = [tab(r, "cell", "real")]
    for arm in ["OLD", "PD8", "PD9"]:
        x = s[(s.arm == arm) & (s.season - s.start >= 5)].copy()
        x["cell"] = x.start.astype(str) + x.seed.astype(str) + "_" + x.season.astype(str)
        out.append(tab(x, "cell", arm))
    T = pd.concat(out)
    T.to_csv(os.path.join(ROOT, "results/g6/minutes_by_age_at_equal_bpm.csv"))
    pd.set_option("display.width", 200)
    print(T.reset_index().set_index(["bb", "world"]).sort_index().to_string())


if __name__ == "__main__":
    main()
