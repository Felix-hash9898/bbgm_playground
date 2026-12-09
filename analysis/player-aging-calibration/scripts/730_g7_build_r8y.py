"""Variants of the R8W 27/28 fix that leave ft and tp (means and sd) exactly as in R8L, so the veteran FT items
(C1-C3) cannot move through the spec. Prints the spec 27/28 any8 ratio for each variant; writes the chosen one."""
import json, copy, sys
import numpy as np
sys.path.insert(0, sys.argv[1])
from specmc import load, any8, TECH
root = sys.argv[2]
s0, L = load(f"{root}/cloud/pd/R8L.json")
def build(mean_keys, sd_keys):
    s = copy.deepcopy(s0); kn = s["knots"]; ai = {a: kn.index(a) for a in kn}
    for k in mean_keys:
        m = np.array(s["mean"][k], float); lo, hi = ai[24], ai[31]; tot = m[lo:hi + 1].sum()
        for _ in range(3):
            mm = m.copy()
            for a in range(25, 31):
                i = ai[a]; mm[i] = .25 * m[i - 1] + .5 * m[i] + .25 * m[i + 1]
            m = mm
        m[lo:hi + 1] += (tot - m[lo:hi + 1].sum()) / (hi - lo + 1)
        s["mean"][k] = [float(x) for x in m]
    for k in sd_keys:
        a0, a1 = s0["sd"][k][ai[23]], s0["sd"][k][ai[31]]
        for a in range(24, 31):
            s["sd"][k][ai[a]] = float(a0 + (a1 - a0) * (a - 23) / 8)
    return s
r0 = any8(s0, L, 27) / any8(s0, L, 28)
print("R8L 27/28", round(r0, 3))
NOFT = [k for k in TECH if k not in ("ft", "tp")]
var = {"Y: 8 means + oiq/pss/reb sd": (NOFT, ["oiq", "pss", "reb"]),
       "Y-a: 8 means only": (NOFT, []),
       "Y-b: oiq/pss/reb sd only": ([], ["oiq", "pss", "reb"])}
out = {}
for name, (mk, sk) in var.items():
    s = build(mk, sk); out[name] = s
    print(name, "27/28", round(any8(s, L, 27) / any8(s, L, 28), 3), "| any8 by age 24-31:",
          [round(any8(s, L, a), 3) for a in range(24, 32)])
print("R8L any8 by age 24-31:", [round(any8(s0, L, a), 3) for a in range(24, 32)])
s = out["Y: 8 means + oiq/pss/reb sd"]; s["name"] = "R8Y"; assert s["selftest"]["age"] < 24
for k in ("ft", "tp"):
    assert s["mean"][k] == s0["mean"][k] and s["sd"][k] == s0["sd"][k]
json.dump(s, open(f"{root}/cloud/pd/R8Y.json", "w"))
