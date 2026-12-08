"""Growth round 7, study 20: causal individual effect of each rating's growth draw on next-season box-score change.
Growth draws are random given age, so regressing the change of a box-score channel (both seasons >= 500 min) on the
realised draws d_* with age x arm fixed effects identifies individual effects. Arms PD9U, R7A, R7C, ages <= 30.
Output: results/g7/growth_draw_jacobian.csv
"""
import sys, numpy as np, pandas as pd
K = ["stre","spd","jmp","endu","ins","dnk","ft","fg","tp","oiq","diq","drb","pss","reb"]
CH = ["bpm","obpm","dbpm","tov36","ast36","plays36","ts","blk36","stl36","drb36","orb36","mp82"]
cols = ["arm","start","seed","pid","season","age","gp","draft_year"] + CH + ["d_" + k for k in K]
S = pd.concat([pd.read_parquet(f"results/g7/{f}", columns=cols) for f in ("native_player_years_g7.parquet","holdout_player_years.parquet")])
S = S[S.arm.isin(["PD9U","R7A","R7C"]) & (S.gp > 0)]
key = ["arm","start","seed","pid"]
prev = S[key + ["season"] + CH].assign(season=lambda x: x.season + 1)
a = S.merge(prev, on=key + ["season"], suffixes=("", "_p"))
a = a[(a.mp82 >= 500) & (a.mp82_p >= 500) & a.d_oiq.notna() & (a.age <= 30)]
X = a[["d_" + k for k in K]].to_numpy(float)
F = pd.get_dummies(a.age.astype(str) + a.arm, drop_first=True).to_numpy(float)
Xf = np.column_stack([X, F, np.ones(len(a))])
P = np.linalg.pinv(Xf.T @ Xf)
rows = {}
for c in CH:
    y = (a[c] - a[c + "_p"]).to_numpy(float)
    b = P @ Xf.T @ y
    res = y - Xf @ b; s2 = (res ** 2).sum() / (len(y) - Xf.shape[1])
    rows[c] = pd.Series(b[:len(K)], index=K); rows[c + "_se"] = pd.Series(np.sqrt(np.diag(s2 * P))[:len(K)], index=K)
T = pd.DataFrame(rows)
T.to_csv("results/g7/growth_draw_jacobian.csv")
pd.set_option("display.width", 250)
print("n =", len(a), "; causal individual effect per +1 rating point of the growth draw (age x arm fixed effects), ages <= 30")
print(T[CH].round(4).to_string())
print(T[["bpm_se","tov36_se","obpm_se","dbpm_se"]].round(4).to_string())
