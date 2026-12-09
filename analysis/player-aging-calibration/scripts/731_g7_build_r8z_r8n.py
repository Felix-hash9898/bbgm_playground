"""Build R8Z and R8N from R8Y (R8L with the 27/28 fix, ft/tp untouched).
R8Z: R8Y + the box-matched skill composition (729 ridge solve on the 21-cell R8L-vs-NBA box gaps, comp_shift_r8z.json).
     The per-band yearly shifts are placed at ages <=21 (19-22 band), 24 (23-25), 27-28 (26-28), linear in between,
     reaching 0 at age 30, so no new mean breakpoint appears.
R8N: R8Z + young endurance growth at the physiological evidence: trained young adults show no 4-year aerobic gain
     (NCAA D1 4-year VO2max study), so endu mean +1.0 at 19-23 (was +3.0) and .4/.3/.2/.1 at 24-27 (was 1.0-.5).
usage: 731.py SPECMC_DIR STUDY_ROOT"""
import json, copy, sys
import numpy as np
sys.path.insert(0, sys.argv[1])
from specmc import load, any8
root = sys.argv[2]
s0, L = load(f"{root}/cloud/pd/R8Y.json"); comp = json.load(open(f"{root}/results/g7/comp_shift_r8z.json"))
def shift_at(k, a):
    pts = [(19, comp["19-22"][k]), (21, comp["19-22"][k]), (24, comp["23-25"][k]), (27, comp["26-28"][k]), (28, comp["26-28"][k]), (30, 0.0)]
    xs, ys = zip(*pts)
    return float(np.interp(a, xs, ys)) if a <= 30 else 0.0
def with_selftest(s, base):
    kn = s["knots"]; i = kn.index(s["selftest"]["age"])
    s["selftest"]["mean"] = [round(m + (s["mean"][k][i] - base["mean"][k][i]), 3) for k, m in zip(s["keys"], base["selftest"]["mean"])]
    return s
z = copy.deepcopy(s0); kn = z["knots"]
for k in comp["19-22"]:
    z["mean"][k] = [m + shift_at(k, a) for m, a in zip(z["mean"][k], kn)]
z["name"] = "R8Z"; z = with_selftest(z, s0)
n = copy.deepcopy(z)
for a, v in {19: 1.0, 20: 1.0, 21: 1.0, 22: 1.0, 23: 1.0, 24: .4, 25: .3, 26: .2, 27: .1}.items():
    n["mean"]["endu"][kn.index(a)] = v
n["name"] = "R8N"; n = with_selftest(n, z)
for s in (z, n):
    json.dump(s, open(f"{root}/cloud/pd/{s['name']}.json", "w"))
    print(s["name"], "27/28 spec", round(any8(s, L, 27) / any8(s, L, 28), 3), "selftest mean", s["selftest"]["mean"])
    for k in list(comp["19-22"]) + ["endu"]:
        print("  ", k, [round(x, 2) for x in s["mean"][k][:12]])
W = dict(stre=.0777, spd=.123, jmp=.051, endu=.0632, ins=.0126, dnk=.0286, ft=.0202, fg=.01, tp=.0726, oiq=.133, diq=.159, drb=.059, pss=.062, reb=.01)
for s in (s0, z, n):
    print(s["name"], "raw ovr mean growth by age 19-30:", [round(sum(W[k] * s["mean"][k][kn.index(a)] for k in W), 2) for a in range(19, 31)])
