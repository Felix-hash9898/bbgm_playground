"""Growth round 7, study 2: which skills develop together? Permanent co-movement of box channels, real NBA vs sims.

For channels x, y and horizon h = 1..4 (same player, regulars at both ends, league-season means removed):
  Cov(x_{t+h} - x_t, y_{t+h} - y_t) = 2 C_T + h C_P     (C_T: transitory, e.g. a one-year role or health shock;
                                                          C_P: permanent change per year, the development part)
C_P is the least-squares slope over h; the permanent correlation is C_P(x,y) / sqrt(C_P(x,x) C_P(y,y)).
Sampling noise is independent across seasons, so it sits in the intercept and drops out of the slope.
A positive permanent correlation of rim, mid-range and three-point volumes means scoring load develops as one
factor; near zero means the zones develop separately.  Bootstrap over players (100 draws) for the key pairs.
Output: results/g7/skill_comovement.csv
"""
import os
import importlib.util
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("m701", os.path.join(ROOT, "scripts/701_g7_change_persistence.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
CH = ["rim36", "mid36", "three36", "fta36", "ast36", "tov36", "orb36", "drb36", "stl36", "blk36", "ft_pct", "plays36", "bpm"]
RAW = {"rim36": "fgaAtRim", "mid36": "fgaMidRange", "three36": "tpa", "fta36": "fta", "ast36": "ast",
       "tov36": "tov", "orb36": "orb", "drb36": "drb", "stl36": "stl", "blk36": "blk", "plays36": "plays"}
BANDS = [("<=27", 0, 27), ("28+", 28, 50)]
MINF = 1000


def wide(d):
    d = d[d.mp82 >= MINF].copy()
    d["plays"] = d.fga + .44 * d.fta + d.tov
    out = d[["grp", "key", "season", "age", "era"]].copy()
    out["bpm"] = d.bpm - d.groupby("era").bpm.transform("mean")
    for c, raw in RAW.items():
        if raw not in d or d[raw].isna().all():
            out[c] = np.nan
            continue
        lg = d.groupby("era")[[raw, "min"]].transform("sum")
        out[c] = 36 * d[raw] / d["min"] - 36 * lg[raw] / lg["min"]
    ok = d.fta >= 100
    lg = d.groupby("era")[["ft", "fta"]].transform("sum")
    out["ft_pct"] = np.where(ok, d.ft / d.fta.clip(lower=1) - lg.ft / lg.fta, np.nan)
    return out


def changes(w):
    rows = []
    for h in range(1, 5):
        b = w[["key", "season"] + CH].copy()
        b["season"] -= h
        j = w.merge(b, on=["key", "season"], suffixes=("", "_h"))
        D = pd.DataFrame({c: j[c + "_h"] - j[c] for c in CH})
        D["h"], D["key"], D["age"] = h, j.key.to_numpy(), j.age.to_numpy() + 1  # age of the first growth step
        rows.append(D)
    return pd.concat(rows, ignore_index=True)


def perm_cov(D):
    covs = {h: g[CH].cov(min_periods=40) for h, g in D.groupby("h")}
    hs = np.array(sorted(covs))
    stack = np.stack([covs[h].to_numpy() for h in hs])  # h x c x c
    X = np.column_stack([np.ones(len(hs)), hs])
    coef = np.linalg.lstsq(X, stack.reshape(len(hs), -1), rcond=None)[0]
    return pd.DataFrame(coef[1].reshape(len(CH), len(CH)), index=CH, columns=CH)


def corr_from(C):
    s = np.sqrt(np.clip(np.diag(C.to_numpy()), 1e-12, None))
    return C / np.outer(s, s)


def main():
    real = m.real_panel()
    real = real[real.season >= 1997]
    sim, hist = m.sim_panel(), m.sim_panel("historical_player_years.parquet", "_h")
    rows, store = [], {}
    rng = np.random.default_rng(11)
    pairs = [("rim36", "mid36"), ("rim36", "three36"), ("mid36", "three36"), ("rim36", "fta36"), ("three36", "fta36"),
             ("ast36", "tov36"), ("ast36", "three36"), ("ast36", "rim36"), ("orb36", "drb36"), ("blk36", "orb36"),
             ("ft_pct", "three36"), ("ft_pct", "mid36"), ("stl36", "ast36")]
    for src in (real, sim, hist):
        w = wide(src)
        for grp, g in w.groupby("grp"):
            D = changes(g)
            for name, lo, hi in BANDS:
                x = D[D.age.between(lo, hi)]
                C = perm_cov(x)
                R = corr_from(C)
                store[(grp, name)] = R
                keys = x.key.unique()
                boot = []
                for _ in range(100):
                    pick = pd.Series(rng.choice(keys, len(keys)))
                    xb = x.set_index("key").loc[pick].reset_index()
                    boot.append(corr_from(perm_cov(xb)))
                for a, b in pairs:
                    rows.append({"grp": grp, "band": name, "pair": f"{a}~{b}", "perm_corr": R.loc[a, b],
                                 "se": np.std([B.loc[a, b] for B in boot]), "n": len(x[x.h == 3])})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g7/skill_comovement" + os.environ.get("G7_SUFFIX", "_native" if os.environ.get("G7_NATIVE") else "") + ".csv"), index=False)
    pd.set_option("display.width", 250)
    T["v"] = T.perm_corr.round(2).astype(str) + " (" + T.se.round(2).astype(str) + ")"
    print(T.pivot_table(index=["pair"], columns=["band", "grp"], values="v", aggfunc="first").to_string())
    for key in [("NBA", "<=27"), ("PD9U", "<=27")]:
        print("\npermanent correlation matrix", key)
        print(store[key].round(2).to_string())


if __name__ == "__main__":
    main()
