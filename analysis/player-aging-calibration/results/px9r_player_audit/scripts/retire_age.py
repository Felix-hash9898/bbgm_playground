import pandas as pd, numpy as np, sys
tag = sys.argv[1]
P = pd.read_pickle(f"data/pool_{tag}.pkl")
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
# NBA: careers ending 2001-2023 with >=3 seasons of 25+ mpg
c = N.groupby("slug").agg(last=("season", "max"), fa=("final_age", "first"), reg=("mpg", lambda x: (x >= 25).sum()), peakbpm=("bpm", "max"))
c = c[(c["last"] >= 2001) & (c["last"] <= 2023) & (c.reg >= 3)]
print("NBA retire age (>=3 reg seasons): mean %.1f  q25/50/75 %s  share>=38 %.3f  >=40 %.3f  n %d" % (c.fa.mean(), c.fa.quantile([.25, .5, .75]).tolist(), (c.fa >= 38).mean(), (c.fa >= 40).mean(), len(c)))
for arm in ["OLD", "PX8k", "PX9r"]:
    d = P[P.arm == arm]
    g = d.groupby(["lg", "pid"]).agg(ret=("retiredYear", "first"), born=("born", "first"), reg=("mpg", lambda x: (x >= 25).sum()), start=("start", "first"), years=("years", "first"))
    g = g[(g.ret.notna()) & (g.reg >= 3) & (g.ret <= g.start + g.years - 1)]
    fa = g.ret - g.born
    print(f"{arm}: retire age mean {fa.mean():.1f} q {fa.quantile([.25,.5,.75]).tolist()} share>=38 {(fa>=38).mean():.3f} >=40 {(fa>=40).mean():.3f} n {len(g)}")
