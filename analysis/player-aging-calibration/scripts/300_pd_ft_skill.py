"""PD restart, study 1: shooting-skill development measured from NBA free-throw percentage.

Why FT%: a free throw is the same uncontested shot from the same spot for everyone, so FT% is the cleanest real
measure of one shooting skill. Its sampling noise is known exactly (binomial), so the true change of skill can be
separated from noise without any fitted rating. In GameSim, FT% = .6 * ft / 100 + .45 (doFt, ftAccuracyFactor 1),
so 1 ft rating point = .6 percentage points of FT% and true FT% changes convert directly into ft rating points.

Estimates, NBA 1980-2025, player-seasons with FTA >= 40, separately on the fit and test player splits:
  1. mean true change by age (consecutive seasons);
  2. true sd of one-year change: var(observed change) - mean binomial noise variance;
  3. growth of true change variance with horizon h = 1..6 (fit a + b h + c h^2 by age-at-start band):
     a ~ season-specific (non-lasting) part, b ~ random-walk part, c ~ persistent individual development-rate
     differences;
  4. lag-1 autocovariance of true one-year changes (noise in the shared middle season removed);
  5. level dependence: change regressed on the previous-season level (independent noise), reliability-corrected.
Also the old Playground system's ft change by age (scripts/bbgm_dev.py playground formula), in rating points.
Output: results/pd_restart/ft_skill.csv, ft_horizon.csv, ft_old_system.csv
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bbgm_dev  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results/pd_restart")
PT = .006  # FT% per ft rating point in GameSim
MIN_FTA = 40
BANDS = [(19, 21), (22, 23), (24, 25), (26, 27), (28, 29), (30, 31), (32, 33), (34, 40)]


def load():
    d = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    d = d[(d.season >= 1980) & (d.fta >= MIN_FTA)][["slug", "season", "age", "ft", "fta", "split"]].copy()
    d["p"] = d.ft / d.fta
    # noise variance of an observed rate: p(1-p)/n with the player's career rate (less noisy than the season rate)
    car = d.groupby("slug").apply(lambda x: x.ft.sum() / x.fta.sum(), include_groups=False).rename("pc")
    d = d.join(car, on="slug")
    d["nv"] = d.pc * (1 - d.pc) / d.fta
    return d


def pairs(d, h):
    a = d.set_index(["slug", "season"])
    b = d.assign(season=d.season - h).set_index(["slug", "season"])
    j = a.join(b, rsuffix="2", how="inner").reset_index()
    j["dp"] = j.p2 - j.p
    j["nvp"] = j.nv + j.nv2
    return j


def band_of(age):
    for lo, hi in BANDS:
        if lo <= age <= hi:
            return f"{lo}-{hi}"
    return None


def one_year(d, split):
    j = pairs(d, 1)
    j["band"] = (j.age + 1).map(band_of)   # develop age = age in the new season
    trip = pairs(d, 1).merge(pairs(d, 1)[["slug", "season", "dp"]].assign(season=lambda x: x.season - 1),
                             on=["slug", "season"], suffixes=("", "_next"))
    trip["band"] = (trip.age + 1).map(band_of)
    prev = j.merge(d[["slug", "season", "p", "nv"]].assign(season=lambda x: x.season + 1), on=["slug", "season"],
                   suffixes=("", "_prev"))
    prev["band"] = (prev.age + 1).map(band_of)
    rows = []
    for b, x in j.groupby("band"):
        w = 1 / x.nvp
        mean = float(np.average(x.dp, weights=w))
        var_obs = float(np.average((x.dp - mean) ** 2, weights=w))
        var_noise = float(np.average(x.nvp, weights=w))
        tv = var_obs - var_noise
        t = trip[trip.band == b]
        ac = np.nan
        if len(t) > 100:
            # cov(d1, d2) observed = cov_true - noise var of the middle season (nv2 of the first pair)
            ac = float(np.cov(t.dp, t.dp_next)[0, 1] + t.nv2.mean())
        pv = prev[prev.band == b]
        slope = np.nan
        if len(pv) > 100:
            # change (t -> t+1) on level at t-1: independent noise; attenuation by reliability of the t-1 level
            c = np.cov(pv.p_prev, pv.dp)
            rel = 1 - pv.nv_prev.mean() / c[0, 0]
            slope = float(c[0, 1] / c[0, 0] / rel)
        rows.append({"split": split, "band": b, "n": len(x), "mean_pct": 100 * mean,
                     "mean_ft_pts": mean / PT, "sd_obs_pct": 100 * np.sqrt(var_obs),
                     "sd_noise_pct": 100 * np.sqrt(var_noise),
                     "sd_true_pct": 100 * np.sqrt(max(tv, 0)), "sd_true_ft_pts": np.sqrt(max(tv, 0)) / PT,
                     "lag1_autocorr_true": ac / tv if tv > 0 else np.nan,
                     "level_slope": slope})
    return rows


def horizons(d, split):
    rows = []
    for h in range(1, 7):
        j = pairs(d, h)
        j["sband"] = pd.cut(j.age, [18, 23, 27, 31, 45], labels=["<=23", "24-27", "28-31", "32+"])
        for b, x in j.groupby("sband", observed=True):
            if len(x) < 80:
                continue
            w = 1 / x.nvp
            m = np.average(x.dp, weights=w)
            tv = np.average((x.dp - m) ** 2, weights=w) - np.average(x.nvp, weights=w)
            rows.append({"split": split, "start_band": str(b), "h": h, "n": len(x), "mean_pct": 100 * m,
                         "var_true_pct2": 1e4 * tv})
    H = pd.DataFrame(rows)
    fits = []
    for (s, b), x in H.groupby(["split", "start_band"]):
        if len(x) < 4:
            continue
        A = np.c_[np.ones(len(x)), x.h, x.h ** 2]
        coef = np.linalg.lstsq(A * np.sqrt(x.n.to_numpy())[:, None], x.var_true_pct2 * np.sqrt(x.n), rcond=None)[0]
        fits.append({"split": s, "start_band": b, "a_const": coef[0], "b_rw": coef[1], "c_slope": coef[2]})
    return H, pd.DataFrame(fits)


def old_system(n=60000, seed=5):
    rng = np.random.default_rng(seed)
    rows = []
    for a in range(19, 39):
        R = {k: np.full(n, 50.0) for k in bbgm_dev.KEYS}
        out = bbgm_dev.develop_season(R, np.full(n, a), rng, "playground")
        dft = out["ft"] - 50
        rows.append({"develop_age": a, "mean_ft_pts": dft.mean(), "sd_ft_pts": dft.std(),
                     "mean_pct": 100 * PT * dft.mean(), "sd_pct": 100 * PT * dft.std(),
                     "p_ge5": (dft >= 5).mean(), "p_le-3": (dft <= -3).mean()})
    return pd.DataFrame(rows)


def main():
    os.makedirs(OUT, exist_ok=True)
    d = load()
    rows, Hs, Fs = [], [], []
    for split in ["fit", "test"]:
        x = d[d.split == split]
        rows += one_year(x, split)
        H, F = horizons(x, split)
        Hs.append(H)
        Fs.append(F)
    S = pd.DataFrame(rows)
    H, F = pd.concat(Hs), pd.concat(Fs)
    O = old_system()
    S.to_csv(os.path.join(OUT, "ft_skill.csv"), index=False)
    H.to_csv(os.path.join(OUT, "ft_horizon.csv"), index=False)
    F.to_csv(os.path.join(OUT, "ft_horizon_fit.csv"), index=False)
    O.to_csv(os.path.join(OUT, "ft_old_system.csv"), index=False)
    pd.set_option("display.width", 250)
    print(S.round(3).to_string(index=False))
    print(H.pivot_table(index=["split", "start_band"], columns="h", values="var_true_pct2").round(2).to_string())
    print(F.round(3).to_string(index=False))
    print(O.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
