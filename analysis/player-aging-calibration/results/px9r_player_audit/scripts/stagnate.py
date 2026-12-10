import pandas as pd, numpy as np, sys
tags = sys.argv[1:]
P = pd.concat([pd.read_pickle(f"data/pool_{t}.pkl") for t in tags])
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
for arm in ["OLD", "PX8k", "PX9r"]:
    d = P[P.arm == arm]
    b = d[(d.age.isin([20, 21])) & (d.pot >= 70) & (d.season >= d.start) & (d.season + 4 <= d.start + d.years - 1)]
    b = b.sort_values("age").drop_duplicates(["lg", "pid"])
    e = d[["lg", "pid", "season", "ovr", "gp"]].copy(); e["season"] -= 4
    m = b.merge(e, on=["lg", "pid", "season"], how="left", suffixes=("", "_4"))
    gain = (m.ovr_4 - m.ovr)
    print(f"{arm}: n {len(m)} start ovr {m.ovr.mean():.1f} pot {m.pot.mean():.1f} | 4-yr gain mean {gain.mean():.1f} sd {gain.std():.1f} | <=+3 {(gain<=3).mean():.2f} <=0 {(gain<=0).mean():.2f} >=+12 {(gain>=12).mean():.2f} | reached pot-2 {((m.ovr_4>=m.pot-2)).mean():.2f}")
