import pandas as pd, numpy as np, sys
tags = sys.argv[1:]
P = pd.concat([pd.read_pickle(f"data/pool_{t}.pkl") for t in tags])
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
N = N[(N.season >= 1995) & (N.season <= 2025)]; N["lg"] = "NBA"; N["pid"] = N.slug
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
def rk(df):
    q = df[(df.gp >= 1)].copy()
    q["val"] = np.where((q.gp >= 30) & (q.mpg >= 12), q.bpm * q["min"] / 2000, -99)
    q["rk"] = q.groupby(["lg", "season"]).val.rank(ascending=False, method="first")
    return q
def breakouts(q, first, last):
    b = q[(q.age <= 24) & (q.rk > 150)][["lg", "pid", "season", "age"]]
    hits = set()
    for k in (1, 2, 3):
        f = q[["lg", "pid", "season", "rk"]].copy(); f["season"] -= k
        m = b.merge(f, on=["lg", "pid", "season"])
        m = m[(m.rk <= 40) & (m.season + k <= last)]
        hits |= set(zip(m.lg, m.pid))
    ls = q[(q.season >= first) & (q.season <= last - 3)].groupby("lg").season.nunique().sum()
    return len(hits), ls
h, ls = breakouts(rk(N), 1995, 2025)
print(f"NBA: young (<=24) players rising from outside top150 to top40 within 3 yrs: {h} over {ls} seasons -> {h/ls:.2f}/season")
for arm in ["OLD", "PX8k", "PX9r"]:
    q = rk(P[(P.arm == arm) & (P.season >= P.start + 1)])
    tot_h = tot_s = 0
    for lg, g in q.groupby("lg"):
        h, s = breakouts(g, g.season.min(), g.season.max()); tot_h += h; tot_s += s
    print(f"{arm}: {tot_h} over {tot_s} league-seasons -> {tot_h/tot_s:.2f}/season")
