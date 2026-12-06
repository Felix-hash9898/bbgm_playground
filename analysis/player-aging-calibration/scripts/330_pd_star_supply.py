"""PD study 30: long-run strength distribution - star supply by simulation year (year 0 = real roster, identical
across arms) and its make-up (real vs generated players).  18-year leagues only (2021, 2024, 2008 starts).
Per team-season among players with minutes: count OVR >= 60 / 65 / 70, top-1 / top-3 OVR per team.
Output: results/pd_restart/star_supply.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARMS = ["OLD", "PD1", "PD3m", "PD4", "PD5", "PD6", "PD7"]


def main():
    p = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDR.parquet"))
    p = p[p.arm.isin(ARMS) & (p.start != 1998) & (p["min"] > 0)].copy()
    p["k"] = p.season - p.start
    rows = []
    for (arm, lg, k), g in p.groupby(["arm", "league", "k"]):
        nt = g.n_teams.iloc[0]
        top = g.sort_values("ovr", ascending=False).groupby("tid").ovr
        rows.append({"arm": arm, "league": lg, "k": k, "n60": (g.ovr >= 60).sum() / nt, "n65": (g.ovr >= 65).sum() / nt,
                     "n70": (g.ovr >= 70).sum() / nt, "top1": top.max().mean(), "top3": top.apply(lambda s: s.head(3).mean()).mean(),
                     "gen_share_65": (g[g.ovr >= 65].real == 0).mean() if (g.ovr >= 65).any() else np.nan,
                     "ovr_p50": g.ovr.median()})
    S = pd.DataFrame(rows)
    S.to_csv(os.path.join(ROOT, "results/pd_restart/star_supply.csv"), index=False)
    pd.set_option("display.width", 220)
    kk = [0, 1, 3, 6, 9, 12, 15, 17]
    for m in ["n60", "n65", "n70", "top1", "top3", "ovr_p50", "gen_share_65"]:
        print("==", m, "(per team)")
        print(S[S.k.isin(kk)].pivot_table(index="k", columns="arm", values=m)[ARMS].round(2).to_string())


if __name__ == "__main__":
    main()
