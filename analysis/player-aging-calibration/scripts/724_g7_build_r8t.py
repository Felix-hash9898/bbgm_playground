"""Build R8T from R8L: smooth tail-volatility decline 22->33, smoothed means 21-30, diq mean from box evidence, lam re-solved for BPM growth sd."""
import json, copy, sys
import numpy as np
import pandas as pd
sys.path.insert(0, sys.argv[1])
from specmc import load, any8, TECH
root = sys.argv[2]
s0, L = load(f"{root}/cloud/pd/R8L.json"); s = copy.deepcopy(s0); kn = s["knots"]; keys = s["keys"]
J = pd.read_csv(f"{root}/results/g7/growth_draw_jacobian.csv", index_col=0); jb = J.loc[keys, "bpm"].values
ai = {a: kn.index(a) for a in kn}
# 1. means: smooth 21..30 twice with [.25,.5,.25], keep each rating's sum over 19..31
for k in keys:
    if k in ("ft", "tp"):
        continue  # veteran FT/TP fixes stay exactly as validated
    m = np.array(s["mean"][k], float); lo, hi = ai[19], ai[31]
    orig = m[lo:hi + 1].sum()
    for _ in range(2):
        mm = m.copy()
        for a in range(21, 31):
            i = ai[a]; mm[i] = .25 * m[i - 1] + .5 * m[i] + .25 * m[i + 1]
        m = mm
    m[lo:hi + 1] += (orig - m[lo:hi + 1].sum()) / (hi - lo + 1)
    s["mean"][k] = [float(x) for x in m]
# 2. diq mean: box evidence (stl36, dbpm) says young/prime defensive growth is too fast
adj = {19: -.4, 20: -.4, 21: -.4, 22: -.6, 23: -.6, 24: -.6, 25: -.6, 26: -.6, 27: -.6, 28: -.6, 29: -.4, 30: -.2}
s["mean"]["diq"] = [float(v + adj.get(a, 0)) for v, a in zip(s["mean"]["diq"], kn)]
# 3. technical sd: per-age blend of the age-22 and age-33 profiles so that any8 falls geometrically 22 -> 33
p22 = {k: s0["sd"][k][ai[22]] for k in TECH}; p33 = {k: s0["sd"][k][ai[33]] for k in TECH}
v22, v33 = any8(s, L, 22), any8(s, L, 33)
for a in range(23, 33):
    target = v22 * (v33 / v22) ** ((a - 22) / 11)
    lo_w, hi_w = 0.0, 1.0
    for _ in range(18):
        w = (lo_w + hi_w) / 2
        for k in TECH:
            s["sd"][k][ai[a]] = float(w * p22[k] + (1 - w) * p33[k])
        if any8(s, L, a, N=60000) > target: hi_w = w
        else: lo_w = w
# 4. lam: match R8L's BPM growth sd at every age
n = len(keys)
def bpm_sd(spec, a, lam):
    sd = np.array([np.interp(a, kn, spec["sd"][k]) for k in keys]); R = (1 - lam**2) * (L @ L.T) + lam**2; np.fill_diagonal(R, 1)
    return np.sqrt(jb @ (np.outer(sd, sd) * R) @ jb)
lam = list(s0["lam"])
for a in range(19, 41):
    tgt = bpm_sd(s0, a, np.interp(a, kn, s0["lam"]))
    grid = np.linspace(0, .7, 141); best = grid[np.argmin([abs(bpm_sd(s, a, g) - tgt) for g in grid])]
    lam[ai[a]] = float(best)
s["lam"] = lam; s["name"] = "R8T"
a0 = s["selftest"]["age"]
s["selftest"]["mean"] = [s0["selftest"]["mean"][i] + float(np.interp(a0, kn, s["mean"][k]) - np.interp(a0, kn, s0["mean"][k])) for i, k in enumerate(keys)]
s["selftest"]["sd"] = [s0["selftest"]["sd"][i] * float(np.interp(a0, kn, s["sd"][k]) / np.interp(a0, kn, s0["sd"][k])) for i, k in enumerate(keys)]
json.dump(s, open(f"{root}/cloud/pd/R8T.json", "w"))
print("lam R8L", [round(x, 2) for x in s0["lam"][:14]]); print("lam R8T", [round(x, 2) for x in lam[:14]])
for k in ("oiq", "fg", "diq", "stre", "endu"):
    print(k, "mean", [round(x, 2) for x in s["mean"][k][:14]], "sd", [round(x, 2) for x in s["sd"][k][:16]])
