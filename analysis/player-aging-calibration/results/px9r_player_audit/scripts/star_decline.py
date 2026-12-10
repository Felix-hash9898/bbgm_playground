import pandas as pd, numpy as np, sys
tags = sys.argv[1:]
P = pd.concat([pd.read_pickle(f"data/pool_{t}.pkl") for t in tags])
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
N = N[N.season >= 1985]
# NBA: stars = 2 seasons with bpm>=5 & mpg>=30 before age 31; their bpm/mpg at 33,35,37 (missing=0 mpg)
q = N[(N.mpg >= 30) & (N.bpm >= 5) & (N.age <= 30) & (N.gp >= 40)].groupby("slug").size()
stars = q[q >= 2].index
S = N[N.slug.isin(stars)]
born = S.groupby("slug").bornYear.first()
ok = born[born + 37 <= 2025].index
print("NBA stars n", len(ok))
for a in [33, 35, 37, 39]:
    x = S[(S.slug.isin(ok)) & (S.age == a)].set_index("slug").reindex(ok)
    print(f"  age {a}: playing {x.gp.notna().mean():.2f}  mpg>=30 {(x.mpg>=30).mean():.2f}  bpm>=3&mpg>=25 {((x.bpm>=3)&(x.mpg>=25)).mean():.2f}")
for arm in ["OLD", "PX8k", "PX9r"]:
    d = P[(P.arm == arm) & (P.season >= P.start + 1)]
    q = d[(d.mpg >= 30) & (d.bpm >= 5) & (d.age <= 30) & (d.gp >= 40)].groupby(["lg", "pid"]).size()
    st = q[q >= 2].index
    D = d.set_index(["lg", "pid"]).loc[st].reset_index()
    born = D.groupby(["lg", "pid"]).agg(born=("born", "first"), last=("season", "max"), start=("start", "first"), years=("years", "first"))
    print(arm)
    for a in [33, 35, 37, 39]:
        okk = born[born.born + a <= born.start + born.years - 1].index
        x = D[D.age == a].set_index(["lg", "pid"]).reindex(okk)
        print(f"  age {a}: n {len(okk)} playing {(x.gp>0).mean():.2f}  mpg>=30 {(x.mpg>=30).mean():.2f}  bpm>=3&mpg>=25 {((x.bpm>=3)&(x.mpg>=25)).mean():.2f}")
