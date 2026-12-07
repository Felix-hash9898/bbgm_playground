"""Growth round 6, study 59: do rim finishing and leaping decline together? (dnk-jmp coupling, task 4)

Real 2005-2019 (+2022-2025) shot zones: rim FG% (fg_rim / fga_rim, >= 100 rim attempts) and rim share; leaping
channel = blk36 (GameSim blocking composite: hgt, jmp, diq) and orb36.  Same-player lasting changes over h = 3 years,
age at t >= 28; league-season means removed; binomial noise of rim FG% removed from the variance.
Report: mean change (aging), lasting corr(d blk36, d rimfg) and corr(d blk36, d rim share), real vs sim (sim: fgAtRim).
If real rim finishing does not move with leaping, a dnk-jmp correlation in growth is not supported.
Output: results/g6/dnk_jmp.csv
"""
import glob, os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = 3


def lasting(d, key):
    d = d.copy()
    for c in ["rimfg", "rims", "blk36", "orb36"]:
        d[c] = d[c] - d.groupby("sk")[c].transform("mean")
    a = d.set_index([key, "season"])
    b = a[["rimfg", "rims", "blk36", "orb36", "nv"]].copy()
    b.index = pd.MultiIndex.from_arrays([b.index.get_level_values(0), b.index.get_level_values(1) - H])
    j = a[["age", "rimfg", "rims", "blk36", "orb36", "nv"]].join(b, rsuffix="_h", how="inner")
    j = j[j.age >= 28]
    D = pd.DataFrame({c: j[c + "_h"] - j[c] for c in ["rimfg", "rims", "blk36", "orb36"]})
    nvar = (j.nv + j.nv_h).mean()
    cov = D.cov()
    sd_rim_true = np.sqrt(max(cov.loc["rimfg", "rimfg"] - nvar, 1e-9))
    return {"n": len(D), "mean_d_rimfg": D.rimfg.mean(), "mean_d_blk36": D.blk36.mean(),
            "corr_blk_rimfg_true": cov.loc["blk36", "rimfg"] / (D.blk36.std() * sd_rim_true),
            "corr_blk_rimshare": D.blk36.corr(D.rims), "corr_orb_rimfg_true": cov.loc["orb36", "rimfg"] / (D.orb36.std() * sd_rim_true)}


def main():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    z1 = pd.read_parquet(os.path.join(ROOT, "data/nba_shot_zones_hist.parquet"))[["slug", "season", "fga_rim", "fg_rim", "fga"]]
    z2 = pd.read_parquet(os.path.join(ROOT, "data/nba_shot_zones.parquet"))[["slug", "season", "fga_rim", "fg_rim", "fga"]]
    z = pd.concat([z1, z2]).drop_duplicates(["slug", "season"]).rename(columns={"fga": "fga_z"})
    r = r.merge(z, on=["slug", "season"])
    r = r[(r.fga_rim >= 100) & (r["min"] >= 800)].copy()
    r["rimfg"] = r.fg_rim / r.fga_rim
    r["rims"] = r.fga_rim / r.fga_z.clip(lower=1)
    r["sk"] = r.season
    r["nv"] = r.rimfg.clip(.05, .95) * (1 - r.rimfg.clip(.05, .95)) / r.fga_rim
    rows = [{"world": "real", **lasting(r, "slug")}]
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    s = s[(s.fgaAtRim >= 100) & (s["min"] >= 800)].copy()
    s["rimfg"] = s.fgAtRim / s.fgaAtRim
    s["rims"] = s.fgaAtRim / s.fga.clip(lower=1)
    s["blk36"] = s.blk / s["min"] * 36
    s["orb36"] = s.orb / s["min"] * 36
    s["nv"] = s.rimfg.clip(.05, .95) * (1 - s.rimfg.clip(.05, .95)) / s.fgaAtRim
    s["sk"] = s.run + s.arm + s.start.astype(str) + s.seed.astype(str) + "_" + s.season.astype(str)
    s["key"] = s.start.astype(str) + "_" + s.seed.astype(str) + "_" + s.pid.astype(str)
    for arm in sorted(s.arm.unique()):
        rows.append({"world": arm, **lasting(s[s.arm == arm], "key")})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/dnk_jmp.csv"), index=False)
    print(T.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
