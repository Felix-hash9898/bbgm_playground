"""PD restart, study 9: over-identification test of the young-player gap (develop ages <= 23).
For each production stat, the gap = real - PD1 (observed one-year change among regulars, in regular sd, same selection;
run PDX = runs 47479971348 + 47562745864). The GameSim sensitivity of the stat to one rating point (derivative of the
PD1 arm's own cross-sectional ratings -> stat map at young regulars' mean ratings) turns each gap into an implied extra
yearly change of that rating. If one rating explains a gap, the implied values from all the stats it drives agree
(over-identified); disagreeing or sign-flipped values reject it and point at the GameSim mapping instead.
Output: results/pd_restart/overid.csv
"""
import importlib
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pd_model as M  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_s = importlib.import_module("308_pd_age_curve_attrib")
RC = ["r_" + k for k in M.KEYS]
STATS = ["ts", "use36", "pts36", "ast36", "tov_r", "fta36", "rim36", "tpa36", "pf36", "stl36", "blk36", "trb36", "bpm"]


def main():
    A = pd.read_csv(os.path.join(ROOT, "results/pd_restart/run_PDX/score_age_curve.csv"))
    A = A[(A.arm == "PD1") & (A.band == os.environ.get("OVERID_BAND", "<=23"))].set_index("stat")
    sim = _s.add_rates(pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDX.parquet")))
    sim = sim[sim.arm == "PD1"]
    reg = sim[sim["min"] >= 800]
    young = reg[reg.age.between(*[int(v) for v in os.environ.get("OVERID_AGES", "19,23").split(",")])]
    R0, h0 = young[RC].mean().to_numpy(), np.array([young.r_hgt.mean()])
    rows = []
    for s in STATS:
        ok = reg[s].notna()
        X = _s.design(reg.loc[ok, RC].to_numpy(float), reg.loc[ok, "r_hgt"].to_numpy(float))
        beta = np.linalg.lstsq(X, reg.loc[ok, s].to_numpy(float), rcond=None)[0]
        sd = reg[s].std()
        base = _s.design(R0[None], h0) @ beta
        gap = A.loc[s, "real"] - A.loc[s, "obs"]
        row = {"stat": s, "gap_sd": gap}
        for k in os.environ.get("OVERID_KEYS", "oiq,diq,dnk,stre,ins,drb,pss,spd").split(","):
            R1 = R0.copy()
            R1[M.IDX[k]] += 1
            sens = float((_s.design(R1[None], h0) @ beta - base)[0]) / sd
            row["sens_" + k] = sens
            row["implied_" + k] = gap / sens if abs(sens) > 1e-4 else np.nan
        rows.append(row)
    D = pd.DataFrame(rows)
    D.to_csv(os.path.join(ROOT, "results/pd_restart/overid.csv"), index=False)
    pd.set_option("display.width", 250)
    print(D[["stat", "gap_sd"] + [c for c in D.columns if c.startswith("sens_")]].round(4).to_string(index=False))
    print(D[["stat", "gap_sd"] + [c for c in D.columns if c.startswith("implied_")]].round(1).to_string(index=False))


if __name__ == "__main__":
    main()
