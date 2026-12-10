import pandas as pd, numpy as np, sys
tag = sys.argv[1]
P = pd.read_pickle(f"data/pool_{tag}.pkl")
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
P["overall"] = np.where(P.draftRound >= 1, (P.draftRound - 1) * 30 + P.draftPick, 99)
bands = [0, 3, 10, 20, 30, 60, 999]; labels = ["1-3", "4-10", "11-20", "21-30", "2nd", "undrafted"]
for arm in ["OLD", "PX8k", "PX9r"]:
    d = P[(P.arm == arm) & (P.draftYear >= P.start) & (P.draftYear + 4 <= P.start + P.years - 1)]
    r1 = d[d.season == d.draftYear + 1][["lg", "pid", "ovr", "overall", "age"]].rename(columns={"ovr": "o1"})
    r4 = d[d.season == d.draftYear + 4][["lg", "pid", "ovr", "gp"]].rename(columns={"ovr": "o4"})
    m = r1.merge(r4, on=["lg", "pid"], how="left")
    m["gain"] = m.o4 - m.o1
    m["band"] = pd.cut(m.overall, bands, labels=labels)
    g = m.groupby("band", observed=True)
    print(arm, {str(k): (len(x), round(x.o1.mean(), 1), round(x.gain.mean(), 1), round((x.gain >= 10).mean(), 3), round((x.o4 >= 60).mean(), 3)) for k, x in g})
print("tuple: n, mean ovr yr1, mean gain yr1->yr4, P(gain>=10), P(ovr yr4 >=60)")
