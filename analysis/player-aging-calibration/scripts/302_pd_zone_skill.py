"""PD restart, study 3: lasting vs season-specific change of at-rim and mid-range FG% (NBA shot zones 2010-2019,
2022-2026), and their joint change with FT% (study 1) and 3P% (study 2). Same method: binomial noise removed
(different zones and FT are independent samples, so observed cross-covariances are true ones); lasting part = slope of
the change (co)variance in horizon h, season-specific part = intercept.
Mid-range is the cleanest test of the fg rating (GameSim mid-range make = shootingMidRange * .32 + .42); at-rim mixes
finishing skill (ins/dnk), size and athleticism.
Output: results/pd_restart/zone_skill.csv
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results/pd_restart")
Z = {"rim": ("fg_rim", "fga_rim", 60), "mid": ("fg_mid", "fga_mid", 60), "ft": ("ft", "fta", 40), "3p": ("tp", "tpa", 60)}


def load():
    z = pd.concat([pd.read_parquet(os.path.join(ROOT, "data/nba_shot_zones_hist.parquet")),
                   pd.read_parquet(os.path.join(ROOT, "data/nba_shot_zones.parquet"))])
    z = z.groupby(["slug", "season"], as_index=False)[["fg_rim", "fga_rim", "fg_mid", "fga_mid"]].sum()
    s = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))[
        ["slug", "season", "age", "ft", "fta", "tp", "tpa", "split"]]
    d = s.merge(z, on=["slug", "season"], how="inner")
    for k, (m, n, lo) in Z.items():
        d["p_" + k] = np.where(d[n] >= lo, d[m] / d[n].clip(lower=1), np.nan)
        c = d.groupby("slug")[[m, n]].transform("sum")
        pc = c[m] / c[n]
        d["nv_" + k] = pc * (1 - pc) / d[n].clip(lower=1)
    return d


def main():
    d = load()
    seasons = set(d.season.unique())
    a = d.set_index(["slug", "season"])
    rows = []
    for h in range(1, 5):
        b = d.assign(season=d.season - h).set_index(["slug", "season"])
        j = a.join(b, rsuffix="2", how="inner").reset_index()
        j = j[j.season.isin(seasons) & (j.season + h).isin(seasons)]
        for split in ["all", "fit", "test"]:
            x = j if split == "all" else j[j.split == split]
            for k1 in Z:
                for k2 in Z:
                    if list(Z).index(k2) < list(Z).index(k1):
                        continue
                    y = x[x["p_" + k1].notna() & x["p_" + k1 + "2"].notna() & x["p_" + k2].notna() & x["p_" + k2 + "2"].notna()]
                    if len(y) < 120:
                        continue
                    d1 = y["p_" + k1 + "2"] - y["p_" + k1]
                    d2 = y["p_" + k2 + "2"] - y["p_" + k2]
                    c = np.cov(d1, d2)[0, 1]
                    if k1 == k2:
                        c -= (y["nv_" + k1] + y["nv_" + k1 + "2"]).mean()
                    rows.append({"split": split, "h": h, "a": k1, "b": k2, "n": len(y), "cov": 1e4 * c,
                                 "mean_a": 100 * d1.mean()})
    H = pd.DataFrame(rows)
    fits = []
    for (s, k1, k2), y in H.groupby(["split", "a", "b"]):
        if len(y) < 3:
            continue
        A = np.c_[np.ones(len(y)), y.h]
        ac, bc = np.linalg.lstsq(A * np.sqrt(y.n.to_numpy())[:, None], y["cov"] * np.sqrt(y.n), rcond=None)[0]
        fits.append({"split": s, "a": k1, "b": k2, "seasonal": ac, "lasting_per_year": bc, "n_h1": int(y.n.iloc[0])})
    F = pd.DataFrame(fits)
    rows = []
    for s, y in F.groupby("split"):
        v = {r.a: r for r in y.itertuples() if r.a == r.b}
        for r in y.itertuples():
            if r.a == r.b:
                rows.append({"split": s, "pair": r.a, "seasonal_sd_pct": np.sqrt(max(r.seasonal / 2, 0)),
                             "lasting_sd_pct": np.sqrt(max(r.lasting_per_year, 0)), "corr_lasting": 1.0,
                             "corr_seasonal": 1.0, "n_h1": r.n_h1})
            else:
                va, vb = v[r.a], v[r.b]
                cl = r.lasting_per_year / np.sqrt(va.lasting_per_year * vb.lasting_per_year) \
                    if va.lasting_per_year > 0 and vb.lasting_per_year > 0 else np.nan
                cs = r.seasonal / np.sqrt(va.seasonal * vb.seasonal) if va.seasonal > 0 and vb.seasonal > 0 else np.nan
                rows.append({"split": s, "pair": f"{r.a}-{r.b}", "seasonal_sd_pct": np.nan, "lasting_sd_pct": np.nan,
                             "corr_lasting": cl, "corr_seasonal": cs, "n_h1": r.n_h1})
    R = pd.DataFrame(rows)
    H.to_csv(os.path.join(OUT, "zone_skill_horizon.csv"), index=False)
    R.to_csv(os.path.join(OUT, "zone_skill.csv"), index=False)
    pd.set_option("display.width", 250)
    print(H[(H.split == "all") & (H.a == H.b)].round(2).to_string(index=False))
    print(R.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
