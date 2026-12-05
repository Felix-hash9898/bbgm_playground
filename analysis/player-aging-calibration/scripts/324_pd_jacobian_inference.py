"""PD study 25: what do the causal GameSim Jacobians (study 20) imply about learning speeds and individual variance?

Means (young <= 23 and veterans 32-34, 35+): gap g_j = real - PD1 age-curve value per year (same selection, z units,
run_PDZ/score_age_curve.csv).  If the gap were a rating learning-speed error, g ~ J x with x = extra rating change per
year.  Per rating k: x_k implied by each of its channels j (g_j / J_jk where |J_jk| is a main channel) must agree.
Ridge least squares over all ratings gives the best combined x and the share of the gap it explains.
Variance (young): lasting variance per extra year of stat j, real vs PD1 (horizon_var*.csv, mean over h = 2..5).
Under independent rating shocks the box-level lasting variance moves by sum_k J_jk^2 * d(s_k^2); the deficit per stat
divided by J_jk^2 of its main rating gives the implied extra rating variance - again over-identified across channels.
Output: results/pd_restart/jacobian_mean_inference.csv, jacobian_var_inference.csv
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = os.path.join(ROOT, "results/pd_restart")
STATS = ["ft_pct", "tp_pct", "pts36", "use36", "ts", "ast36", "tov_r", "fta36", "rim36", "tpa36", "stl36", "blk36",
         "trb36", "pf36"]
MAIN = 0.015   # |J| per point above which a stat counts as a channel of the rating


def mean_side():
    a = pd.read_csv(os.path.join(R, "run_PDZ/score_age_curve.csv"))
    rows = []
    for g, bands in [("young", ["<=23"]), ("vet", ["32-34", "35+"])]:
        J = pd.read_csv(os.path.join(R, f"jacobian_{g}.csv"), index_col=0)[STATS]
        for b in bands:
            x = a[(a.band == b) & (a.arm == "PD1")].set_index("stat")
            gap = (x.real - x.obs).reindex(STATS)
            for k in J.index:
                for j in STATS:
                    if abs(J.loc[k, j]) >= MAIN and pd.notna(gap[j]):
                        rows.append({"group": g, "band": b, "rating": k, "stat": j, "J": J.loc[k, j], "gap": gap[j],
                                     "implied_extra_per_year": gap[j] / J.loc[k, j]})
            ok = gap.notna()
            A = J.T.loc[ok[ok].index].to_numpy()
            y = gap[ok].to_numpy()
            lam = 1e-3
            xs = np.linalg.solve(A.T @ A + lam * np.eye(A.shape[1]), A.T @ y)
            fit = A @ xs
            print(f"== {g} {b}: ridge combined extra rating change per year (explains "
                  f"{1 - np.sum((y - fit) ** 2) / np.sum(y ** 2):.0%} of the squared gap)")
            print(pd.Series(xs, index=J.index).round(2).to_string())
            print(pd.DataFrame({"gap": y, "fit": fit}, index=ok[ok].index).round(3).T.to_string())
    M = pd.DataFrame(rows)
    M.to_csv(os.path.join(R, "jacobian_mean_inference.csv"), index=False)
    print("== per-channel implied extra rating change per year (agreement across a rating's channels = learning speed;"
          " disagreement = mapping or role)")
    print(M.pivot_table(index=["group", "band", "rating"], columns="stat", values="implied_extra_per_year").round(1).to_string())


def var_side():
    hv = pd.concat([pd.read_csv(os.path.join(R, "horizon_var.csv")), pd.read_csv(os.path.join(R, "horizon_var_role.csv"))]).drop_duplicates(["world", "band", "var", "h"])
    v1 = hv[hv.h == 1].set_index(["world", "band", "var"]).v
    hv["inc"] = (hv.v - v1.reindex(pd.MultiIndex.from_frame(hv[["world", "band", "var"]])).to_numpy()) / (hv.h - 1).replace(0, np.nan)
    inc = hv[hv.h >= 2].groupby(["world", "band", "var"]).inc.mean()
    J = pd.read_csv(os.path.join(R, "jacobian_young.csv"), index_col=0)
    sd = pd.read_csv(os.path.join(R, "run_PDZ/score_development.csv"))
    sd = sd[(sd.arm == "PD1") & (sd.band == "<=23")].iloc[0]
    rows = []
    for j in ["ft_pct", "tp_pct", "ast36", "tov_r", "stl36", "blk36", "trb36", "ts", "pts36", "use36"]:
        try:
            real, pd1 = inc[("real", "<=24", j)], inc[("PD1", "<=24", j)]
        except KeyError:
            continue
        for k in J.index:
            if abs(J.loc[k, j]) >= MAIN:
                s0 = sd[f"sd_{k}"]
                need = (real - pd1) / J.loc[k, j] ** 2
                rows.append({"stat": j, "rating": k, "real_inc": real, "pd1_inc": pd1, "J": J.loc[k, j], "pd1_sd": s0,
                             "implied_sd_if_alone": np.sqrt(max(s0 ** 2 + need, 0)), "ratio": np.sqrt(max(s0 ** 2 + need, 0)) / s0})
    V = pd.DataFrame(rows)
    V.to_csv(os.path.join(R, "jacobian_var_inference.csv"), index=False)
    print("== young lasting variance: rating sd that alone would close each stat's gap (PD1 young sd shown)")
    print(V.round(3).to_string(index=False))


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    mean_side()
    var_side()
