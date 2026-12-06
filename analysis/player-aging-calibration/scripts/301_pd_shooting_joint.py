"""PD restart, study 2: three-point skill dynamics and its joint change with free-throw skill (NBA 1998-2025).

3P% is a noisier and less clean skill measure than FT% (shot difficulty and selection change with role), but its
binomial noise is known, and the FT and 3P noises are independent, so the observed covariance of a player's FT% change
and 3P% change equals the covariance of their true changes. Lasting vs season-specific parts are separated by the
growth with horizon h (cov_h = a + b h), as in study 1.
GameSim conversion: 3P make = (.1 oiq + tp)/110 scaled (x2/3 above .55) * .30 + .36, then team defence / fatigue
adjustments, i.e. ~.2-.27 percentage points of 3P% per tp point.
Output: results/pd_restart/shooting_joint.csv, shooting_joint_horizon.csv
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results/pd_restart")


def load():
    d = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    d = d[(d.season >= 1998) & (d.fta >= 40) & (d.tpa >= 60)][["slug", "season", "age", "ft", "fta", "tp", "tpa",
                                                                 "fga", "split"]].copy()
    d["pf"] = d.ft / d.fta
    d["p3"] = d.tp / d.tpa
    d["tpar"] = d.tpa / d.fga
    for k, m, n in [("f", "ft", "fta"), ("3", "tp", "tpa")]:
        c = d.groupby("slug")[[m, n]].transform("sum")
        pc = c[m] / c[n]
        d["nv" + k] = pc * (1 - pc) / d[n]
    return d


def pairs(d, h):
    a = d.set_index(["slug", "season"])
    b = d.assign(season=d.season - h).set_index(["slug", "season"])
    j = a.join(b, rsuffix="2", how="inner").reset_index()
    j["df"], j["d3"], j["dr"] = j.pf2 - j.pf, j.p32 - j.p3, j.tpar2 - j.tpar
    j["nvf_p"], j["nv3_p"] = j.nvf + j.nvf2, j.nv3 + j.nv32
    return j


def main():
    d = load()
    rows = []
    for split in ["fit", "test", "all"]:
        x = d if split == "all" else d[d.split == split]
        for h in range(1, 6):
            j = pairs(x, h)
            j["band"] = pd.cut(j.age, [18, 25, 30, 45], labels=["<=25", "26-30", "31+"])
            for b, y in list(j.groupby("band", observed=True)) + [("all", j)]:
                if len(y) < 150:
                    continue
                vf = y.df.var() - y.nvf_p.mean()
                v3 = y.d3.var() - y.nv3_p.mean()
                c = np.cov(y.df, y.d3)[0, 1]
                cr = np.cov(y.d3, y.dr)[0, 1]
                rows.append({"split": split, "band": str(b), "h": h, "n": len(y), "var_ft": 1e4 * vf, "var_3p": 1e4 * v3,
                             "cov_ft_3p": 1e4 * c, "corr_true": c / np.sqrt(vf * v3) if vf > 0 and v3 > 0 else np.nan,
                             "mean_3p": 100 * y.d3.mean(), "mean_tpar": y.dr.mean(),
                             "cov_3p_tpar": 1e2 * cr})
    H = pd.DataFrame(rows)
    fits = []
    for (s, b), y in H.groupby(["split", "band"]):
        if len(y) < 4:
            continue
        A = np.c_[np.ones(len(y)), y.h]
        out = {"split": s, "band": b}
        for col in ["var_ft", "var_3p", "cov_ft_3p"]:
            a, slope = np.linalg.lstsq(A * np.sqrt(y.n.to_numpy())[:, None], y[col] * np.sqrt(y.n), rcond=None)[0]
            out[col + "_a"], out[col + "_b"] = a, slope
        out["corr_lasting"] = out["cov_ft_3p_b"] / np.sqrt(out["var_ft_b"] * out["var_3p_b"]) \
            if out["var_ft_b"] > 0 and out["var_3p_b"] > 0 else np.nan
        out["corr_seasonal"] = out["cov_ft_3p_a"] / np.sqrt(out["var_ft_a"] * out["var_3p_a"]) \
            if out["var_ft_a"] > 0 and out["var_3p_a"] > 0 else np.nan
        out["sd_3p_lasting_pct"] = np.sqrt(max(out["var_3p_b"], 0))
        out["sd_3p_lasting_tp_pts"] = out["sd_3p_lasting_pct"] / .24
        fits.append(out)
    F = pd.DataFrame(fits)
    H.to_csv(os.path.join(OUT, "shooting_joint_horizon.csv"), index=False)
    F.to_csv(os.path.join(OUT, "shooting_joint.csv"), index=False)
    pd.set_option("display.width", 250)
    print(H[H.band == "all"].round(3).to_string(index=False))
    print(F.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
