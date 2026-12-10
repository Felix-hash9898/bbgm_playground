import pandas as pd, numpy as np, sys
tag = sys.argv[1]
P = pd.read_pickle(f"data/pool_{tag}.pkl"); T = pd.read_pickle(f"data/teams_{tag}.pkl")
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
T["lg"] = T.arm + "_" + T.start.astype(str) + "_" + T.seed.astype(str) + "_" + T.kind
for arm in ["OLD", "PX8k", "PX9r"]:
    d = P[(P.arm == arm) & (P.salary > 0) & (P.season >= P.start + 3)]
    tot = d.groupby(["lg", "season"]).salary.sum()
    old = d[d.age >= 35].groupby(["lg", "season"]).salary.sum().reindex(tot.index, fill_value=0)
    vold = d[d.age >= 38].groupby(["lg", "season"]).salary.sum().reindex(tot.index, fill_value=0)
    late = d[d.season >= d.start + 7]
    tot2 = late.groupby(["lg", "season"]).salary.sum(); old2 = late[late.age >= 35].groupby(["lg", "season"]).salary.sum().reindex(tot2.index, fill_value=0)
    t = T[(T.arm == arm) & (T.season >= T.start + 3)].copy()
    t["wp"] = t.won / (t.won + t.lost)
    sd = t.groupby(["lg", "season"]).wp.std().mean()
    ch = t[t.rounds >= 4]
    distinct = ch.groupby("lg").tid.nunique() / ch.groupby("lg").season.nunique()
    maxc = ch.groupby(["lg", "tid"]).size().groupby("lg").max()
    age = t.groupby(["lg", "season"]).avgAge.mean().mean()
    champ_age = ch.avgAge.mean()
    print(f"{arm}: payroll share age>=35 {(old/tot).mean():.3f} (yrs 8-10+: {(old2/tot2).mean():.3f})  age>=38 {(vold/tot).mean():.3f} | team avgAge {age:.1f} champ avgAge {champ_age:.1f} | win% sd {sd:.3f} | distinct champs/season {distinct.mean():.2f} max titles/team {maxc.mean():.2f}")
