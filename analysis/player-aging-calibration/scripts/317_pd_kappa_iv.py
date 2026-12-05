"""PD restart, study 12: independent checks of the kappa reversion and of individual learning differences.

A. Reversion (kappa).  §7 inferred kappa from cross-sectional spreads that stay flat with age and from a catch-up
   regression; both are open to survivor selection and to noise-driven regression to the mean.  Here:
     2SLS on player triples (t-1, t, t+1, all >= 800 min):   d = z[t+1] - z[t]  on  z[t],  instrument z[t-1]
     (season noise at t-1 is independent of the change), age dummies partialled out, z = league-season standardised.
     kappa_hat = -coef.  Bootstrap by player.
   The estimator is first run on the simulated arms where the truth is known: OLD (no reversion), PD1 (kappa .02 on
   technical ratings), both on the box stat and on the rating itself.  Only if it separates OLD from PD1 there is its
   real-NBA value informative.
B. Individual learning differences.  Var(z[t+h] - z[t]) for h = 1..5 among players >= 800 min at both ends:
     = 2 noise + V_true(h).  Increments V(h) - V(1): linear in h for independent yearly changes, concave with
     reversion, convex with persistent individual learning rates (breakouts / failures that continue).
   Same selection rule in every world.  Ratings truth shown for the simulated arms.
Output: results/pd_restart/kappa_iv.csv, horizon_var.csv
"""
import importlib.util
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("a308", os.path.join(ROOT, "scripts/308_pd_age_curve_attrib.py"))
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

STAT_RATING = {"ft_pct": "r_ft", "tp_pct": "r_tp", "ast36": "r_pss", "stl36": "r_diq", "blk36": "r_jmp", "trb36": "r_reb",
               "tov_r": "r_drb", "bpm": "ovr", "ts": "r_oiq"}
RATINGS = ["ovr", "r_ft", "r_tp", "r_pss", "r_diq", "r_reb", "r_drb", "r_oiq", "r_ins", "r_dnk", "r_fg", "r_spd", "r_jmp", "r_stre"]
STATS = list(STAT_RATING)
BANDS = [(0, 24, "<=24"), (25, 29, "25-29"), (30, 45, "30+")]
rng = np.random.default_rng(5)


def worlds():
    real = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    real = A.add_rates(real[real.season >= 1998])
    real["key"] = real.slug
    out = {"real": real}
    s = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDX.parquet"))
    for arm in ["OLD", "PD1"]:
        x = A.add_rates(s[s.arm == arm])
        x["key"] = x.league + "/" + x.pid.astype(str)
        x["season"] = x.season + x.league.map({l: i * 1000 for i, l in enumerate(sorted(x.league.unique()))})
        out[arm] = x
    return out


def standardise(d, cols):
    d = d.copy()
    reg = d["min"] >= 800
    for c in cols:
        st = d[reg].groupby("season")[c].agg(["mean", "std"])
        d["z_" + c] = (d[c] - d.season.map(st["mean"])) / d.season.map(st["std"])
    return d


def lagged(d, cols, h):
    a = d[d["min"] >= 800].set_index(["key", "season"])[cols + ["age"]]
    b = a.copy()
    b.index = pd.MultiIndex.from_arrays([b.index.get_level_values(0), b.index.get_level_values(1) - h])
    return a.join(b, rsuffix=f"_{h}", how="inner")


def tsls(T, c, n_boot=200):
    x = T[[f"z_{c}", f"z_{c}_m1", f"z_{c}_1", "age", "key"]].dropna()
    if len(x) < 150:
        return np.nan, np.nan, len(x)
    dd = x[f"z_{c}_1"] - x[f"z_{c}"]

    def est(ix):
        g = x.iloc[ix]
        a = g.age.to_numpy()
        res = {}
        for name, v in [("d", dd.iloc[ix].to_numpy()), ("lev", g[f"z_{c}"].to_numpy()), ("ins", g[f"z_{c}_m1"].to_numpy())]:
            m = pd.Series(v).groupby(a).transform("mean").to_numpy()
            res[name] = v - m
        return -np.sum(res["d"] * res["ins"]) / np.sum(res["lev"] * res["ins"])

    k = est(np.arange(len(x)))
    keys = x.key.to_numpy()
    uk = np.unique(keys)
    pos = pd.Series(np.arange(len(x))).groupby(keys).apply(np.array).to_dict()
    bs = []
    for _ in range(n_boot):
        ix = np.concatenate([pos[u] for u in rng.choice(uk, len(uk))])
        bs.append(est(ix))
    return k, np.std(bs), len(x)


def part_a(W):
    rows = []
    for w, d in W.items():
        cols = STATS + (RATINGS if w != "real" else [])
        d = standardise(d, [c for c in cols if c in d])
        zc = [f"z_{c}" for c in cols if f"z_{c}" in d]
        a = d[d["min"] >= 800].set_index(["key", "season"])[zc + ["age"]]
        nxt = a.copy()
        nxt.index = pd.MultiIndex.from_arrays([nxt.index.get_level_values(0), nxt.index.get_level_values(1) - 1])
        prv = a.copy()
        prv.index = pd.MultiIndex.from_arrays([prv.index.get_level_values(0), prv.index.get_level_values(1) + 1])
        T = a.join(nxt[zc], rsuffix="_1", how="inner").join(prv[zc], rsuffix="_m1", how="inner").reset_index()
        for lo, hi, lab in BANDS + [(0, 45, "all")]:
            t = T[T.age.between(lo, hi)]
            for c in cols:
                if f"z_{c}" not in t:
                    continue
                k, se, n = tsls(t, c)
                rows.append({"world": w, "band": lab, "var": c, "is_rating": c in RATINGS and w != "real",
                             "kappa_hat": k, "se": se, "n": n})
    R = pd.DataFrame(rows)
    R.to_csv(os.path.join(ROOT, "results/pd_restart/kappa_iv.csv"), index=False)
    print("== A. 2SLS reversion kappa_hat (per year; OLD truth 0, PD1 truth .02 on technical ratings, 0 physical)")
    for flag, title in [(False, "box stats"), (True, "simulated ratings themselves")]:
        x = R[R.is_rating == flag]
        x = x.assign(cell=x.kappa_hat.round(3).astype(str) + " ±" + x.se.round(3).astype(str))
        print("--", title)
        print(x.pivot_table(index=["var", "band"], columns="world", values="cell", aggfunc="first").to_string())


def part_b(W):
    rows = []
    for w, d in W.items():
        cols = STATS + (RATINGS if w != "real" else [])
        d = standardise(d, [c for c in cols if c in d])
        zc = [f"z_{c}" for c in cols if f"z_{c}" in d]
        for h in range(1, 6):
            T = lagged(d, zc, h).reset_index()
            for lo, hi, lab in BANDS:
                t = T[T.age.between(lo, hi)]
                for c in zc:
                    dd = (t[f"{c}_{h}"] - t[c]).dropna()
                    dd = dd - dd.groupby(t.loc[dd.index, "age"]).transform("mean")
                    rows.append({"world": w, "band": lab, "var": c[2:], "h": h, "v": dd.var(), "n": len(dd)})
    H = pd.DataFrame(rows)
    H.to_csv(os.path.join(ROOT, "results/pd_restart/horizon_var.csv"), index=False)
    v1 = H[H.h == 1].set_index(["world", "band", "var"]).v
    H["inc"] = H.v - v1.reindex(pd.MultiIndex.from_frame(H[["world", "band", "var"]])).to_numpy()
    H["inc_per_step"] = H.inc / (H.h - 1).replace(0, np.nan)
    print("== B. V(h)-V(1) per extra year (flat = independent yearly changes; falling = reversion; rising = persistent"
          " individual learning rates)")
    x = H[H.h >= 2]
    print(x.pivot_table(index=["var", "band"], columns=["world", "h"], values="inc_per_step").round(3).to_string())


if __name__ == "__main__":
    pd.set_option("display.width", 300)
    pd.set_option("display.max_rows", 400)
    pd.set_option("display.max_columns", 40)
    W = worlds()
    part_a(W)
    part_b(W)
