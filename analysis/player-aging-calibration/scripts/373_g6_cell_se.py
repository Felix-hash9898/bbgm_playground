"""Growth round 6, study 73: between-cell uncertainty of the young lasting increments (PD9 vs PD9U, 12 cells each).
Per cell (one opening x one seed), s_w2 of each channel (study 53 estimator); mean over cells and SE = SD / sqrt(n)
(cells are independent leagues; the within-cell player bootstrap understates the uncertainty because all players of
a league share its context).  Paired difference PD9U - PD9 per (start, seed) where both exist.
Output: results/g6/cell_se.csv
"""
import importlib.util, os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("r", os.path.join(ROOT, "scripts/372_g6_replication.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
v, u, c, CH = R.v, R.u, R.c, R.CH


def main():
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet")); s["gscale"] = 1.0; s = c.rates(s)
    s["key"] = s.arm + s.start.astype(str) + s.seed.astype(str) + "/" + s.pid.astype(str)
    rows = []
    for (arm, start, seed), x in s[s.arm.isin(["PD8", "PD9", "PD9U", "PD9A", "PD9R", "PD9C"])].groupby(["arm", "start", "seed"]):
        P = v.pairs(c.zs(x.copy(), ["season"]), "key")
        f = v.fit(P).loc["s_w2"]
        rows.append({"arm": arm, "start": start, "seed": seed, **f.to_dict(), "bpm_net": u.resid_fit(P)[1]})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/cell_se.csv"), index=False)
    K = CH + ["bpm_net"]
    g = T.groupby("arm")
    out = pd.DataFrame({k: g[k].mean().round(3).astype(str) + "±" + (g[k].std() / np.sqrt(g[k].count())).round(3).astype(str) for k in K})
    out["n"] = g.size()
    pd.set_option("display.width", 300)
    print(out.to_string())
    a = T[T.arm == "PD9"].set_index(["start", "seed"])[K]; b = T[T.arm == "PD9U"].set_index(["start", "seed"])[K]
    d = (b - a).dropna()
    print("paired PD9U - PD9 (n cells", len(d), ")")
    print(pd.DataFrame({"diff": d.mean(), "se": d.std() / np.sqrt(len(d))}).round(3).T.to_string())


if __name__ == "__main__":
    main()
