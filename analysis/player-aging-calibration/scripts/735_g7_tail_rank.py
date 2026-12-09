"""Growth round 8, study 35: the upper tail and the rank-persistence gap, sim panel against the NBA (runs in GitHub Actions).

usage: 735_g7_tail_rank.py PANEL OUT_CSV
BPM is standardized within each league-season over 1000+ minute seasons (z), as in items B3 and B6.  NBA: 1985-2025.
  T1  magnitude of the top: mean of each league-season's best z; share of 1000+ minute seasons with z >= 2.5 / 3 / 3.5
  T2  late rise: players with a mean z of 1 or more over their 1000+ minute seasons at 24-25; share whose best z at 26-29
      exceeds that by 0.75 / 1.0, and share whose best z at 26-29 reaches 3
  R   rank persistence in sim-cell-shaped windows (young at 21-22 in the first 4 seasons, 10 seasons): the audit's
      r_given_survival (mean z 21-22 vs best z 26-28) and variants that separate its parts:
        r_mean      mean z 21-22 vs mean z 26-28
        r_single    z at 22 vs z at 27, both 1000+ minutes
        r_ovr       the audit's definition with ovr (standardized the same way) in place of BPM (sim only)
        rel_ovr_bpm same-season corr(z ovr, z BPM): how much of BPM the ratings explain (sim only)
        n           players per window
Sim windows are the 42 cells (start season S, seasons S..S+9); NBA windows start 1994, 1998, ..., 2014 as in B3'.
Standard errors: across windows (R) or binomial over players (T2).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def load(panel):
    s = pd.read_parquet(panel, columns=["arm", "start", "seed", "pid", "season", "age", "min", "bpm", "ovr"])
    s["lg"] = s.arm + "_" + s.seed.astype(str)
    s["key"] = s.lg + "_" + s.pid.astype(str)
    s["mp82"] = s["min"]
    r = pd.read_parquet(ROOT / "data/nba_player_seasons.parquet", columns=["slug", "season", "age", "min", "bpm", "team_games"])
    r = r[r.season >= 1985].groupby(["slug", "season"], as_index=False).agg(
        age=("age", "first"), min=("min", "sum"), bpm=("bpm", "mean"), team_games=("team_games", "max"))
    r["mp82"] = r["min"] * 82 / r.groupby("season").team_games.transform("max")
    r["arm"], r["lg"], r["key"], r["start"], r["ovr"] = "NBA", "NBA", r.slug, 0, np.nan
    d = pd.concat([s, r[s.columns.intersection(r.columns)]], ignore_index=True)
    d = d[(d.mp82 >= 1000) & d.bpm.notna()].copy()
    g = d.groupby(["lg", "season"])
    d["z"] = (d.bpm - g.bpm.transform("mean")) / g.bpm.transform("std")
    d["zo"] = (d.ovr - g.ovr.transform("mean")) / g.ovr.transform("std")
    return d


def windows(d):
    for (arm, lg), x in d.groupby(["arm", "lg"]):
        if arm == "NBA":
            for S in range(1994, 2015, 4):
                yield arm, f"NBA{S}", x[x.season.between(S, S + 10)], S
        else:
            yield arm, lg, x, int(x.start.iloc[0])


def rank_rows(d):
    rows = []
    for arm, w, x, S in windows(d):
        young = x[x.age.between(21, 22) & (x.season <= S + 3)]
        late = x[x.age.between(26, 28)]
        c = young.groupby("key").z.mean().to_frame("i").join(late.groupby("key").z.max().rename("p")).dropna()
        c2 = young.groupby("key").z.mean().to_frame("i").join(late.groupby("key").z.mean().rename("p")).dropna()
        a = x[x.age == 22].set_index("key").z
        b = x[x.age == 27].set_index("key").z
        s = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner")
        row = {"arm": arm, "window": w, "n": len(c), "r_given_survival": c.i.corr(c.p), "r_mean": c2.i.corr(c2.p),
               "r_single": s.a.corr(s.b)}
        if arm != "NBA":
            co = young.groupby("key").zo.mean().to_frame("i").join(late.groupby("key").zo.max().rename("p")).dropna()
            row["r_ovr"] = co.i.corr(co.p)
            row["rel_ovr_bpm"] = x.z.corr(x.zo)
        rows.append(row)
    return pd.DataFrame(rows)


def main(panel, out):
    d = load(panel)
    res = []
    # T1 magnitude of the top
    top = d.groupby(["arm", "lg", "season"]).z.max().groupby("arm").agg(["mean", "std", "count"])
    for arm, r in top.iterrows():
        res.append({"part": "T1", "arm": arm, "measure": "best z per league-season", "value": r["mean"], "se": r["std"] / np.sqrt(r["count"]), "n": r["count"]})
    for t in (2.5, 3, 3.5):
        for arm, x in d.groupby("arm"):
            p = (x.z >= t).mean()
            res.append({"part": "T1", "arm": arm, "measure": f"share of seasons z >= {t}", "value": p, "se": np.sqrt(p * (1 - p) / len(x)), "n": len(x)})
    # T2 late rise
    for arm, x in d.groupby("arm"):
        base = x[x.age.between(24, 25)].groupby("key").z.mean()
        later = x[x.age.between(26, 29)].groupby("key").z.max()
        c = pd.concat([base.rename("b"), later.rename("l")], axis=1, join="inner")
        c = c[c.b >= 1]
        for name, ok in (("rise >= 0.75", c.l >= c.b + .75), ("rise >= 1.0", c.l >= c.b + 1), ("reach z 3", c.l >= 3)):
            p = ok.mean()
            res.append({"part": "T2", "arm": arm, "measure": f"good at 24-25 (z >= 1): {name} by 26-29", "value": p, "se": np.sqrt(p * (1 - p) / max(len(c), 1)), "n": len(c)})
    # R rank persistence
    R = rank_rows(d)
    for c in ["r_given_survival", "r_mean", "r_single", "r_ovr", "rel_ovr_bpm", "n"]:
        g = R.groupby("arm")[c].agg(["mean", "std", "count"])
        for arm, r in g.iterrows():
            if np.isfinite(r["mean"]):
                res.append({"part": "R", "arm": arm, "measure": c, "value": r["mean"], "se": r["std"] / np.sqrt(r["count"]), "n": r["count"]})
    T = pd.DataFrame(res)
    T.to_csv(out, index=False)
    pd.set_option("display.width", 220)
    print(T.pivot_table(index=["part", "measure"], columns="arm", values="value").round(3).to_string())
    print(T.pivot_table(index=["part", "measure"], columns="arm", values="se").round(3).to_string())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
