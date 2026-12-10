import pandas as pd, numpy as np, sys
tag = sys.argv[1]
P = pd.read_pickle(f"data/pool_{tag}.pkl")
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
N["lg"] = "NBA"; N["pid"] = N.slug
N = N[(N.season >= 1995) & (N.season <= 2025)]
bins = [18, 23, 27, 30, 33, 36, 45]
def go(d, name, sim):
    d = d.sort_values(["lg", "pid", "season"]).copy()
    for c in ["bpm", "mpg", "season", "gp"]:
        d["p" + c] = d.groupby(["lg", "pid"])[c].shift()
    d["dbpm"] = d.bpm - d.pbpm
    base = d[(d.pmpg >= 25) & (d.pgp >= 40) & (d.pseason == d.season - 1)]
    # next season may be missing (retired/out) -> count separately
    q = base[base.gp >= 20]
    g = q.groupby(pd.cut(q.age, bins))
    res = pd.DataFrame({"n": g.size(), "mean_dBPM": g.dbpm.mean(), "sd_dBPM": g.dbpm.std(),
                        "P(drop>=3)": g.dbpm.apply(lambda x: (x <= -3).mean()),
                        "P(mpg<20 next)": g.mpg.apply(lambda x: (x < 20).mean())})
    print(name); print(res.round(2).to_string())
go(N, "NBA 1995-2025", False)
for arm in ["OLD", "PX8k", "PX9r"]:
    go(P[(P.arm == arm) & (P.season >= P.start + 1)], arm, True)
