import pandas as pd, numpy as np, sys
tag = sys.argv[1]
P = pd.read_pickle(f"data/pool_{tag}.pkl")
P = P[(P.gp >= 30) & (P.mpg >= 15) & (P.season >= P.start + 1)]
P["ob"] = pd.cut(P.ovr, [50, 58, 62, 66, 70, 75, 90])
P["ab"] = pd.cut(P.age, [18, 23, 29, 33, 36, 39, 48])
for arm in ["OLD", "PX8k", "PX9r"]:
    d = P[P.arm == arm]
    t = d.pivot_table(index="ob", columns="ab", values="bpm", aggfunc="mean", observed=True).round(1)
    n = d.pivot_table(index="ob", columns="ab", values="bpm", aggfunc="size", observed=True)
    m = d.pivot_table(index="ob", columns="ab", values="mpg", aggfunc="mean", observed=True).round(0)
    print(arm, "mean BPM by ovr band (rows) x age band (cols)"); print(t.to_string()); print(" n:"); print(n.to_string()); print(" mpg:"); print(m.to_string())
