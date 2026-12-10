import pandas as pd, numpy as np
P = pd.concat([pd.read_pickle("data/pool_existing.pkl"), pd.read_pickle("data/pool_new.pkl")], ignore_index=True)
P["lg"] = P.arm + P.start.astype(str) + P.seed.astype(str) + P.kind
P = P.sort_values(["lg", "pid", "season"])
for c in ["ovr", "season", "pot"]:
    P["p" + c] = P.groupby(["lg", "pid"])[c].shift()
P["peak"] = P.groupby(["lg", "pid"]).ovr.cummax()
P["d"] = np.where(P.season - P.pseason == 1, P.ovr - P.povr, np.nan)
rows = []
for (arm, horizon), x in P[P.season >= P.start + 1].groupby(["arm", "years"]):
    ls = x[x.gp > 0].groupby(["lg", "season"]).ngroups / 10
    ev = {
        "E1 prime(24-29,ovr>=65) drop>=6 in 1 offseason": ((x.age.between(24, 29)) & (x.povr >= 65) & (x.d <= -6)).sum(),
        "E2 young(<=22,pot>=70) drop>=4": ((x.age <= 22) & (x.ppot >= 70) & (x.d <= -4)).sum(),
        "E3 age>=42 & 20+mpg": ((x.age >= 42) & (x.mpg >= 20) & (x.gp >= 20)).sum(),
        "E4 age>=40 & 30+mpg": ((x.age >= 40) & (x.mpg >= 30) & (x.gp >= 20)).sum(),
        "E5 age>=36 star within 2 of peak(>=72)": ((x.age >= 36) & (x.peak >= 72) & (x.ovr >= x.peak - 2) & (x.gp > 0)).sum(),
    }
    rows.append(pd.Series({k: v / ls for k, v in ev.items()}, name=f"{arm} {horizon}y"))
print("events per 10 league-seasons (= one 10-season save)")
print(pd.DataFrame(rows).round(2).T.to_string())
