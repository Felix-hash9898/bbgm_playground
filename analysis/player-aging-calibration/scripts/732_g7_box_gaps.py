"""League-relative yearly change of 11 box channels by age band, arm vs NBA (both seasons 750+ minutes per 82 games),
the evidence behind R8Z. usage: 732.py PANEL REPLAY_DIR OUT_CSV ARM [ARM ...]
plays36 comes from the audit replay (box_age_changes.csv, NBA rows from gamelogs); the rest from the panel and
data/nba_player_seasons.parquet. Prints the z table (arm - NBA in combined SE) and the RMS over channels and bands 19-28."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
panel, rdir, out, arms = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4:]
ch = ["bpm", "obpm", "dbpm", "stl36", "blk36", "drb36", "orb36", "ast36", "tov36", "ts"]
bands = ["19-22", "23-25", "26-28", "29-31", "32-34"]
s = pd.read_parquet(panel, columns=["arm", "start", "seed", "pid", "season", "age", "min"] + ch)
s = s[s.arm.isin(arms)].copy()
s["key"] = s.arm + s.start.astype(str) + s.seed.astype(str) + "_" + s.pid.astype(str)
s["lg"] = s.arm + s.start.astype(str) + s.seed.astype(str) + "_" + s.season.astype(str)
r = pd.read_parquet("data/nba_player_seasons.parquet", columns=["slug", "season", "age", "min", "team_games"] + ch)
r = r[r.season >= 1997].copy()
r = r.groupby(["slug", "season"]).apply(lambda g: pd.Series({"age": g.age.iloc[0], "min": g["min"].sum(), "tg": g.team_games.max(),
    **{c: np.average(g[c], weights=g["min"].clip(lower=1)) for c in ch}}), include_groups=False).reset_index()
r["min"] = r["min"] * 82 / r.groupby("season").tg.transform("max"); r["key"], r["arm"], r["lg"] = r.slug, "NBA", r.season.astype(str)
d = pd.concat([r[["key", "arm", "lg", "season", "age", "min"] + ch], s[["key", "arm", "lg", "season", "age", "min"] + ch]], ignore_index=True)
for c in ch:
    q = d[d["min"] >= 750]; m = q.groupby("lg").apply(lambda g: np.average(g[c], weights=g["min"]), include_groups=False); d[c] = d[c] - d.lg.map(m)
n = d[["key", "season", "min"] + ch].assign(season=lambda x: x.season - 1)
a = d.merge(n, on=["key", "season"], suffixes=("", "_n")); a = a[(a["min"] >= 750) & (a.min_n >= 750)]
a["band"] = pd.cut(a.age, [18, 22, 25, 28, 31, 34], labels=bands)
rows = []
for c in ch:
    g = a.assign(dc=a[c + "_n"] - a[c]).groupby(["band", "arm"], observed=True).dc.agg(["mean", "std", "size"])
    for b in bands:
        nb = g.loc[(b, "NBA")]
        for arm in arms:
            x = g.loc[(b, arm)]
            rows.append(dict(arm=arm, band=b, ch=c, nba=nb["mean"], sim=x["mean"], se=float(np.sqrt(x["std"]**2 / x["size"] + nb["std"]**2 / nb["size"]))))
for arm in arms:
    f = rdir / arm / "box_age_changes.csv"
    if not f.exists():
        continue
    bx = pd.read_csv(f); bx = bx[(bx.mp82_min == 750) & (bx.metric.isin(["plays36", "mpg"])) & bx.arm.isin(["NBA", arm])]
    for metric in ("plays36", "mpg"):
        for b in bands:
            q = bx[(bx.metric == metric) & (bx.age_band == b.replace("-", "–"))].set_index("arm")
            rows.append(dict(arm=arm, band=b, ch=metric, nba=q.loc["NBA", "mean_change"], sim=q.loc[arm, "mean_change"],
                             se=float(np.sqrt(q.loc["NBA", "sd_change"]**2 / q.loc["NBA", "paired_n"] + q.loc[arm, "sd_change"]**2 / q.loc[arm, "paired_n"]))))
t = pd.DataFrame(rows); t["z"] = (t.sim - t.nba) / t.se; t.to_csv(out, index=False)
pd.set_option("display.width", 250)
print(t.pivot_table(index=["ch", "band"], columns="arm", values="z").round(1).to_string())
y = t[t.band.isin(["19-22", "23-25", "26-28"]) & (t.ch != "mpg")]
print("\nRMS z over the 11 box channels x bands 19-28:", y.groupby("arm").z.apply(lambda v: round(float(np.sqrt((v**2).mean())), 2)).to_dict())
print("19-22 mpg yearly change (750+ both):", t[(t.ch == "mpg") & (t.band == "19-22")].set_index("arm").sim.round(2).to_dict(),
      "NBA", round(float(t[(t.ch == "mpg") & (t.band == "19-22")].nba.iloc[0]), 2) if (t.ch == "mpg").any() else None)
