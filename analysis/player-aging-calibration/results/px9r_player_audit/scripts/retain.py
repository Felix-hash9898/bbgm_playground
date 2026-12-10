import pandas as pd, numpy as np, sys
tags = sys.argv[1:]
P = pd.concat([pd.read_pickle(f"data/pool_{t}.pkl") for t in tags])
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
N = N[(N.season >= 1995)]; N["lg"] = "NBA"; N["pid"] = N.slug; N["last"] = 2025
P["lg"] = P.arm + P.start.astype(str) + P.seed.astype(str) + P.kind; P["last"] = P.start + P.years - 1
def ret(d):
    b = d[(d.mpg >= 25) & (d.gp >= 40) & (d.season < d["last"])][["lg", "pid", "season", "age"]]
    f = d[["lg", "pid", "season", "mpg", "gp"]].rename(columns={"mpg": "mn", "gp": "gn"}); f["season"] = f.season - 1
    m = b.merge(f, on=["lg", "pid", "season"], how="left")
    reg = (m.mn >= 25) & (m.gn >= 40)
    reg2 = (m.mn >= 25) & (m.gn >= 1)
    g = m.assign(reg=reg, reg2=reg2).groupby(pd.cut(m.age, [26, 29, 32, 34, 36, 38, 45]), observed=True)
    return {str(k): f"{x.reg.mean():.2f}/{x.reg2.mean():.2f} (n{len(x)})" for k, x in g}
for name, d in [("NBA", N)] + [(a, P[(P.arm == a) & (P.season >= P.start + 1)]) for a in ["OLD", "PX8k", "PX9r"]]:
    print(name, "P(regular next yr) [gp>=40 / any gp]:", ret(d))
