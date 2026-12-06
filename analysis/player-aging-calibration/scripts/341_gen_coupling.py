"""Study 46a: coupling of the prospect generator with the growth rule (offline port, no GameSim).

Port of genRatings.basketball (fb38275a0): height from random.heightDist (parsed from src/common/random.ts), type by
height, group factors N(1,.2) bounded [.2,1.2], typeFactors, base means, limitRating.  A pool generated at 19 develops
pre-draft for 0..4 years with (a) OLD (fb38275a0 formula, what every PD arm uses pre-draft today) or (b) PD8.
Reports mean ratings and OVR by age at draft, and the OVR gap OLD-predraft minus PD8-predraft.
Output: results/pd_restart/gen_coupling.csv
"""
import os
import re
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import pd_model as M  # noqa: E402

SRC = os.path.join(ROOT, "..", "..", "src", "common", "random.ts")
txt = open(SRC).read()
blk = txt[txt.index("export const heightDist"):]
blk = blk[:blk.index("\n};")]
pairs = re.findall(r"r < ([0-9.e-]+)\)\s*\{\s*return (\d+);", blk)
CUM = np.array([float(a) for a, _ in pairs])
HTS = np.array([int(b) for _, b in pairs])
LAST = int(re.findall(r"return (\d+);", blk)[-1])

KEYS = M.KEYS
BASE = dict(stre=37, spd=40, jmp=40, endu=17, ins=27, dnk=27, ft=32, fg=32, tp=32, oiq=22, diq=22, drb=37, pss=37, reb=37)
TF = {"point": dict(jmp=1.65, spd=1.65, drb=1.5, pss=1.5, ft=1.4, fg=1.4, tp=1.4, oiq=1.2, endu=1.4),
      "wing": dict(drb=1.2, dnk=1.5, jmp=1.4, spd=1.4, ft=1.2, fg=1.2, tp=1.2),
      "big": dict(stre=1.2, ins=1.6, dnk=1.5, reb=1.4, ft=.8, fg=.8, tp=.8, diq=1.2)}
ATH, SHO, SKI = {"stre", "spd", "jmp", "endu", "dnk"}, {"ft", "fg", "tp"}, {"oiq", "diq", "drb", "pss", "reb"}


def gen(n, rng, base=None, common_sd=None, fsd=.2, flo=.2):
    base = {**BASE, **(base or {})}
    r = rng.uniform(size=n)
    h = np.where(r < CUM[-1], HTS[np.searchsorted(CUM, r, side="right").clip(0, len(HTS) - 1)], LAST).astype(float)
    h = h + rng.uniform(size=n) - .5
    wing = h + rng.integers(-1, 2, size=n)
    hgt = np.clip(np.floor(100 * (wing - 66) / 27), 0, 100)
    u = rng.uniform(size=n)
    typ = np.where(hgt >= 59, np.where(u < .01, "point", np.where(u < .05, "wing", "big")),
                   np.where(hgt <= 33, np.where(u < .1, "wing", "point"),
                            np.where(u < .03, "point", np.where(u < .3, "big", "wing"))))
    f = {g: np.clip(rng.normal(1, fsd, n), flo, 1.2) for g in ["ath", "sho", "ski", "ins"]}
    fc = np.ones(n) if common_sd is None else np.clip(rng.normal(1, common_sd, n), .5, 1.5)
    R = np.zeros((n, 14))
    for i, k in enumerate(KEYS):
        grp = "ath" if k in ATH else "sho" if k in SHO else "ski" if k in SKI else "ins"
        tf = np.array([TF[t].get(k, 1.0) for t in typ])
        R[:, i] = np.clip(np.floor(fc * f[grp] * tf * rng.normal(base[k], 3, n)), 0, 100)
    return R, hgt, typ


def main(n=20000):
    rng = np.random.default_rng(5)
    R0, h0, typ = gen(n, rng)
    rows = []
    for name, model in [("OLD", M.OLD()), ("PD8", M.PD8())]:
        path, hp = M.run(model, R0, h0, np.full(n, 19.0), 4, seed=11)
        for y in range(5):
            o = M.ovr(hp[y], path[y])
            row = {"predraft": name, "age": 19 + y, "ovr_mean": o.mean(), "ovr_p90": np.percentile(o, 90), "ovr_p99": np.percentile(o, 99)}
            row.update({k: path[y][:, i].mean() for i, k in enumerate(KEYS)})
            rows.append(row)
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/pd_restart/gen_coupling.csv"), index=False)
    pd.set_option("display.width", 250)
    print(T.round(1).to_string(index=False))
    a = T.set_index(["predraft", "age"])
    print("OVR gap OLD-predraft minus PD8-predraft by age:", (a.loc["OLD"].ovr_mean - a.loc["PD8"].ovr_mean).round(2).to_dict())
    print("rating gap at 22:", (a.loc[("OLD", 22)] - a.loc[("PD8", 22)])[KEYS].round(1).to_dict())
    print("type mix:", pd.Series(typ).value_counts(normalize=True).round(3).to_dict(), " height in mean/sd of generated pool:",
          round(float((66 + h0 * 27 / 100).mean()), 2), round(float((66 + h0 * 27 / 100).std()), 2))


if __name__ == "__main__":
    main()
