"""PD restart: readout of one cloud run (arms OLD = fb38275a0 untouched, PD1, ...). Statistics test mechanisms; none is
a target. usage: 310_pd_score.py <run_id>   (needs data/rd_perf_rd<run>.parquet from 198_rd_perf_panel.py)

1 age curve (same selection as the real NBA: both seasons >= 800 min), each stat in its own world's regular sd:
  observed change by age band, split per arm into rating-driven (change of the arm's own cross-sectional
  ratings -> stat map) and context (observed - rating-driven).
2 development readout from the league itself: one-year rating change sd, cross-rating correlation, piles.
3 ecology (observed only): age structure of regulars, retirement age, OVR by age, POT of young players vs their
  realised OVR, stars per league-season, draft-class entry ratings (should match between arms: frozen pre-draft
  development), rookie 4-year trajectories, peak age.
Output: results/pd_restart/run_<id>/score_*.csv
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pd_model as M  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_s = __import__("importlib").import_module("308_pd_age_curve_attrib")
STATS, LAB, add_rates, pairs, design = _s.STATS, _s.LAB, _s.add_rates, _s.pairs, _s.design
RC = ["r_" + k for k in M.KEYS]


def age_curve(real, sim):
    rows = []
    jr = pairs(real, ["slug"])
    sd_real = {s: real.loc[real["min"] >= 800, s].std() for s in STATS}
    for arm, a in sim.groupby("arm"):
        reg = a[a["min"] >= 800]
        js = pairs(a, ["league", "pid"])
        for s in STATS:
            sd = reg[s].std()
            ok = reg[s].notna()
            if ok.sum() < 500:
                continue
            X = design(reg.loc[ok, RC].to_numpy(float), reg.loc[ok, "r_hgt"].to_numpy(float))
            beta = np.linalg.lstsq(X, reg.loc[ok, s].to_numpy(float), rcond=None)[0]
            f0 = design(js[RC].to_numpy(float), js.r_hgt.to_numpy(float)) @ beta
            f1 = design(js[[c + "_n" for c in RC]].to_numpy(float), js.r_hgt_n.to_numpy(float)) @ beta
            obs = (js[s + "_n"] - js[s]) / sd
            for b in LAB:
                mr = (jr.band == b) & jr[s].notna() & jr[s + "_n"].notna()
                ms = np.asarray((js.band == b) & js[s].notna() & js[s + "_n"].notna())
                o = float(obs[ms].mean())
                r = float(((f1 - f0) / sd)[ms].mean())
                rows.append({"arm": arm, "stat": s, "band": b, "n_sim": int(ms.sum()),
                             "real": float(((jr[s + "_n"] - jr[s]) / sd_real[s])[mr].mean()),
                             "obs": o, "rating": r, "context": o - r})
    D = pd.DataFrame(rows)
    # league-wide trends differ between worlds (NBA three-point boom; real-start sim eras converging to GameSim), which
    # shifts every band of volume stats alike: the shape relative to 24-27 is free of a common trend
    for c in ["real", "obs", "rating", "context"]:
        ref = D[D.band == "24-27"].set_index(["arm", "stat"])[c]
        D[c + "_shape"] = D[c] - ref.reindex(pd.MultiIndex.from_frame(D[["arm", "stat"]])).to_numpy()
    return D


def development(sim):
    rows = []
    for arm, a in sim.groupby("arm"):
        js = pairs(a.assign(min=a["min"].fillna(0) + 1e9), ["league", "pid"])  # every consecutive pair
        d = js[[c + "_n" for c in RC]].to_numpy(float) - js[RC].to_numpy(float)
        age = js.age.to_numpy() + 1
        for lo, hi, nm in [(19, 23, "<=23"), (24, 27, "24-27"), (28, 31, "28-31"), (32, 45, "32+")]:
            m = (age >= lo) & (age <= hi)
            if m.sum() < 300:
                continue
            x = d[m]
            C = np.corrcoef(x.T)
            ph, sk = [0, 1, 2, 3], list(range(4, 14))
            rows.append({"arm": arm, "band": nm, "n": int(m.sum()),
                         **{"mean_" + k: x[:, i].mean() for i, k in enumerate(M.KEYS)},
                         **{"sd_" + k: x[:, i].std() for i, k in enumerate(M.KEYS)},
                         "corr_skill_skill": np.nanmean([C[i, j] for i in sk for j in sk if i < j]),
                         "corr_phys_skill": np.nanmean(C[np.ix_(ph, sk)])})
    return pd.DataFrame(rows)


def ecology(sim):
    rows, traj = [], []
    for arm, a in sim.groupby("arm"):
        a = a.copy()
        a["k"] = a.season - a.start
        a["last"] = a.groupby("league").season.transform("max")
        reg = a[a["min"] >= 500]
        late = a[a.k >= 8]
        car = a.groupby(["league", "pid"]).agg(last=("season", "max"), age_last=("age", "max"), maxmin=("min", "max"))
        car = car.join(a.groupby("league").season.max().rename("final"), on="league")
        ret = car[(car["last"] < car.final) & (car.maxmin >= 500)]
        gen = a[~a.real.astype(bool)]
        first = gen.sort_values("season").groupby(["league", "pid"]).head(1)
        first = first[first.k >= 1]
        r = {"arm": arm,
             "reg_mean_age_late": reg[reg.k >= 8].age.mean(),
             "reg_share_ge33_late": (reg[reg.k >= 8].age >= 33).mean(),
             "reg_share_le23_late": (reg[reg.k >= 8].age <= 23).mean(),
             "retire_age_mean": ret.age_last.mean(), "retire_age_p25": ret.age_last.quantile(.25),
             "retire_age_p75": ret.age_last.quantile(.75), "n_retired": len(ret),
             "ovr_mean_late": late.ovr.mean(), "ovr_sd_late": late.ovr.std(),
             "ovr_p99_late": late.ovr.quantile(.99),
             "stars65_per_ls": late[late.ovr >= 65].groupby(["league", "season"]).size().reindex(
                 late.groupby(["league", "season"]).size().index, fill_value=0).mean(),
             "stars70_per_ls": late[late.ovr >= 70].groupby(["league", "season"]).size().reindex(
                 late.groupby(["league", "season"]).size().index, fill_value=0).mean(),
             "rookie_n": len(first), "rookie_age": first.age.mean(), "rookie_ovr_mean": first.ovr.mean(),
             "rookie_ovr_sd": first.ovr.std(), "rookie_pot_mean": first.pot.mean(), "rookie_pot_sd": first.pot.std(),
             **{"rookie_" + c: first[c].mean() for c in RC},
             **{"pile0_" + k: (late["r_" + k] <= 0).mean() for k in M.KEYS},
             **{"pile100_" + k: (late["r_" + k] >= 100).mean() for k in M.KEYS}}
        # young POT vs realised max OVR within the next 6 seasons (generated players, age <= 22)
        y = gen[(gen.age <= 22) & (gen.k >= 1) & (gen.season <= gen["last"] - 6)][["league", "pid", "season", "age", "ovr", "pot"]]
        fut = gen[["league", "pid", "season", "ovr"]]
        mx = y.merge(fut, on=["league", "pid"], suffixes=("", "_f"))
        mx = mx[(mx.season_f > mx.season) & (mx.season_f <= mx.season + 6)].groupby(["league", "pid", "season"]).agg(
            pot=("pot", "first"), ovr0=("ovr", "first"), maxf=("ovr_f", "max"))
        r.update({"young_pot_minus_maxovr6": (mx.pot - mx.maxf).mean(), "young_corr_pot_maxovr6": mx.pot.corr(mx.maxf),
                  "young_corr_ovr0_maxovr6": mx.ovr0.corr(mx.maxf), "n_young_pot": len(mx)})
        # rookie trajectories and peak age
        g2 = gen.merge(first[["league", "pid", "season"]].rename(columns={"season": "s0"}), on=["league", "pid"])
        g2["yr"] = g2.season - g2.s0
        for yr, x in g2[g2.yr <= 8].groupby("yr"):
            traj.append({"arm": arm, "yr": yr, "n": len(x), "ovr_mean": x.ovr.mean(), "ovr_sd": x.ovr.std(),
                         "ovr_p90": x.ovr.quantile(.9), "share_min500": (x["min"] >= 500).mean()})
        long = g2.groupby(["league", "pid"]).filter(lambda x: x.yr.max() >= 8) if len(g2) else g2
        if len(long):
            pk = long.loc[long.groupby(["league", "pid"]).ovr.idxmax()]
            r.update({"peak_age_mean": pk.age.mean(), "peak_gain_mean": (pk.ovr - long[long.yr == 0].set_index(
                ["league", "pid"]).ovr.reindex(pk.set_index(["league", "pid"]).index).to_numpy()).mean()})
        rows.append(r)
    return pd.DataFrame(rows).set_index("arm").T, pd.DataFrame(traj)


def main(run):
    out = os.path.join(ROOT, f"results/pd_restart/run_{run}")
    os.makedirs(out, exist_ok=True)
    sim = add_rates(pd.read_parquet(os.path.join(ROOT, f"data/rd_perf_rd{run}.parquet")))
    real = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    z = pd.concat([pd.read_parquet(os.path.join(ROOT, "data/nba_shot_zones_hist.parquet")),
                   pd.read_parquet(os.path.join(ROOT, "data/nba_shot_zones.parquet"))])
    z = z.groupby(["slug", "season"], as_index=False)[["fg_rim", "fga_rim", "fg_mid", "fga_mid"]].sum()
    real = add_rates(real[real.season >= 1998].merge(z, on=["slug", "season"], how="left"))
    A = age_curve(real, sim)
    D = development(sim)
    E, T = ecology(sim)
    A.to_csv(os.path.join(out, "score_age_curve.csv"), index=False)
    D.to_csv(os.path.join(out, "score_development.csv"), index=False)
    E.to_csv(os.path.join(out, "score_ecology.csv"))
    T.to_csv(os.path.join(out, "score_rookie_traj.csv"), index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 400)
    P = A.pivot_table(index=["stat", "band"], columns="arm", values=["obs_shape", "rating_shape", "context_shape"])
    P.columns = [f"{v}_{a}" for v, a in P.columns]
    print("shape relative to 24-27 (common league trend removed)")
    print(P.join(A.groupby(["stat", "band"]).real_shape.first()).round(3).to_string())
    P = A.pivot_table(index=["stat", "band"], columns="arm", values=["obs", "rating", "context"])
    P.columns = [f"{v}_{a}" for v, a in P.columns]
    print(P.join(A.groupby(["stat", "band"]).real.first()).round(3).to_string())
    print(D[["arm", "band", "n", "sd_spd", "sd_ft", "sd_tp", "sd_oiq", "corr_skill_skill", "corr_phys_skill",
             "mean_spd", "mean_tp"]].round(3).to_string(index=False))
    print(E.round(3).to_string())
    print(T.pivot_table(index="yr", columns="arm", values=["ovr_mean", "ovr_sd", "share_min500"]).round(2).to_string())


if __name__ == "__main__":
    main(sys.argv[1])
