"""Growth round 6, study 74: individual-level vs group-shift effect of creation ratings on usage (reconciles §16/§25).

EVIDENCE §16/§20/§25 measured the GameSim Jacobian by shifting ALL young players (142) by the same amount; usage is
allocated relative to team-mates, so a group shift understates what one player's own rating change does.  Here,
in the native PD9 / PD9U leagues, same-player one-season changes (regular >= 1000 min both seasons, age <= 25,
same team both seasons): regress dz_use36 (z within cell-season) on the player's own rating changes
(r0[t+1] - r0[t]: ins, dnk, fg, tp, drb, oiq, spd, hgt) and on the minutes-weighted mean change of his team-mates.
Output: results/g6/individual_jacobian.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = ["ins", "dnk", "fg", "tp", "drb", "oiq", "spd", "hgt"]
rng = np.random.default_rng(74)


def main():
    P = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    P = P[P.arm.isin(["PD9", "PD9U", "PD8"])].copy()
    m = P["min"].clip(lower=1)
    P["use36"] = (P.fga + .44 * P.fta + P.tov) / m * 36
    P["cell"] = P.arm + P.start.astype(str) + P.seed.astype(str)
    reg = P["min"] >= 1000
    g = P[reg].groupby(["cell", "season"]).use36.agg(["mean", "std"])
    P = P.join(g, on=["cell", "season"])
    P["zu"] = (P.use36 - P["mean"]) / P["std"]
    P = P.sort_values(["cell", "pid", "season"])
    nx = P.groupby(["cell", "pid"]).shift(-1)
    ok = (nx.season == P.season + 1) & (P["min"] >= 1000) & (nx["min"] >= 1000) & (nx.tid == P.tid)
    D = pd.DataFrame({"cell": P.cell, "tid": P.tid, "season": P.season, "age": P.age, "min": P["min"],
                      "dzu": nx.zu - P.zu, **{"d" + r: nx["r0_" + r] - P["r0_" + r] for r in R}})[ok]
    # team-mates' minutes-weighted mean rating change (all team-mates with a next-season row on the same team)
    allc = pd.DataFrame({"cell": P.cell, "tid": P.tid, "season": P.season, "pid": P.pid, "min": P["min"],
                         **{"d" + r: nx["r0_" + r] - P["r0_" + r] for r in R}})[(nx.season == P.season + 1) & (nx.tid == P.tid)]
    for r in R:
        allc["w" + r] = allc["d" + r] * allc["min"]
    tot = allc.groupby(["cell", "tid", "season"])[["min"] + ["w" + r for r in R]].sum()
    D = D.join(tot, on=["cell", "tid", "season"], rsuffix="_team")
    for r in R:
        D["tm" + r] = (D["w" + r] - D["d" + r] * D["min"]) / (D["min_team"] - D["min"]).clip(lower=1)
    D = D[D.age <= 25].dropna()
    X = np.column_stack([np.ones(len(D))] + [D["d" + r] for r in R] + [D["tm" + r] for r in R])
    y = D.dzu.to_numpy()
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    cells = D.cell.unique()
    bs = []
    for _ in range(100):
        cc = rng.choice(cells, len(cells), replace=True)
        B = pd.concat([D[D.cell == c_] for c_ in cc])
        XB = np.column_stack([np.ones(len(B))] + [B["d" + r] for r in R] + [B["tm" + r] for r in R])
        bs.append(np.linalg.lstsq(XB, B.dzu.to_numpy(), rcond=None)[0])
    se = np.std(bs, axis=0)
    names = ["const"] + ["own_" + r for r in R] + ["mates_" + r for r in R]
    T = pd.DataFrame({"term": names, "b": b, "se": se})
    T.to_csv(os.path.join(ROOT, "results/g6/individual_jacobian.csv"), index=False)
    print("n", len(D)); print(T.round(4).to_string(index=False))
    print("group-shift Jacobian (EVIDENCE §20, young, z/pt): ins +.024, oiq -.020; dnk/fg/drb not on usage")


if __name__ == "__main__":
    main()
