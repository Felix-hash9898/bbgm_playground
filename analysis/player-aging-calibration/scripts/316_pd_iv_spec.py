"""PD restart, study 11: controlled GameSim interventions - same players, same rosters, same seeds.

League: real start 2021 (opening rosters identical across seeds: same pids, teams, ratings). Before the season, one
group's ratings get a precomputed change; nobody else changes; the season and the following offseason are played by
the untouched fb38275a0 build. Paired against the no-change scenario of the same seed, the group's box production,
minutes and next-season retention isolate the causal effect of the rating change (GameSim + rotation + roster
decisions), instead of a cross-sectional map.
  veterans  (age 30-36 at 2021):  V0 none | V1 OLD mean 3y | V2 PD1 mean 3y | V3 PD1 physical only | V4 PD1 skills only
            | V5 PD1 with physical decline x2 | V6 PD1 + oiq/diq -1.5/yr | V7 OLD one random 3y draw | V8 PD1 one draw
  young     (age <= 23):           Y0 none | Y1 PD1 mean 3y | Y2 PD1b mean 3y | Y3 OLD mean 3y
            | Y4 PD1 + dnk/stre +3/yr | Y5 PD1 + drb +3/yr
Means: 400 replays of each player's own ratings and age (so limits / reversion act as in the rule).
Output: cloud/pd/iv/IV_<scenario>.json  {"group": .., "deltas": {pid: [14 changes in KEYS order]}}
"""
import gzip
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pd_model as M  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CELL = os.path.join(ROOT, "results/pd_restart/run_47479971348/cells/OLD__2021__71/full__2021__OLD__71.json.gz")
OUT = os.path.join(ROOT, "cloud/pd/iv")
YEARS = 3


def opening():
    d = json.load(gzip.open(CELL))
    m = {x[0]: x[1] for x in d["openingMarket"]}
    rows = []
    for p in d["players"]:
        if m.get(p["pid"], -9) < 0:
            continue
        r = [x for x in p["ratings"] if x["season"] == 2021][0]
        rows.append((p["pid"], 2021 - p["born"], r["hgt"], [r[k] for k in M.KEYS]))
    return rows


def path(model, R, h, a, reps, seed):
    n = len(a)
    Rr = np.repeat(R, reps, 0)
    hr = np.repeat(h, reps)
    ar = np.repeat(a, reps)
    p, _ = M.run(model, Rr, hr, ar, YEARS, seed=seed)
    return (p[YEARS] - p[0]).reshape(n, reps, 14)


def main():
    os.makedirs(OUT, exist_ok=True)
    op = opening()
    pid = np.array([x[0] for x in op])
    age = np.array([x[1] for x in op], float)
    hgt = np.array([x[2] for x in op], float)
    R = np.array([x[3] for x in op], float)
    groups = {"vet": (age >= 30) & (age <= 36), "young": age <= 23}
    PH = np.isin(M.KEYS, ["stre", "spd", "jmp", "endu"])
    IQ = np.isin(M.KEYS, ["oiq", "diq"])
    specs = {}
    for g, m in groups.items():
        Rg, hg, ag, pg = R[m], hgt[m], age[m], pid[m]
        # develop ages for the 3 offseasons are age+1..age+3 (M.run steps age0 + y)
        old_m = path(M.OLD(), Rg, hg, ag, 400, 1).mean(1)
        pd_m = path(M.PD1(), Rg, hg, ag, 400, 2).mean(1)
        if g == "vet":
            specs["V0"] = np.zeros_like(pd_m)
            specs["V1"] = old_m
            specs["V2"] = pd_m
            specs["V3"] = pd_m * PH
            specs["V4"] = pd_m * ~PH
            specs["V5"] = pd_m + pd_m * PH
            specs["V6"] = pd_m + IQ * (-1.5 * YEARS)
            specs["V7"] = path(M.OLD(), Rg, hg, ag, 1, 7)[:, 0]
            specs["V8"] = path(M.PD1(), Rg, hg, ag, 1, 8)[:, 0]
        else:
            pdb = path(M.PD1b(), Rg, hg, ag, 400, 3).mean(1)
            specs["Y0"] = np.zeros_like(pd_m)
            specs["Y1"] = pd_m
            specs["Y2"] = pdb
            specs["Y3"] = old_m
            specs["Y4"] = pd_m + np.isin(M.KEYS, ["dnk", "stre"]) * 3.0 * YEARS
            specs["Y5"] = pd_m + np.isin(M.KEYS, ["drb"]) * 3.0 * YEARS
        for name in [s for s in specs if s[0] == ("V" if g == "vet" else "Y")]:
            D = specs[name]
            json.dump({"name": "IV_" + name, "group": g, "keys": M.KEYS, "years": YEARS,
                       "deltas": {str(int(p)): [round(float(v), 2) for v in D[i]] for i, p in enumerate(pg)}},
                      open(os.path.join(OUT, f"IV_{name}.json"), "w"), separators=(",", ":"))
            lin = D @ M.WV
            print(f"IV_{name}: {g} n={len(pg)}  mean linear-OVR change {lin.mean():+.2f} (sd {lin.std():.2f});"
                  f" mean per rating {dict(zip(M.KEYS, np.round(D.mean(0), 1)))}")


if __name__ == "__main__":
    main()
