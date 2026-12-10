import pandas as pd, numpy as np, sys
tags = sys.argv[1:]
P = pd.concat([pd.read_pickle(f"data/pool_{t}.pkl") for t in tags])
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
N = N[(N.season >= 1995) & (N.season <= 2025)]; N["lg"] = "NBA"; N["pid"] = N.slug
P["lg"] = P.arm + P.start.astype(str) + P.seed.astype(str) + P.kind
def curve(d):
    d = d.sort_values(["lg", "pid", "season"]).copy()
    for c in ["bpm", "mpg", "gp", "season", "min"]:
        d["p" + c] = d.groupby(["lg", "pid"])[c].shift()
    d = d[(d.pseason == d.season - 1) & (d.pmin >= 1000) & (d["min"] >= 1000)]
    # weight by harmonic mean of minutes (delta method)
    d["w"] = 2 / (1 / d["min"] + 1 / d.pmin)
    d["db"] = d.bpm - d.pbpm
    g = d[(d.age >= 21) & (d.age <= 38)].groupby("age").apply(lambda x: np.average(x.db, weights=x.w))
    return g.cumsum()
cs = {"NBA": curve(N)}
for arm in ["OLD", "PX8k", "PX9r"]:
    cs[arm] = curve(P[(P.arm == arm) & (P.season >= P.start + 1)])
df = pd.DataFrame(cs)
df = df - df.max()
print("cumulative BPM aging curve (delta method, survivors with 1000+ min both years), 0 = peak")
print(df.round(2).to_string())
print("peak age:", {k: int(df[k].idxmax()) for k in df})
