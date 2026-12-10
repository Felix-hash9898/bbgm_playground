import pandas as pd, numpy as np, sys
tag = sys.argv[1] if len(sys.argv) > 1 else "existing"
P = pd.read_pickle(f"data/pool_{tag}.pkl")
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
N = N[N.season >= 1990]
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
N["lg"] = "NBA"; N["pid"] = N.slug
P["last"] = P.start + P.years - 1
N["last"] = 2025
def surv(df, base_age=30, ages=(32, 34, 36, 38, 40), q=lambda d: (d.mpg >= 28) & (d.bpm >= 1) & (d.gp >= 40)):
    out = {}
    key = df.set_index(["lg", "pid", "season"])
    base = df[(df.age == base_age) & q(df)]
    for a in ages:
        b = base[base.season + (a - base_age) <= base["last"]]
        if len(b) == 0: continue
        fut = df[["lg", "pid", "season", "mpg", "gp", "bpm"]].copy()
        fut["season"] = fut.season - (a - base_age)
        m = b.merge(fut, on=["lg", "pid", "season"], how="left", suffixes=("", "_f"))
        starter = ((m.mpg_f >= 25) & (m.gp_f >= 40)).mean()
        any_ = (m.gp_f >= 1).mean()
        good = ((m.mpg_f >= 25) & (m.gp_f >= 40) & (m.bpm_f >= 1)).mean()
        out[a] = f"n{len(b)} play {any_:.2f} start {starter:.2f} good {good:.2f}"
    return out
print("NBA (base seasons 1990-2015):")
for a, v in surv(N[N.season <= 2025]).items(): print("  ", a, v)
for arm in ["OLD", "PX8k", "PX9r"]:
    d = P[(P.arm == arm) & (P.season >= P.start + 1)]
    print(arm)
    for a, v in surv(d).items(): print("  ", a, v)
