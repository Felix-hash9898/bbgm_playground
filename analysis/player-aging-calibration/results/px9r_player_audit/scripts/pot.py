import pandas as pd, numpy as np, sys
tag = sys.argv[1]
P = pd.read_pickle(f"data/pool_{tag}.pkl")
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
P["last"] = P.start + P.years - 1
for age0 in [20, 22]:
    print(f"\npot shown at age {age0} (season>=start+1, so the arm's own pot) vs best ovr at ages {age0+1}..28 (players followed to 27+)")
    for arm in ["OLD", "PX8k", "PX9r"]:
        d = P[P.arm == arm]
        b = d[(d.age == age0) & (d.season >= d.start + 1) & (d.season + (27 - age0) <= d["last"])]
        fut = d[(d.age > age0) & (d.age <= 28)].groupby(["lg", "pid"]).ovr.max().rename("peak")
        m = b.merge(fut, on=["lg", "pid"], how="left")
        m["peak"] = m.peak.fillna(m.ovr)  # out of league: treat as never improved
        m["err"] = m.peak - m.pot
        g = m.groupby(pd.cut(m.pot, [0, 50, 55, 60, 65, 70, 75, 100]), observed=True)
        print(arm, "n", len(m), " by pot band: mean(peak-pot) / sd / P(peak>=pot):")
        print("   ", {str(k): (round(x.err.mean(), 1), round(x.err.std(), 1), round((x.err >= 0).mean(), 2), len(x)) for k, x in g})
