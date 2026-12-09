"""Build R8U from R8L: only the technical sd at 24-32 changes, so that the share of any technical |d|>=8 falls
geometrically from R8L's age-23 value to its age-33 value; lam at those ages re-solved to keep R8L's BPM growth sd."""
import json, copy, sys
import numpy as np
import pandas as pd
sys.path.insert(0, sys.argv[1])
from specmc import load, any8, TECH
root = sys.argv[2]
s0, L = load(f"{root}/cloud/pd/R8L.json"); s = copy.deepcopy(s0); kn = s["knots"]; keys = s["keys"]; ai = {a: kn.index(a) for a in kn}
J = pd.read_csv(f"{root}/results/g7/growth_draw_jacobian.csv", index_col=0); jb = J.loc[keys, "bpm"].values
p23 = {k: s0["sd"][k][ai[23]] for k in TECH}; p33 = {k: s0["sd"][k][ai[33]] for k in TECH}
v23, v33 = any8(s0, L, 23), any8(s0, L, 33)
for a in range(24, 33):
    target = v23 * (v33 / v23) ** ((a - 23) / 10)
    lo, hi = 0.0, 1.0
    for _ in range(18):
        w = (lo + hi) / 2
        for k in TECH:
            s["sd"][k][ai[a]] = float(w * p23[k] + (1 - w) * p33[k])
        if any8(s, L, a, N=60000) > target: hi = w
        else: lo = w
def bpm_sd(spec, a, lam):
    sd = np.array([np.interp(a, kn, spec["sd"][k]) for k in keys]); R = (1 - lam**2) * (L @ L.T) + lam**2; np.fill_diagonal(R, 1)
    return np.sqrt(jb @ (np.outer(sd, sd) * R) @ jb)
lam = list(s0["lam"])
for a in range(24, 33):
    tgt = bpm_sd(s0, a, s0["lam"][ai[a]]); grid = np.linspace(0, .7, 141)
    lam[ai[a]] = float(grid[np.argmin([abs(bpm_sd(s, a, g) - tgt) for g in grid])])
s["lam"] = lam; s["name"] = "R8U"
a0 = s["selftest"]["age"]; assert a0 < 24, a0  # selftest age untouched by the change
json.dump(s, open(f"{root}/cloud/pd/R8U.json", "w"))
print("lam R8L", [round(x, 2) for x in s0["lam"][:15]]); print("lam R8U", [round(x, 2) for x in lam[:15]])
for k in ("oiq", "fg", "ins", "pss"):
    print(k, "sd R8L", [round(x, 2) for x in s0["sd"][k][4:15]], "R8U", [round(x, 2) for x in s["sd"][k][4:15]])
