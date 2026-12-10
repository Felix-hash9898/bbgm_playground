import pandas as pd, numpy as np, sys
pd.set_option("display.width", 250)
tag = sys.argv[1] if len(sys.argv) > 1 else "existing"
P = pd.read_pickle(f"data/pool_{tag}.pkl")
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
for lo, hi in [(2001, 2014), (2015, 2025)]:
    n = N[(N.season >= lo) & (N.season <= hi)]
    g = n.groupby("season")
    print(f"NBA {lo}-{hi}: 40+mpg20 {g.apply(lambda d: ((d.age>=40)&(d.mpg>=20)&(d.gp>=20)).sum()).mean():.2f}  38+mpg25 {g.apply(lambda d: ((d.age>=38)&(d.mpg>=25)&(d.gp>=20)).sum()).mean():.2f}  42+any {g.apply(lambda d: ((d.age>=42)&(d.gp>=1)).sum()).mean():.2f}")
print("NBA 2001-2025 players age>=42 with gp>=20:", N[(N.season>=2001)&(N.age>=42)&(N.gp>=20)][["name","season","age","mpg","bpm"]].round(1).values.tolist())
P["off"] = P.season - P.start
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str)
for a in ["OLD", "PX8k", "PX9r"]:
    d = P[(P.arm == a) & (P.gp >= 20)]
    by = d.groupby(pd.cut(d.off, [-1, 2, 5, 9, 14, 19]))
    print(a, "40+mpg20 per league-season by sim year:",
          {str(k): round(((g.age >= 40) & (g.mpg >= 20)).sum() / g.lg.nunique() / g.season.nunique() * g.season.nunique() / g.groupby(['lg','season']).ngroups * g.lg.nunique(), 2) for k, g in by})
    old = d[(d.age >= 42) & (d.mpg >= 20)]
    print("   42+ & 20mpg seasons:", len(old), "players:", old.groupby("name").age.max().sort_values(ascending=False).head(12).to_dict())
