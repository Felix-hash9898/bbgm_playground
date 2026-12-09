"""Build R8W from R8L: all technical means smoothed over 25-30 with [.25,.5,.25] three times, keeping each
rating's total over 24-31, so the age-28 mean breakpoint inherited from PD9U becomes a ramp;
oiq, pss, reb and ft sd at 24-30 linear between R8L's age-23 and age-31 values. lam, the other sd, 32+ unchanged."""
import json, copy, sys
import numpy as np
sys.path.insert(0, sys.argv[1])
from specmc import load, any8, TECH
root = sys.argv[2]
s0, L = load(f"{root}/cloud/pd/R8L.json"); s = copy.deepcopy(s0); kn = s["knots"]; ai = {a: kn.index(a) for a in kn}
for k in TECH:
    m = np.array(s["mean"][k], float); lo, hi = ai[24], ai[31]; tot = m[lo:hi + 1].sum()
    for _ in range(3):
        mm = m.copy()
        for a in range(25, 31):
            i = ai[a]; mm[i] = .25 * m[i - 1] + .5 * m[i] + .25 * m[i + 1]
        m = mm
    m[lo:hi + 1] += (tot - m[lo:hi + 1].sum()) / (hi - lo + 1)
    s["mean"][k] = [float(x) for x in m]
    print(k, "R8L", [round(s0["mean"][k][ai[a]], 2) for a in range(24, 32)], "R8W", [round(s["mean"][k][ai[a]], 2) for a in range(24, 32)])
for k in ("oiq", "pss", "reb", "ft"):
    a0, a1 = s0["sd"][k][ai[23]], s0["sd"][k][ai[31]]
    for a in range(24, 31):
        s["sd"][k][ai[a]] = float(a0 + (a1 - a0) * (a - 23) / 8)
s["name"] = "R8W"; assert s["selftest"]["age"] < 24
json.dump(s, open(f"{root}/cloud/pd/R8W.json", "w"))
print("27/28 ratio R8L", round(any8(s0, L, 27) / any8(s0, L, 28), 3), "R8W", round(any8(s, L, 27) / any8(s, L, 28), 3))
