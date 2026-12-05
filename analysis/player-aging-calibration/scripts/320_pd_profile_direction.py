"""PD study 21: does a player's current ability profile steer the direction of his future development?

Multivariate 2SLS on player triples (t-1, t, t+h), >= 800 min in all three:
  y_j  = z_j[t+h] - z_j[t]                       (future change of skill stat j)
  X    = profile levels z_p[t] (p in PROFILE), instrumented by z_p[t-1] (season noise at t-1 is independent of
         the change), height z exogenous, age dummies partialled out.
z: season mean removed, one pooled sd per world (study 19: per-season sd fakes reversion).
Worlds: real NBA (2000+), OLD, PD1, PD1k0 (league panels).  In the simulated worlds the rating-level cross effects
are zero by construction (PD1/PD1k0: independent shocks; OLD: one common shock, no level dependence), so their
box-level coefficients are the null produced by GameSim mapping + selection.  Evidence of a real cross-skill
development effect = real coefficient outside the simulated nulls.
Bands: young (age at t <= 24) and veterans (age at t >= 29).  Bootstrap by player.
Output: results/pd_restart/profile_direction.csv
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Focused models: profile variables chosen on basketball grounds (independent of this data), outcomes they may steer.
MODELS = {
    "touch":    (["ft_pct", "tp_pct", "tpar"], ["tp_pct", "tpar", "ft_pct", "ts"]),          # shooting touch transfer
    "creation": (["ast36", "tov_r", "use36", "ftr"], ["ast36", "tov_r", "use36", "ftr", "ts", "bpm"]),  # on-ball skills
    "size":     (["blk36", "trb36", "tpar", "ast36"], ["tpar", "ast36", "blk36", "trb36", "ftr", "bpm"]),  # big vs perimeter
    "defense":  (["stl36", "blk36", "trb36"], ["stl36", "blk36", "trb36", "bpm"]),
}
PROFILE, OUTCOME = None, None
MIN = int(os.environ.get("PD_MIN", "500"))
H = int(os.environ.get("PD_H", "2"))
rng = np.random.default_rng(11)


def rates(d):
    d = d.copy()
    m = d["min"].clip(lower=1)
    d["ft_pct"] = np.where(d.fta >= 60, d.ft / d.fta.clip(lower=1), np.nan)
    d["tp_pct"] = np.where(d.tpa >= 60, d.tp / d.tpa.clip(lower=1), np.nan)
    d["tpar"] = d.tpa / d.fga.clip(lower=1)
    d["ftr"] = d.fta / d.fga.clip(lower=1)
    d["ast36"] = d.ast / m * 36
    d["tov_r"] = d.tov / (d.fga + .44 * d.fta + d.tov).clip(lower=1)
    d["stl36"] = d.stl / m * 36
    d["blk36"] = d.blk / m * 36
    d["trb36"] = (d.orb + d.drb) / m * 36
    d["use36"] = (d.fga + .44 * d.fta + d.tov) / m * 36
    d["ts"] = d.pts / (2 * (d.fga + .44 * d.fta)).clip(lower=1)
    return d


def worlds():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = rates(r[r.season >= int(os.environ.get("PD_REAL_FROM", "1999"))])
    r["key"] = r.slug
    r["hgt_x"] = r.height
    W = {"real": r}
    s = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDZ.parquet"))
    for arm in ["OLD", "PD1", "PD1k0"]:
        x = rates(s[s.arm == arm])
        x["key"] = x.league + "/" + x.pid.astype(str)
        x["season"] = x.season + x.league.map({l: i * 1000 for i, l in enumerate(sorted(x.league.unique()))})
        x["hgt_x"] = x.r_hgt
        W[arm] = x
    return W


ALLC = ["ft_pct", "tp_pct", "tpar", "ftr", "ast36", "tov_r", "stl36", "blk36", "trb36", "use36", "bpm", "ts"]


def prep(d):
    reg = d["min"] >= MIN
    cols = ALLC + ["hgt_x"]
    for c in cols:
        mu = d[reg].groupby("season")[c].mean()
        d["z_" + c] = (d[c] - d.season.map(mu)) / d.loc[reg, c].std()
    zc = ["z_" + c for c in cols]
    a = d[reg].set_index(["key", "season"])[zc + ["age"]]
    fut = a[zc].copy()
    fut.index = pd.MultiIndex.from_arrays([fut.index.get_level_values(0), fut.index.get_level_values(1) - H])
    prv = a[zc].copy()
    prv.index = pd.MultiIndex.from_arrays([prv.index.get_level_values(0), prv.index.get_level_values(1) + 1])
    T = a.join(fut, rsuffix="_f", how="inner").join(prv, rsuffix="_p", how="inner").reset_index()
    return T


def demean(v, age):
    return v - pd.DataFrame(v).groupby(age).transform("mean").to_numpy()


def tsls(T, ix):
    g = T.iloc[ix]
    age = g.age.to_numpy()
    X = demean(g[[f"z_{p}" for p in PROFILE] + ["z_hgt_x"]].to_numpy(float), age)
    Z = demean(g[[f"z_{p}_p" for p in PROFILE] + ["z_hgt_x"]].to_numpy(float), age)
    Y = demean(np.column_stack([g[f"z_{j}_f"] - g[f"z_{j}"] for j in OUTCOME]), age)
    # 2SLS: B = (Z'X)^-1 Z'Y  (exactly identified)
    return np.linalg.solve(Z.T @ X, Z.T @ Y)          # rows: PROFILE + hgt, cols: OUTCOME


def run(T, nb=150):
    T = T.dropna(subset=[f"z_{c}{s}" for c in PROFILE + ["hgt_x"] for s in ["", "_p"]] +
                 [f"z_{j}_f" for j in OUTCOME] + [f"z_{j}" for j in OUTCOME]).reset_index(drop=True)
    B = tsls(T, np.arange(len(T)))
    keys = T.key.to_numpy()
    pos = pd.Series(np.arange(len(T))).groupby(keys).apply(np.array).to_dict()
    uk = np.array(list(pos))
    bs = []
    for _ in range(nb):
        ix = np.concatenate([pos[u] for u in rng.choice(uk, len(uk))])
        try:
            bs.append(tsls(T, ix))
        except np.linalg.LinAlgError:
            pass
    return B, np.std(bs, axis=0), len(T)


def main():
    global PROFILE, OUTCOME
    W = worlds()
    Ts = {w: prep(d) for w, d in W.items()}
    rows = []
    for model, (prof, outc) in MODELS.items():
        PROFILE, OUTCOME = prof, outc
        for w, T in Ts.items():
            for band, lo, hi in [("young", 0, 24), ("vet", 29, 45)]:
                t = T[T.age.between(lo, hi)]
                B, S, n = run(t)
                for i, p in enumerate(PROFILE + ["hgt"]):
                    for j, o in enumerate(OUTCOME):
                        rows.append({"model": model, "world": w, "band": band, "profile": p, "outcome": o,
                                     "b": B[i, j], "se": S[i, j], "n": n})
                print(model, w, band, "n", n, flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(os.path.join(ROOT, f"results/pd_restart/profile_direction_h{H}_m{MIN}.csv"), index=False)
    # flag: real outside the simulated nulls by > 2 combined se
    P = R.pivot_table(index=["model", "band", "profile", "outcome"], columns="world", values=["b", "se"])
    out = []
    for idx, r in P.iterrows():
        nulls = [r[("b", a)] for a in ["OLD", "PD1", "PD1k0"]]
        se_n = max(r[("se", a)] for a in ["OLD", "PD1", "PD1k0"])
        lo, hi = min(nulls), max(nulls)
        gap = r[("b", "real")] - (hi if r[("b", "real")] > hi else lo if r[("b", "real")] < lo else r[("b", "real")])
        z = gap / np.hypot(r[("se", "real")], se_n)
        out.append((*idx, round(r[("b", "real")], 3), round(r[("se", "real")], 3), round(lo, 3), round(hi, 3), round(z, 1)))
    O = pd.DataFrame(out, columns=["model", "band", "profile", "outcome", "real", "se_real", "null_lo", "null_hi", "z_outside"])
    O.to_csv(os.path.join(ROOT, f"results/pd_restart/profile_direction_flags_h{H}_m{MIN}.csv"), index=False)
    pd.set_option("display.width", 200)
    pd.set_option("display.max_rows", 300)
    print(O[O.z_outside.abs() >= 2].sort_values(["band", "model", "z_outside"]).to_string(index=False))


if __name__ == "__main__":
    main()
