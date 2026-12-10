import pandas as pd, numpy as np, sys
tags = sys.argv[1:]
P = pd.concat([pd.read_pickle(f"data/pool_{t}.pkl") for t in tags])
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
N = N[(N.season >= 1995)]; N["lg"] = "NBA"; N["pid"] = N.slug; N["last"] = 2025
P["lg"] = P.arm + P.start.astype(str) + P.seed.astype(str) + P.kind; P["last"] = P.start + P.years - 1
def coll(d):
    b = d[(d.mpg >= 10) & (d.mpg < 25) & (d.gp >= 20) & (d.season < d["last"])][["lg", "pid", "season", "age", "bpm"]]
    f = d[["lg", "pid", "season", "mpg", "gp", "bpm"]].rename(columns={"mpg": "mpg_n", "gp": "gp_n", "bpm": "bpm_n"}); f["season"] = f.season - 1
    m = b.merge(f, on=["lg", "pid", "season"], how="left")
    m["exit"] = m.gp_n.isna() | (m.gp_n == 0)
    m["lowmin"] = (~m.exit) & (m.mpg_n < 15)
    m["drop"] = (~m.exit) & (m.mpg_n >= 15) & (m.bpm_n - m.bpm <= -3)
    out = {}
    for lo, hi in [(27, 29), (30, 32), (33, 35), (36, 38)]:
        x = m[m.age.between(lo, hi)]
        out[f"{lo}-{hi}"] = f"exit {x.exit.mean():.2f} <15mpg {x.lowmin.mean():.2f} bpm-3 {x['drop'].mean():.2f} any {(x.exit|x.lowmin|x['drop']).mean():.2f}"
    return out
for name, d in [("NBA", N)] + [(a, P[(P.arm == a) & (P.season >= P.start + 1)]) for a in ["OLD", "PX8k", "PX9r"]]:
    print(name); [print("   ", k, v) for k, v in coll(d).items()]
