"""Study 46c: within-class spread of the generator (offline port; PD8 pre-draft; G4 declaration and base shifts).

Variants of the group factors N(1, sd) bounded [lo, 1.2]: fb38275a0 (sd .2, lo .2), truncated lower tail (lo .6),
compressed (sd .14).  Drafted class = top 60 of 70 by OVR at declaration, declaration age by the real mix.
Reports OVR at the draft by overall-pick band and the class shape.  The real target is box-level (draft_entry.csv:
flat rookie BPM gradient by pick), so this only sizes the effect before the cloud test.
"""
import os, sys
import numpy as np
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import importlib.util
s = importlib.util.spec_from_file_location("g", os.path.join(ROOT, "scripts/341_gen_coupling.py")); G = importlib.util.module_from_spec(s); s.loader.exec_module(G)
import pd_model as M

BASE4 = {"oiq": 22 + 17.4, "diq": 22 + 7.8, "endu": 17 + 5.1, "tp": 32 - 2.4}


def gen_v(n, rng, sd, lo):
    R, h, t = G.gen(n, rng, base=dict(BASE4), fsd=sd, flo=lo)
    return R, h


def classes(sd, lo, ncls=300, seed=3):
    rng = np.random.default_rng(seed)
    n = 70 * ncls
    R, h = gen_v(n, rng, sd, lo)
    age_mix = np.array([.131, .222, .203, .276, .168])
    ages = rng.choice([19, 20, 21, 22, 23], size=n, p=age_mix)
    out = np.zeros(n)
    for a in range(19, 24):
        idx = ages == a
        path, hp = M.run(M.PD8(), R[idx], h[idx], np.full(idx.sum(), 19.0), a - 19, seed=a)
        out[idx] = M.ovr(hp[-1], path[-1])
    cls = out.reshape(ncls, 70)
    srt = -np.sort(-cls, 1)[:, :60]
    band = {"1-5": srt[:, :5].mean(), "6-14": srt[:, 5:14].mean(), "15-30": srt[:, 14:30].mean(), "31-60": srt[:, 30:60].mean()}
    return {**{k: round(v, 1) for k, v in band.items()}, "gradient_1-5_to_15-30": round(band["1-5"] - band["15-30"], 1),
            "p99_all": round(float(np.percentile(out, 99)), 1), "sd_all": round(float(out.std()), 1)}


rows = {}
for name, sd, lo in [("fb38275a0 factors (sd .2, lo .2)", .2, .2), ("truncated tail (lo .6)", .2, .6), ("compressed (sd .14)", .14, .2),
                     ("truncated + compressed (sd .14, lo .6)", .14, .6)]:
    rows[name] = classes(sd, lo)
T = pd.DataFrame(rows).T
pd.set_option("display.width", 220)
print(T.to_string())
T.to_csv(os.path.join(ROOT, "results/pd_restart/gen_spread.csv"))
