import pandas as pd, numpy as np, sys
from lib import SK
tag = sys.argv[1]; a0, a1 = int(sys.argv[2]), int(sys.argv[3])
P = pd.read_pickle(f"data/pool_{tag}.pkl")
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
rows = []
for arm in ["OLD", "PX8k", "PX9r"]:
    d = P[(P.arm == arm)]
    b = d[(d.age == a0) & (d.season >= d.start + 1) & (d.mpg >= 25) & (d.ovr >= 60)]
    e = d[d.age == a1]
    m = b.merge(e, on=["lg", "pid"], suffixes=("", "_e"))
    r = {k: (m[k + "_e"] - m[k]).mean() for k in ["r_" + x for x in SK] + ["ovr"]}
    r["n_base"] = len(b); r["still_in_data"] = len(m) / max(len(b), 1); r["mpg_e"] = m.mpg_e.mean()
    rows.append(pd.Series(r, name=arm))
print(f"rating change age {a0}->{a1}, base: mpg>=25 ovr>=60 at {a0} (survivors only)")
print(pd.DataFrame(rows).round(1).to_string())
