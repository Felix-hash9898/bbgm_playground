"""
Candidate Leaderboard & Full-Engine Multi-Seed Evaluator.
Combines Phase 1 baselines (/tmp/px9r-diag-data) with Candidate Batches (/tmp/px9r-cand-data)
and NBA unified benchmarks.
"""
import glob
import gzip
import json
import os
import sys
import numpy as np
import pandas as pd

sys.path.append("/Users/felixhuang/.gemini/antigravity-cli/brain/8913dca0-2ef4-42b5-8b03-95a543ee752b/scratch")
from eval_unified import load_nba_benchmarks, load_sim_archive

DIAG_DIR = "/tmp/px9r-diag-data"
CAND_DIR = "/tmp/px9r-cand-data"


def load_all_archives(dirs=(DIAG_DIR, CAND_DIR)):
    all_dfs = []
    team_rows = []
    seen = set()
    for ddir in dirs:
        if not os.path.exists(ddir):
            continue
        for p in sorted(glob.glob(f"{ddir}/*/full__*.json.gz")):
            bn = os.path.basename(p)
            if bn in seen:
                continue
            seen.add(bn)
            df, ts = load_sim_archive(p)
            arm = df["arm"].iloc[0]
            mode = df["mode"].iloc[0]
            start = int(df["start"].iloc[0])
            seed = int(df["seed"].iloc[0])
            years = int(df["years"].iloc[0])
            all_dfs.append(df)
            for row in ts:
                if row.get("playoffs"):
                    continue
                s = row["season"]
                if start <= s < start + years:
                    w = row.get("won", 0)
                    l = row.get("lost", 0)
                    team_rows.append({
                        "arm": arm, "mode": mode, "start": start, "seed": seed, "years": years,
                        "season": s, "sim_yr": s - start, "tid": row["tid"],
                        "won": w, "lost": l, "wpct": w / max(1, w + l),
                    })
    full_df = pd.concat(all_dfs, ignore_index=True)
    team_df = pd.DataFrame(team_rows)
    return full_df, team_df


def eval_arm_slice(df_slice, team_slice, sim_yr_lo, sim_yr_hi):
    df = df_slice.sort_values(["seed", "pid", "season"]).reset_index(drop=True)
    g = df.groupby(["seed", "pid"])
    df["next_s"] = g["season"].shift(-1)
    df["has_next"] = df["next_s"] == df["season"] + 1
    df["ovr_p1"] = np.where(df["has_next"], g["ovr"].shift(-1), np.nan)
    df["gp_p1"] = np.where(df["has_next"], g["gp"].shift(-1), 0)
    df["mpg_p1"] = np.where(df["has_next"], g["mpg"].shift(-1), 0.0)
    df["bpm_p1"] = np.where(df["has_next"], g["bpm"].shift(-1), np.nan)
    df["tp_p1"] = np.where(df["has_next"], g["tp"].shift(-1), np.nan)
    df["d1_ovr"] = df["ovr_p1"] - df["ovr"]
    df["d1_tp"] = df["tp_p1"] - df["tp"]
    df["has3"] = g["season"].shift(-3) == df["season"] + 3
    df["ovr_p3"] = np.where(df["has3"], g["ovr"].shift(-3), np.nan)
    df["ovr_p2"] = np.where(g["season"].shift(-2) == df["season"] + 2, g["ovr"].shift(-2), np.nan)
    df["mpg_p3"] = np.where(df["has3"], g["mpg"].shift(-3), 0.0)
    df["gp_p3"] = np.where(df["has3"], g["gp"].shift(-3), 0)

    sub = df[df["sim_yr"].between(sim_yr_lo, sim_yr_hi)].copy()
    sub["m15"] = (sub["mpg"] >= 15) & (sub["gp"] >= 30)
    sub["m20"] = (sub["mpg"] >= 20) & (sub["gp"] >= 30)
    sub["m25"] = (sub["mpg"] >= 25) & (sub["gp"] >= 30)

    # Per-seed metrics for uncertainty reporting
    seed_metrics = []
    for seed, ss in sub.groupby("seed"):
        n_ls = ss["season"].nunique()
        tot_min = max(1.0, ss["min"].sum())
        t50 = ss[(ss["ovr"].between(50, 59)) & (ss["tid_snap"] >= 0)]
        team_50_sd = t50.groupby(["season", "tid_snap"]).size().std() if len(t50) else np.nan
        ts_sub = team_slice[(team_slice["seed"] == seed) & (team_slice["sim_yr"].between(sim_yr_lo, sim_yr_hi))]
        wpct_sd = ts_sub.groupby("season")["wpct"].std().mean() if len(ts_sub) else np.nan
        n60w = (ts_sub["won"] >= 60).sum() / max(1, ts_sub["season"].nunique()) if len(ts_sub) else np.nan

        seed_metrics.append({
            "n_50_59": ss["ovr"].between(50, 59).sum() / n_ls,
            "n_50_59_fa": (ss["ovr"].between(50, 59) & (ss["tid_snap"] < 0)).sum() / n_ls,
            "n_50_59_25_29": (ss["ovr"].between(50, 59) & ss["age"].between(25, 29)).sum() / n_ls,
            "n_50_59_30p": (ss["ovr"].between(50, 59) & (ss["age"] >= 30)).sum() / n_ls,
            "n_60p": (ss["ovr"] >= 60).sum() / n_ls,
            "team_50_sd": float(team_50_sd),
            "n_38p_m15": ((ss["age"] >= 38) & ss["m15"]).sum() / n_ls,
            "n_38p_m25": ((ss["age"] >= 38) & ss["m25"]).sum() / n_ls,
            "n_40p_m20": ((ss["age"] >= 40) & ss["m20"]).sum() / n_ls,
            "n_42p_m20": ((ss["age"] >= 42) & ss["m20"]).sum() / n_ls,
            "sh_u22": ss.loc[ss["age"] <= 22, "min"].sum() / tot_min,
            "sh_26_29": ss.loc[ss["age"].between(26, 29), "min"].sum() / tot_min,
            "sh_34p": ss.loc[ss["age"] >= 34, "min"].sum() / tot_min,
            "sh_38p": ss.loc[ss["age"] >= 38, "min"].sum() / tot_min,
            "wpct_sd": float(wpct_sd),
            "n60w": float(n60w),
        })
    sm = pd.DataFrame(seed_metrics)

    # Pooled transition & longitudinal checks across all seeds in slice
    # 50-59 exit rate (next yr not in 50-59)
    p50 = df[df["sim_yr"].between(max(1, sim_yr_lo), sim_yr_hi - 1) & df["has_next"] & df["ovr"].between(50, 59)]
    exit_50 = 1.0 - p50["ovr_p1"].between(50, 59).mean() if len(p50) else np.nan

    # Age-band delta OVR
    tr = df[df["sim_yr"].between(1, df["years"].iloc[0] - 2) & df["has_next"]].copy()
    tr["age_dev"] = tr["age"] + 1
    def ds(lo, hi):
        s = tr[tr["age_dev"].between(lo, hi)]["d1_ovr"]
        return (
            round(float(s.mean()), 2) if len(s) else np.nan,
            round(float(s.std()), 2) if len(s) else np.nan,
            round(float((s <= -3).mean()), 3) if len(s) else np.nan,
        )
    y24 = tr[tr["age_dev"].between(19, 24)]
    m29 = ds(25, 29)
    v33 = ds(30, 33)
    v37 = ds(34, 37)
    v38 = ds(38, 60)

    # Young POT & draft credibility (drafted yr >= start+1, observed to at least +4 yrs)
    tr_d = df[df["draftYear"] >= df["start"].iloc[0]].copy()
    pk = tr_d.groupby(["seed", "pid"]).agg(
        dpot=("draftPot", "first"), dovr=("draftOvr", "first"),
        peak_ovr=("ovr", "max"), n_s=("season", "count"),
        peak_age=("age", lambda x: x.iloc[int(np.argmax(tr_d.loc[x.index, "ovr"]))]),
    ).reset_index()
    pk8 = pk[pk["n_s"] >= 6]
    pot_corr = float(pk8["dpot"].corr(pk8["peak_ovr"])) if len(pk8) > 10 else np.nan
    peak_age_m = float(pk8[pk8["peak_ovr"] >= 58]["peak_age"].mean()) if len(pk8[pk8["peak_ovr"] >= 58]) else np.nan

    # Retention & 3-yr VR on 30-37 regulars
    reg30 = df[df["sim_yr"].between(1, df["years"].iloc[0] - 4) & (df["mpg"] >= 25) & (df["gp"] >= 40) & df["age"].between(30, 37)]
    ret1_30_37 = float(((reg30["mpg_p1"] >= 20) & (reg30["gp_p1"] >= 35)).mean()) if len(reg30) else np.nan
    ret3_30_37 = float(((reg30["mpg_p3"] >= 15) & (reg30["gp_p3"] >= 30)).mean()) if len(reg30) else np.nan

    c3 = df[df["has3"] & df["age"].between(29, 36)]
    vr3_ovr = float(np.var(c3["ovr_p3"] - c3["ovr"]) / (3.0 * np.var(c3["ovr_p1"] - c3["ovr"]))) if len(c3) > 20 else np.nan
    cd13_ovr = float(np.corrcoef(c3["ovr_p1"] - c3["ovr"], c3["ovr_p3"] - c3["ovr_p2"])[0, 1]) if len(c3) > 20 else np.nan

    # Veteran retirement age (reached 28+ rot & retired within sim)
    max_s = int(df["season"].max())
    vets = df[(df["mpg"] >= 15) & (df["gp"] >= 30) & (df["age"] >= 28) & (df["retiredYear"].notna()) & (df["retiredYear"] < max_s)]
    vl = vets.groupby(["seed", "pid"])["age"].max()

    # 24-27 Star (bpm>=2.5 & mpg>=25 & gp>=40 OR ovr>=65) survival to 31, 35, 37
    stars = df[(df["sim_yr"] <= df["years"].iloc[0] - 11) & df["age"].between(24, 27) & (df["ovr"] >= 65)].sort_values("season").groupby(["seed", "pid"]).first().reset_index()
    idx_a = df.set_index(["seed", "pid", "age"])[["ovr", "mpg", "gp", "bpm"]]
    s_surv = {}
    for tgt in [31, 35, 37]:
        r_ok, st_ok = [], []
        for sd, pid in zip(stars["seed"], stars["pid"]):
            try:
                r = idx_a.loc[(sd, pid, tgt)]
                if isinstance(r, pd.DataFrame):
                    r = r.iloc[0]
                r_ok.append((r["mpg"] >= 20) & (r["gp"] >= 30))
                st_ok.append((r["ovr"] >= 63))
            except KeyError:
                r_ok.append(False)
                st_ok.append(False)
        s_surv[f"r{tgt}"] = float(np.mean(r_ok)) if len(r_ok) else np.nan
        s_surv[f"s{tgt}"] = float(np.mean(st_ok)) if len(st_ok) else np.nan

    # Archetype diff at 33-37 (High3PT tp>=62 vs Low3PT tp<50 among mpg>=20)
    ar = df[df["sim_yr"].between(1, df["years"].iloc[0] - 4) & df["has3"] & df["age"].between(32, 36) & (df["mpg"] >= 20) & (df["gp"] >= 35)]
    a_hi3 = ((ar[ar["tp"] >= 62]["mpg_p3"] >= 15) & (ar[ar["tp"] >= 62]["gp_p3"] >= 30)).mean() if (ar["tp"] >= 62).any() else np.nan
    a_lo3 = ((ar[ar["tp"] < 50]["mpg_p3"] >= 15) & (ar[ar["tp"] < 50]["gp_p3"] >= 30)).mean() if (ar["tp"] < 50).any() else np.nan

    out = {
        "n_seeds": int(sm.shape[0]),
        "n_50_59": round(float(sm["n_50_59"].mean()), 1),
        "n_50_59_se": round(float(sm["n_50_59"].std(ddof=1) / np.sqrt(len(sm))), 1) if len(sm) > 1 else np.nan,
        "n_50_25_29": round(float(sm["n_50_59_25_29"].mean()), 1),
        "n_50_30p": round(float(sm["n_50_59_30p"].mean()), 1),
        "exit_50": round(float(exit_50), 3),
        "tm50_sd": round(float(sm["team_50_sd"].mean()), 2),
        "n_60p": round(float(sm["n_60p"].mean()), 1),
        "n_38p_15": round(float(sm["n_38p_m15"].mean()), 1),
        "n_38p_25": round(float(sm["n_38p_m25"].mean()), 1),
        "n_40p_20": round(float(sm["n_40p_m20"].mean()), 1),
        "n_42p_20": round(float(sm["n_42p_m20"].mean()), 1),
        "sh_u22": round(float(sm["sh_u22"].mean()), 3),
        "sh_34p": round(float(sm["sh_34p"].mean()), 3),
        "sh_38p": round(float(sm["sh_38p"].mean()), 3),
        "wpct_sd": round(float(sm["wpct_sd"].mean()), 3),
        "n60w": round(float(sm["n60w"].mean()), 2),
        "ret1_30_37": round(ret1_30_37, 3),
        "ret3_30_37": round(ret3_30_37, 3),
        "v_ret_m": round(float(vl.mean()), 2) if len(vl) else np.nan,
        "v_p40": round(float((vl >= 40).mean()), 3) if len(vl) else np.nan,
        "d24_m": round(float(y24["d1_ovr"].mean()), 2),
        "d24_tp": round(float(y24["d1_tp"].mean()), 2),
        "d29": f"{m29[0]:+.2f}/{m29[1]:.2f}",
        "d33": f"{v33[0]:+.2f}/{v33[1]:.2f}({v33[2]:.2f})",
        "d37": f"{v37[0]:+.2f}/{v37[1]:.2f}({v37[2]:.2f})",
        "d38p": f"{v38[0]:+.2f}/{v38[1]:.2f}",
        "vr3": round(vr3_ovr, 2),
        "cd13": round(cd13_ovr, 2),
        "pot_r": round(pot_corr, 3),
        "pk_age": round(peak_age_m, 2),
        "st31": f"{s_surv['r31']:.2f}/{s_surv['s31']:.2f}",
        "st35": f"{s_surv['r35']:.2f}/{s_surv['s35']:.2f}",
        "st37": f"{s_surv['r37']:.2f}/{s_surv['s37']:.2f}",
        "arch_3v0": f"{a_hi3:.2f}/{a_lo3:.2f}",
    }
    return out


def build_leaderboard():
    df, tdf = load_all_archives()
    rows = []
    for (mode, start, years, arm), sub in df.groupby(["mode", "start", "years", "arm"]):
        lo, hi = (5, 19) if years == 20 else (5, 9)
        ts_sub = tdf[(tdf["mode"] == mode) & (tdf["start"] == start) & (tdf["years"] == years) & (tdf["arm"] == arm)]
        r = eval_arm_slice(sub, ts_sub, lo, hi)
        r["mode"] = mode
        r["start"] = start
        r["years"] = years
        r["arm"] = arm
        rows.append(r)
    res = pd.DataFrame(rows)
    return res


if __name__ == "__main__":
    lb = build_leaderboard()
    cols1 = ["mode", "start", "arm", "n_seeds", "n_38p_15", "n_38p_25", "n_40p_20", "n_42p_20", "v_ret_m", "v_p40", "ret1_30_37", "ret3_30_37", "arch_3v0"]
    cols2 = ["mode", "start", "arm", "n_50_59", "n_50_25_29", "n_50_30p", "exit_50", "tm50_sd", "n_60p", "sh_u22", "sh_34p", "wpct_sd", "n60w"]
    cols3 = ["mode", "start", "arm", "d24_m", "d24_tp", "d29", "d33", "d37", "d38p", "vr3", "cd13", "pot_r", "pk_age", "st31", "st35", "st37"]
    print("=== LEADERBOARD PART A: VETERANS & RETENTION ===")
    print(lb[cols1].sort_values(["mode", "start", "arm"]).to_string(index=False))
    print("\n=== LEADERBOARD PART B: 50-59 BLOAT & SHARES & PARITY ===")
    print(lb[cols2].sort_values(["mode", "start", "arm"]).to_string(index=False))
    print("\n=== LEADERBOARD PART C: DELTAS & PROTECTIONS (<=24, POT, STARS) ===")
    print(lb[cols3].sort_values(["mode", "start", "arm"]).to_string(index=False))
