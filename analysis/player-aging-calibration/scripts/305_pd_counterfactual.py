"""PD restart, study 6: single-player counterfactuals and multi-year trajectory checks, OLD (fb38275a0) vs PD1.
No GameSim, no injuries, no roster exits: pure development, so every difference is the development rule itself.

Populations (cloud archives of the OLD system, data/rd_perf_base.parquet):
  real   all players of the real-start leagues (2021, 2024) at the start season;
  gen    the OLD system's own generated rookies (first season, age <= 22, not real) - the daily base's actual rookies.
Checks (looking for unreasonable behaviour, not fitting targets):
  A one-year change per rating: sd, skew, tails; correlation of changes between ratings (physical-skill and within);
  B pile-up at 0 / 100 and stuck ratings after 10 seasons;
  C OVR by age: mean, spread, peak age, decline from peak, late rises;
  D same-player spread of skills over 8 years vs the real NBA (EVIDENCE sec. 7: spread nearly constant);
  E archetypes: six real players, 2000 replays each, OVR quantiles at +3/+6/+9 years and event probabilities.
Output: results/pd_restart/cf_*.csv
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pd_model as M  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results/pd_restart")
K = M.KEYS
PH = [M.IDX[k] for k in ("stre", "spd", "jmp", "endu")]
SK = [M.IDX[k] for k in ("ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb")]


def pops():
    b = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_base.parquet"))
    b = b[b.arm == "OLD"]
    real = b[b.start.isin([2021, 2024]) & (b.season == b.start) & b.real.astype(bool)]
    real = real.drop_duplicates(["league", "pid"])
    g = b[~b.real.astype(bool) & (b.season > b.start)].sort_values("season").groupby(["league", "pid"]).head(1)
    g = g[g.age <= 22]
    cols = ["r_" + k for k in K]
    return {"real": (real[cols].to_numpy(float), real.r_hgt.to_numpy(float), real.age.to_numpy(float), real),
            "gen": (g[cols].to_numpy(float), g.r_hgt.to_numpy(float), g.age.to_numpy(float), g)}


def band(a):
    return pd.cut(a, [18, 21, 24, 27, 30, 33, 45], labels=["19-21", "22-24", "25-27", "28-30", "31-33", "34+"])


def checks(models, P):
    A, B, C, D = [], [], [], []
    for pn, (R0, h0, a0, _) in P.items():
        for m in models:
            path, hp = M.run(m, R0, h0, a0, 10, seed=11)
            O = np.stack([M.ovr(hp[y], path[y]) for y in range(11)])
            ages = a0[None, :] + np.arange(11)[:, None]
            # A: one-year changes
            dd = np.concatenate([path[y + 1] - path[y] for y in range(10)])
            aa = np.concatenate([ages[y + 1] for y in range(10)])
            bb = band(aa)
            for b in bb.categories:
                x = dd[np.asarray(bb == b)]
                if len(x) < 300:
                    continue
                C_ = np.corrcoef(x.T)
                ph_sk = np.nanmean(C_[np.ix_(PH, SK)])
                sk_sk = np.nanmean([C_[i, j] for i in SK for j in SK if i < j])
                ph_ph = np.nanmean([C_[i, j] for i in PH for j in PH if i < j])
                ath = (x[:, M.IDX["spd"]] + x[:, M.IDX["jmp"]]) / 2
                do = np.concatenate([O[y + 1] - O[y] for y in range(10)])[np.asarray(bb == b)]
                A.append({"pop": pn, "model": m.name, "band": b, "n": len(x),
                          **{f"sd_{k}": x[:, M.IDX[k]].std() for k in K},
                          "corr_phys_skill": ph_sk, "corr_skill_skill": sk_sk, "corr_phys_phys": ph_ph,
                          "p_ath_le-5": (ath <= -5).mean(), "p_any_ge10": (x >= 10).any(1).mean(),
                          "p_any_le-8": (x <= -8).any(1).mean(), "ovr_sd_1y": do.std(),
                          "p_ovr_le-5": (do <= -5).mean(), "p_ovr_ge5": (do >= 5).mean(),
                          "ovr_lasting_ratio": do.std() / O[0].std()})
            # B: piles after 10 seasons
            last = path[10]
            for i, k in enumerate(K):
                B.append({"pop": pn, "model": m.name, "rating": k, "p_at0": (last[:, i] <= 0).mean(),
                          "p_at100": (last[:, i] >= 100).mean(), "p_ge90": (last[:, i] >= 90).mean(),
                          "p_stuck_3y": np.mean([(path[y, :, i] == path[y + 3, :, i]).mean() for y in range(7)]),
                          "mean_end": last[:, i].mean(), "sd_end": last[:, i].std(), "sd_start": R0[:, i].std()})
            # C: OVR by age (cross-section over all player-years)
            df = pd.DataFrame({"age": ages.ravel(), "ovr": O.ravel()})
            for a, x in df.groupby("age"):
                if 19 <= a <= 38 and len(x) >= 200:
                    C.append({"pop": pn, "model": m.name, "age": a, "ovr_mean": x.ovr.mean(), "ovr_sd": x.ovr.std(),
                              "p_ge60": (x.ovr >= 60).mean()})
            young = a0 <= 23
            if young.sum() > 100:
                peak_y = O[:, young].argmax(0)
                pk = O[:, young].max(0)
                C.append({"pop": pn, "model": m.name, "age": -1, "peak_age_mean": float((a0[young] + peak_y).mean()),
                          "peak_gain_mean": float((pk - O[0, young]).mean()),
                          "p_peak_gain_ge15": float(((pk - O[0, young]) >= 15).mean()),
                          "p_no_gain_4y": float((O[4, young] <= O[0, young]).mean())})
            vet = (a0 >= 27) & (a0 <= 29)
            if vet.sum() > 100:
                C.append({"pop": pn, "model": m.name, "age": -2,
                          "ovr_change_6y_mean": float((O[6, vet] - O[0, vet]).mean()),
                          "p_rise_after_31": float(((O[6, vet] - O[4, vet]) >= 3).mean())})
            # D: same-player spread of skills, cohort 23-25 at start, 8 years later
            co = (a0 >= 23) & (a0 <= 25)
            for k in ("ft", "tp", "pss", "drb", "diq", "spd", "jmp"):
                i = M.IDX[k]
                D.append({"pop": pn, "model": m.name, "rating": k, "sd_start": path[0, co, i].std(),
                          "sd_8y": path[8, co, i].std(), "ratio": path[8, co, i].std() / path[0, co, i].std(),
                          "corr_0_8": np.corrcoef(path[0, co, i], path[8, co, i])[0, 1]})
    return pd.DataFrame(A), pd.DataFrame(B), pd.DataFrame(C), pd.DataFrame(D)


def archetypes(models, P, reps=2000):
    R0, h0, a0, df = P["real"]
    O0 = M.ovr(h0, R0)
    picks = {
        "19-20 top prospect": np.where((a0 <= 20))[0][np.argsort(-O0[a0 <= 20])[:1]],
        "22 athletic wing, weak shooter": np.where((a0 == 22) & (R0[:, M.IDX["spd"]] >= 65) & (R0[:, M.IDX["tp"]] <= 40))[0][:1],
        "24 shooter": np.where((a0 == 24) & (R0[:, M.IDX["tp"]] >= 75))[0][:1],
        "27 star": np.where((a0 == 27))[0][np.argsort(-O0[a0 == 27])[:1]],
        "30 athletic big": np.where((a0 == 30) & (h0 >= 60) & (R0[:, M.IDX["jmp"]] >= 60))[0][:1],
        "33 veteran guard": np.where((a0 == 33) & (h0 <= 40))[0][:1],
    }
    rows = []
    for nm, ix in picks.items():
        if len(ix) == 0:
            continue
        i = ix[0]
        R = np.repeat(R0[i:i + 1], reps, 0)
        h = np.repeat(h0[i:i + 1], reps)
        a = np.repeat(a0[i:i + 1], reps)
        for m in models:
            path, hp = M.run(m, R, h, a, 9, seed=3)
            O = np.stack([M.ovr(hp[y], path[y]) for y in range(10)])
            ath = (path[:, :, M.IDX["spd"]] + path[:, :, M.IDX["jmp"]]) / 2
            row = {"archetype": nm, "age0": a0[i], "ovr0": O0[i], "model": m.name}
            for y in (3, 6, 9):
                q = np.percentile(O[y], [5, 50, 95])
                row.update({f"ovr_{y}y_p5": q[0], f"ovr_{y}y_p50": q[1], f"ovr_{y}y_p95": q[2]})
            row["p_ath_drop_le-5_1y_any"] = float((np.diff(ath, axis=0) <= -5).any(0).mean())
            row["tp_6y_p50"] = float(np.median(path[6, :, M.IDX["tp"]]))
            row["tp0"] = R0[i, M.IDX["tp"]]
            row["spd_9y_p50"] = float(np.median(path[9, :, M.IDX["spd"]]))
            row["spd0"] = R0[i, M.IDX["spd"]]
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    models = [M.OLD(), M.PD1(), M.PD1b()]
    P = pops()
    A, B, C, D = checks(models, P)
    E = archetypes(models, P)
    for nm, T in [("cf_changes", A), ("cf_piles", B), ("cf_ovr", C), ("cf_spread", D), ("cf_archetypes", E)]:
        T.to_csv(os.path.join(OUT, nm + ".csv"), index=False)
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 40)
    print(A[["pop", "model", "band", "sd_spd", "sd_stre", "sd_ft", "sd_tp", "sd_diq", "sd_oiq", "corr_phys_skill",
             "corr_skill_skill", "corr_phys_phys", "p_ath_le-5", "p_any_ge10", "p_any_le-8", "ovr_sd_1y",
             "p_ovr_le-5", "p_ovr_ge5", "ovr_lasting_ratio"]].round(3).to_string(index=False))
    bb = B[(B.p_at0 > .01) | (B.p_at100 > .01) | (B.p_ge90 > .05) | (B.p_stuck_3y > .2)]
    print(bb.round(3).to_string(index=False))
    print(C[C.age > 0].pivot_table(index="age", columns=["pop", "model"], values="ovr_mean").round(1).to_string())
    print(C[C.age > 0].pivot_table(index="age", columns=["pop", "model"], values="ovr_sd").round(2).to_string())
    print(C[C.age < 0].dropna(axis=1, how="all").round(3).to_string(index=False))
    print(D.round(3).to_string(index=False))
    print(E.round(1).to_string(index=False))


if __name__ == "__main__":
    main()
