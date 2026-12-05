"""PD restart, study 8: attribution of the mean age curve of production (one-year change), same selection in every world.

Selection: both seasons >= 800 minutes (survivor-selected identically in the real NBA and the simulation).
Each stat is in units of its own world's between-player sd among regulars (GameSim scales differ from the NBA).
  real    NBA 1998-2025, observed mean change by age band
  OLD     the fb38275a0 system in the cloud (data/rd_perf_base.parquet, arm OLD): observed mean change, split into
          rating-driven  = change of fit(ratings)   (pooled cross-sectional map, linear + squares + hgt interactions)
          context        = observed - rating-driven (minutes, role, teammates, fatigue - GameSim / rotation)
  OLDpy / PD1  the same selected player-seasons' starting ratings developed one season offline with the Python OLD
          port (method check against the cloud OLD rating-driven part) and with PD1; rating-driven change through
          the same map.  This predicts PD1's rating-driven age curve before any cloud run.
Output: results/pd_restart/age_curve_attrib.csv
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pd_model as M  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results/pd_restart")
STATS = ["ft_pct", "tp_pct", "ast36", "tov_r", "stl36", "blk36", "trb36", "pts36", "ts", "bpm",
         "rim_pct", "mid_pct", "rim36", "mid36", "tpa36", "fta36", "pf36", "use36", "astpu"]
BANDS = [19, 23, 27, 31, 34, 45]
LAB = ["<=23", "24-27", "28-31", "32-34", "35+"]


def add_rates(d):
    d = d.copy()
    d["ft_pct"] = np.where(d.fta >= 60, d.ft / d.fta.clip(lower=1), np.nan)
    d["tp_pct"] = np.where(d.tpa >= 80, d.tp / d.tpa.clip(lower=1), np.nan)
    d["tov_r"] = d.tov / (d.fga + .44 * d.fta + d.tov)
    d["pf36"] = d.pf / d["min"] * 36
    d["use36"] = (d.fga + .44 * d.fta + d.tov) / d["min"] * 36          # scoring-possession usage per 36
    d["astpu"] = d.ast / (d.fga + .44 * d.fta + d.tov + d.ast)          # passing share of the plays a player finishes
    if "trb36" not in d:
        d["trb36"] = (d.orb + d.drb) / d["min"] * 36
    if "fgaAtRim" in d:
        d["fg_rim"], d["fga_rim"], d["fg_mid"], d["fga_mid"] = d.fgAtRim, d.fgaAtRim, d.fgMidRange, d.fgaMidRange
    if "fga_rim" in d:
        d["rim_pct"] = np.where(d.fga_rim >= 60, d.fg_rim / d.fga_rim.clip(lower=1), np.nan)
        d["mid_pct"] = np.where(d.fga_mid >= 60, d.fg_mid / d.fga_mid.clip(lower=1), np.nan)
        d["rim36"] = d.fga_rim / d["min"] * 36
        d["mid36"] = d.fga_mid / d["min"] * 36
    else:
        for c in ["rim_pct", "mid_pct", "rim36", "mid36"]:
            d[c] = np.nan
    return d


def pairs(d, key):
    a = d.set_index(key + ["season"])
    b = d.assign(season=d.season - 1).set_index(key + ["season"])
    j = a.join(b, rsuffix="_n", how="inner").reset_index()
    j = j[(j["min"] >= 800) & (j["min_n"] >= 800)]
    j["band"] = pd.cut(j.age + 1, BANDS, labels=LAB)
    return j


def design(R, h):
    X = [R, R ** 2 / 100, R * (h[:, None] - 50) / 50, h[:, None], h[:, None] ** 2 / 100]
    return np.c_[np.ones(len(h)), np.hstack(X)]


def main():
    real = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    z = pd.concat([pd.read_parquet(os.path.join(ROOT, "data/nba_shot_zones_hist.parquet")),
                   pd.read_parquet(os.path.join(ROOT, "data/nba_shot_zones.parquet"))])
    z = z.groupby(["slug", "season"], as_index=False)[["fg_rim", "fga_rim", "fg_mid", "fga_mid"]].sum()
    real = add_rates(real.merge(z, on=["slug", "season"], how="left"))
    real = real[real.season >= 1998]
    sim = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_base.parquet"))
    sim = add_rates(sim[sim.arm == "OLD"])
    rows = []
    sd_real = {s: real.loc[real["min"] >= 800, s].std() for s in STATS}
    sd_sim = {s: sim.loc[sim["min"] >= 800, s].std() for s in STATS}
    jr = pairs(real, ["slug"])
    js = pairs(sim, ["league", "pid"])
    rc = ["r_" + k for k in M.KEYS]
    reg = sim[sim["min"] >= 800]
    rng = np.random.default_rng(8)
    R0 = js[rc].to_numpy(float)
    h0 = js.r_hgt.to_numpy(float)
    age1 = js.age.to_numpy(float) + 1
    dev = {nm: m.step(R0.copy(), h0.copy(), age1, rng)[0] for nm, m in [("OLDpy", M.OLD()), ("PD1", M.PD1())]}
    for s in STATS:
        ok = reg[s].notna()
        X = design(reg.loc[ok, rc].to_numpy(float), reg.loc[ok, "r_hgt"].to_numpy(float))
        beta = np.linalg.lstsq(X, reg.loc[ok, s].to_numpy(float), rcond=None)[0]
        r2 = 1 - np.var(reg.loc[ok, s] - X @ beta) / np.var(reg.loc[ok, s])
        f0 = design(R0, h0) @ beta
        f1 = design(js[[c + "_n" for c in rc]].to_numpy(float), js.r_hgt_n.to_numpy(float)) @ beta
        fd = {nm: design(R1, h0) @ beta - f0 for nm, R1 in dev.items()}
        obs_s = (js[s + "_n"] - js[s]) / sd_sim[s]
        for b in LAB:
            mr = (jr.band == b) & jr[s].notna() & jr[s + "_n"].notna()
            ms = np.asarray((js.band == b) & js[s].notna() & js[s + "_n"].notna())
            row = {"stat": s, "band": b, "r2_map": r2, "n_real": int(mr.sum()), "n_sim": int(ms.sum()),
                   "real": float(((jr[s + "_n"] - jr[s]) / sd_real[s])[mr].mean()),
                   "OLD_obs": float(obs_s[ms].mean()),
                   "OLD_rating": float(((f1 - f0) / sd_sim[s])[ms].mean())}
            row["OLD_context"] = row["OLD_obs"] - row["OLD_rating"]
            for nm, v in fd.items():
                row[nm + "_rating"] = float((v / sd_sim[s])[ms].mean())
            row["PD1_pred_obs"] = row["PD1_rating"] + row["OLD_context"]
            rows.append(row)
    D = pd.DataFrame(rows)
    D.to_csv(os.path.join(OUT, "age_curve_attrib.csv"), index=False)
    pd.set_option("display.width", 250)
    D["sel_bias_OLD"] = D.OLD_rating - D.OLDpy_rating
    print(D.drop(columns=["n_real", "PD1_pred_obs"]).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
