"""Growth round 7, study 7: fixed-player experiment for the G7 candidates (offline, same players, same start ratings).

Same players as study 61 (script 361): real players of the 2011 / 2016 / 2018 openings and the real draft prospects of
their windows, 8 developments each, no rotation, injury or retirement (pure growth rule). REPS seeds per model.
Rating-level acceptance items (results/g7/ACCEPTANCE.md):
  A2  sd(age) smoothness: largest adjacent-age sd ratio over 20-38 for each rating; share of player-years with any
      technical |delta| >= 8 at 27 vs 28;
  A3  share with any technical |delta| >= 8 by age band (technical = ins dnk ft fg tp oiq diq drb pss reb);
  A4  consecutive reversals: |delta| >= 8 then >= 8 the other way next year, per technical rating;
  A5  lag-1 / lag-2 correlation of yearly changes;
  C   veterans (start 30-33): 6-year change of ft, tp, oiq, dnk; share of good shooters (ft >= 75 at start) still
      >= 75 after 4 years; technical spread between replicate seeds for the same veteran after 6 years;
  young (start <= 22): 6-year OVR change mean / sd, P(peak >= 65 / 70), lottery failure (top-14 prospect whose peak
      < start + 3).
Output: results/g7/fixed_players.csv
"""
import os
import sys
import importlib.util

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import pd_model as M  # noqa: E402
import pd_g7 as G  # noqa: E402

spec = importlib.util.spec_from_file_location("s361", os.path.join(ROOT, "scripts/361_g6_fixed_players.py"))
s361 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s361)
REPS = int(os.environ.get("REPS", 12))
YEARS = 8
TECH = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
TI = [M.IDX[k] for k in TECH]


def main():
    P = s361.players()
    R0, h0, a0 = P[M.KEYS].to_numpy(float), P.hgt.to_numpy(float), P.age.to_numpy(float)
    P["ovr0"] = M.ovr(h0, R0)
    P["top14"] = False
    pr = P.kind == "prospect"
    P.loc[pr, "top14"] = P[pr].groupby(["league", "class"]).ovr0.rank(ascending=False, method="first") <= 14
    models = {"OLD": M.OLD, "PD9U": M.PD9U, **G.CANDIDATES}
    rows, ages_rows = [], []
    vet = (a0 >= 30) & (a0 <= 33)
    young = a0 <= 22
    vet_paths = {}
    for name, mk in models.items():
        model = mk()
        reps = []
        for rep in range(REPS):
            path, hp = M.run(model, R0, h0, a0, YEARS, seed=7000 + rep)
            D = np.diff(path, axis=0)  # (Y, n, 14)
            age = a0[None, :] + np.arange(1, YEARS + 1)[:, None]  # develop age of each step
            O = np.stack([M.ovr(hp[y], path[y]) for y in range(YEARS + 1)])
            d = {"model": name, "rep": rep}
            big = (np.abs(D[:, :, TI]) >= 8).any(axis=2)
            for lo, hi in [(19, 22), (23, 23), (24, 27), (28, 28), (29, 31), (32, 35), (36, 40)]:
                msk = (age >= lo) & (age <= hi)
                d[f"any8_{lo}_{hi}"] = big[msk].mean()
            d["any8_27"] = big[age == 27].mean()
            d["any8_28"] = big[age == 28].mean()
            for k in TECH:
                x = D[:, :, M.IDX[k]]
                rev = (np.abs(x[:-1]) >= 8) & (np.abs(x[1:]) >= 8) & (x[:-1] * x[1:] < 0)
                d[f"rev_{k}"] = rev.mean()
                d[f"abs8_{k}_24_27"] = (np.abs(x[(age >= 24) & (age <= 27)]) >= 8).mean()
            # persistence of changes (each step demeaned across players)
            r1, r2 = [], []
            for i in TI:
                x = D[:, :, i]
                x = x - x.mean(axis=1, keepdims=True)
                r1.append(np.corrcoef(x[:-1].ravel(), x[1:].ravel())[0, 1])
                r2.append(np.corrcoef(x[:-2].ravel(), x[2:].ravel())[0, 1])
            d["rho1"], d["rho2"] = np.mean(r1), np.mean(r2)
            # young
            d["young_dOVR6_mean"] = np.mean(O[6, young] - O[0, young])
            d["young_dOVR6_sd"] = np.std(O[6, young] - O[0, young])
            pk = O[1:, :].max(0)
            d["young_p65"] = np.mean(pk[young] >= 65)
            d["young_p70"] = np.mean(pk[young] >= 70)
            t14 = P.top14.to_numpy()
            d["top14_fail"] = np.mean(pk[t14] < O[0, t14] + 3)
            # veterans
            for k in ["ft", "tp", "oiq", "dnk", "fg", "spd"]:
                d[f"vet6_{k}"] = np.mean(path[6, vet, M.IDX[k]] - path[0, vet, M.IDX[k]])
            good = vet & (R0[:, M.IDX["ft"]] >= 75)
            d["vet_ft_keep75"] = np.mean(path[4, good, M.IDX["ft"]] >= 75)
            d["vet_ovr6"] = np.mean(O[6, vet] - O[0, vet])
            reps.append(path[6][vet][:, TI])
            rows.append(d)
            # per-age sd and mean (for smoothness)
            for a in range(20, 39):
                msk = age == a
                if msk.sum() > 200:
                    for i, k in enumerate(M.KEYS):
                        ages_rows.append({"model": name, "rep": rep, "age": a, "key": k,
                                          "sd": D[..., i][msk].std(), "mean": D[..., i][msk].mean()})
        V = np.stack(reps)  # (REPS, nvet, 10)
        vet_paths[name] = V.std(axis=0).mean(axis=0)  # sd across seeds per player, averaged over vets
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g7/fixed_players.csv"), index=False)
    A = pd.DataFrame(ages_rows).groupby(["model", "age", "key"])[["sd", "mean"]].mean().reset_index()
    A.to_csv(os.path.join(ROOT, "results/g7/fixed_players_by_age.csv"), index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 60)
    S = T.groupby("model").mean(numeric_only=True).drop(columns="rep").T
    print(S.round(3).to_string())
    print("\nveteran technical spread across seeds after 6 years (sd, per rating):")
    print(pd.DataFrame(vet_paths, index=TECH).round(2).to_string())
    # A2: largest adjacent-age sd ratio per rating
    print("\nlargest adjacent-age sd ratio over 20-38 (max of r and 1/r):")
    out = {}
    for name, g in A.groupby("model"):
        w = g.pivot(index="age", columns="key", values="sd")
        r = (w / w.shift(1)).iloc[1:]
        out[name] = np.maximum(r, 1 / r).max().round(2)
    print(pd.DataFrame(out).to_string())


if __name__ == "__main__":
    main()
