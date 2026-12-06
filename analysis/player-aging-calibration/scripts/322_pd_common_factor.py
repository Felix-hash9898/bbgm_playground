"""PD study 23: is there a within-player common development factor? Calibrated on worlds with known truth.

Lasting (co)variance of skill-stat changes: slope in h (h = 1..5) of Cov(dz_a(h), dz_b(h)) over same-player pairs
(>= 800 min at both ends; season-specific noise and same-season context sit in the intercept).  z = season mean
removed, pooled sd.  Lasting correlation = slope_ab / sqrt(slope_aa * slope_bb).
Truth at the rating level: OLD shares one shock across all ratings (rating-change correlation ~ .87), PD1/PD1k0 are
independent (~ .05).  The box-level mean pairwise lasting correlation in those worlds calibrates how a rating-level
common factor shows up at box level, so the real value can be read on the rating scale (linear interpolation).
Stats (sign so that higher = better): ft_pct, tp_pct, ast36, -tov_r, stl36, blk36, trb36, ftr.
Output: results/pd_restart/common_factor.csv
"""
import itertools
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = ["ft_pct", "ast36", "ntov", "stl36", "blk36", "trb36", "ftr"]   # tp_pct dropped: lasting slope ~ 0 at young ages
rng = np.random.default_rng(3)


def rates(d):
    d = d.copy()
    m = d["min"].clip(lower=1)
    d["ft_pct"] = np.where(d.fta >= 60, d.ft / d.fta.clip(lower=1), np.nan)
    d["tp_pct"] = np.where(d.tpa >= 80, d.tp / d.tpa.clip(lower=1), np.nan)
    d["ast36"] = d.ast / m * 36
    d["ntov"] = -d.tov / (d.fga + .44 * d.fta + d.tov).clip(lower=1)
    d["stl36"] = d.stl / m * 36
    d["blk36"] = d.blk / m * 36
    d["trb36"] = (d.orb + d.drb) / m * 36
    d["ftr"] = d.fta / d.fga.clip(lower=1)
    return d


def worlds():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = rates(r[r.season >= 1985])
    r["key"] = r.slug
    W = {"real": r}
    s = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDU.parquet"))
    for arm in ["OLD", "PD1", "PD1k0", "PD2", "PD3", "PD3m", "PD4"]:
        x = rates(s[s.arm == arm])
        x["key"] = x.league + "/" + x.pid.astype(str)
        x["season"] = x.season + x.league.map({l: i * 1000 for i, l in enumerate(sorted(x.league.unique()))})
        W[arm] = x
    return W


def lasting(d, lo, hi, keys=None):
    reg = d["min"] >= 800
    for c in S:
        mu = d[reg].groupby("season")[c].mean()
        d["z_" + c] = (d[c] - d.season.map(mu)) / d.loc[reg, c].std()
    a = d[reg].set_index(["key", "season"])[["z_" + c for c in S] + ["age"]]
    if keys is not None:
        a = a[a.index.get_level_values(0).isin(keys)]
    C = {h: None for h in range(1, 6)}
    for h in range(1, 6):
        b = a.copy()
        b.index = pd.MultiIndex.from_arrays([b.index.get_level_values(0), b.index.get_level_values(1) - h])
        j = a.join(b, rsuffix="_h", how="inner")
        j = j[j.age.between(lo, hi)]
        D = pd.DataFrame({c: j[f"z_{c}_h"] - j[f"z_{c}"] for c in S})
        D = D - D.groupby(j.age.to_numpy()).transform("mean")
        C[h] = D.cov(min_periods=100)
    hs = np.arange(1, 6)
    slope = pd.DataFrame(index=S, columns=S, dtype=float)
    for x, y in itertools.product(S, S):
        v = np.array([C[h].loc[x, y] for h in hs])
        slope.loc[x, y] = np.polyfit(hs, v, 1)[0]
    M = slope.to_numpy(float)
    sd = np.sqrt(np.clip(np.diag(M), 1e-6, None))
    R = M / np.outer(sd, sd)
    iu = np.triu_indices(len(S), 1)
    # robust aggregate: ratio of sums (a pair with a tiny variance slope cannot blow it up)
    agg = float(np.sum(M[iu]) / np.sum(np.outer(sd, sd)[iu]))
    return agg, pd.DataFrame(R, index=S, columns=S)


def main():
    W = worlds()
    rows = []
    mats = {}
    for band, lo, hi in [("young", 19, 24), ("prime", 25, 29), ("vet", 30, 40)]:
        for w, d in W.items():
            m, R = lasting(d.copy(), lo, hi)
            keys = d.key.unique()
            bs = []
            for _ in range(40):
                mb, _ = lasting(d.copy(), lo, hi, keys=rng.choice(keys, len(keys) // 2, replace=False))
                bs.append(mb)
            rows.append({"band": band, "world": w, "mean_pair_lasting_corr": m, "se_half_sample": np.std(bs) / np.sqrt(2)})
            mats[(band, w)] = R
            print(band, w, round(m, 3), flush=True)
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/pd_restart/common_factor.csv"), index=False)
    # read real on the rating scale: OLD rating corr ~ .87 (measured in score_development corr_skill_skill), PD1 ~ .05
    dev = pd.read_csv(os.path.join(ROOT, "results/pd_restart/run_PDZ/score_development.csv"))
    print(T.round(3).to_string(index=False))
    for band in ["young", "prime", "vet"]:
        t = T[T.band == band].set_index("world").mean_pair_lasting_corr
        b2 = {"young": "<=23", "prime": "24-27", "vet": "32+"}[band]
        ro = float(dev[(dev.arm == "OLD") & (dev.band == b2)].corr_skill_skill.iloc[0])
        rp = float(dev[(dev.arm == "PD1") & (dev.band == b2)].corr_skill_skill.iloc[0])
        slope = (t["OLD"] - t["PD1"]) / (ro - rp)
        print(f"{band}: box lasting corr real {t['real']:.3f}, PD1 {t['PD1']:.3f}, OLD {t['OLD']:.3f}; rating-scale reading of"
              f" real = {rp + (t['real'] - t['PD1']) / slope:.3f} (PD1 truth {rp:.2f}, OLD truth {ro:.2f})")
    for band in ["young", "vet"]:
        print(band, "real lasting corr matrix"); print(mats[(band, "real")].round(2).to_string())


if __name__ == "__main__":
    main()
