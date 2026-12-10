import pandas as pd, numpy as np, sys
tags = sys.argv[1:]
P = pd.concat([pd.read_pickle(f"data/pool_{t}.pkl") for t in tags])
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
N = N[N.season >= 1990]; N["lg"] = "NBA"; N["pid"] = N.slug
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
def dev(df, a0, a1, stat, att, lo, hi, minatt):
    b = df[(df.age == a0) & (df[att] >= minatt)].copy()
    b["v0"] = b[stat] / b[att]
    b = b[(b.v0 >= lo) & (b.v0 < hi)]
    e = df[(df.age == a1) & (df[att] >= minatt)].copy(); e["v1"] = e[stat] / e[att]
    m = b.merge(e[["lg", "pid", "v1"]], on=["lg", "pid"])
    return len(b), len(m), (m.v1 - m.v0).mean(), (m.v1 > m.v0).mean()
for (stat, att, lo, hi, mn) in [("ft", "fta", 0, .65, 80), ("ft", "fta", .65, .80, 80), ("tp", "tpa", 0, .33, 60), ("tp", "tpa", .33, .40, 60)]:
    print(f"\n{stat}% at age 22 in [{lo},{hi}) (min {mn} att) -> change by age 26:")
    print("  NBA", "n=%d followed=%d mean change %+.3f P(up) %.2f" % dev(N, 22, 26, stat, att, lo, hi, mn))
    for arm in ["OLD", "PX8k", "PX9r"]:
        d = P[(P.arm == arm) & (P.season >= P.start + 1)]
        print(f"  {arm}", "n=%d followed=%d mean change %+.3f P(up) %.2f" % dev(d, 22, 26, stat, att, lo, hi, mn))
