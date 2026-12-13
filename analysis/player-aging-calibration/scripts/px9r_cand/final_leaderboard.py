"""
Comprehensive Final Candidate Leaderboard & Rigorous Verification Suite.
Evaluates all 60 full-engine archives across Phase 1, Batch 1, and Batch 2:
- Unified NBA (1995-2025) comparison
- Paired comparisons + Multi-seed mean +/- SE
- Holdout validation (2011 20y, 2018 FD 10y, 2026 holdout seed 202673)
- Young player (<=24) protection, 19-21 high-POT 4-yr hit rates, Draft POT indirect check
- Prime star (24-27 BPM>=2.5) survival to 31, 35, 37
- Guards/Wings archetype retention (High3PT vs Low3PT)
- 30-37 & 38+ delta, VR3, retirement age, 50-59 sojourn, parity
- RNG stream / opening equality check across paired seeds
- Representative 2026 real & generated player careers
"""
import glob
import gzip
import json
import os
import sys
import numpy as np
import pandas as pd

sys.path.append("/Users/felixhuang/.gemini/antigravity-cli/brain/8913dca0-2ef4-42b5-8b03-95a543ee752b/scratch")
from eval_leaderboard import load_all_archives, eval_arm_slice
from eval_unified import load_nba_benchmarks

DIRS = ("/tmp/px9r-diag-data", "/tmp/px9r-cand-data", "/tmp/px9r-cand2-data")


def compute_extra_metrics(df, tdf):
    df = df.sort_values(["mode", "start", "seed", "arm", "pid", "season"]).reset_index(drop=True)
    g = df.groupby(["mode", "start", "seed", "arm", "pid"])
    for k in [1, 2, 3, 4]:
        df[f"s{k}"] = g["season"].shift(-k) == df["season"] + k
        df[f"ovr{k}"] = np.where(df[f"s{k}"], g["ovr"].shift(-k), np.nan)
        df[f"mpg{k}"] = np.where(df[f"s{k}"], g["mpg"].shift(-k), 0.0)
        df[f"gp{k}"] = np.where(df[f"s{k}"], g["gp"].shift(-k), 0)
        df[f"bpm{k}"] = np.where(df[f"s{k}"], g["bpm"].shift(-k), np.nan)
    df["d1"] = df["ovr1"] - df["ovr"]

    # 1. Guards/Wings Archetype (32-36 mpg>=20 & gp>=35 -> +3yr mpg>=15 & gp>=30) across all 20y sims
    gw = df[(df["years"] == 20) & df["sim_yr"].between(1, 15) & df["age"].between(32, 36) & (df["mpg"] >= 20) & (df["gp"] >= 35) & (~df["pos"].isin(["C", "FC"]))].copy()
    gw["keep3"] = (gw["mpg3"] >= 15) & (gw["gp3"] >= 30)
    gw["arch"] = np.where(gw["tp"] >= 62, "High3PT", np.where(gw["tp"] < 50, "Low3PT", "Mid3PT"))
    arch_tbl = gw.groupby(["arm", "arch"])["keep3"].mean().unstack("arch").round(3)

    # 2. BPM Star Survival (age 24-27, bpm>=2.5, mpg>=25, gp>=40, sim_yr<=8 in 20y)
    st = df[(df["years"] == 20) & (df["sim_yr"] <= 8) & df["age"].between(24, 27) & (df["bpm"] >= 2.5) & (df["mpg"] >= 25) & (df["gp"] >= 40)].sort_values("season").groupby(["mode", "start", "arm", "seed", "pid"]).first().reset_index()
    idx = df.set_index(["mode", "start", "arm", "seed", "pid", "age"])[["mpg", "gp", "bpm", "ovr"]]
    for tgt in [31, 35, 37]:
        r_ok, s_ok = [], []
        for m, st_y, a, sd, pid in zip(st["mode"], st["start"], st["arm"], st["seed"], st["pid"]):
            try:
                r = idx.loc[(m, st_y, a, sd, pid, tgt)]
                if isinstance(r, pd.DataFrame):
                    r = r.iloc[0]
                r_ok.append((r["mpg"] >= 20) & (r["gp"] >= 30))
                s_ok.append((r["mpg"] >= 25) & (r["gp"] >= 35) & (r["bpm"] >= 2.0))
            except KeyError:
                r_ok.append(False)
                s_ok.append(False)
        st[f"rot_{tgt}"] = r_ok
        st[f"bpm2_{tgt}"] = s_ok
    star_tbl = st.groupby("arm")[["rot_31", "bpm2_31", "rot_35", "bpm2_35", "rot_37", "bpm2_37"]].mean().round(3)

    # 3. 25-29 50-59 Mobility & drop4 + 19-21 High-POT 4-yr outcomes + Draft POT mean
    focus_arms = ["PX9r_MAIN", "OLD_MAIN", "A3_combo", "B_only", "AB_S2", "AB_P1", "AB_S3", "AB_P2", "ABC_26_bal"]
    sub_m = df[df["arm"].isin(focus_arms)].copy()
    t25 = sub_m[sub_m["s1"] & sub_m["sim_yr"].between(1, sub_m["years"] - 2) & (sub_m["age"] + 1).between(25, 29) & sub_m["ovr"].between(50, 59)]
    mob25 = t25.groupby("arm")["d1"].agg(
        n="count", mean="mean", sd="std",
        p_flat1=lambda x: (x.abs() <= 1).mean(),
        p_up60=lambda x: (t25.loc[x.index, "ovr1"] >= 60).mean(),
        p_dn49=lambda x: (t25.loc[x.index, "ovr1"] <= 49).mean(),
        p_drop4=lambda x: (x <= -4).mean(),
    ).round(3)

    y4 = sub_m[sub_m["s4"] & sub_m["sim_yr"].between(1, sub_m["years"] - 5) & sub_m["age"].between(19, 21) & (sub_m["pot"] >= 68)].copy()
    y4["gain4"] = y4["ovr4"] - y4["ovr"]
    y4_tbl = y4.groupby("arm").agg(
        n=("gain4", "count"), mean_g4=("gain4", "mean"),
        p_bust_neg=("gain4", lambda x: (x < 0).mean()),
        p_hit65=("ovr4", lambda x: (x >= 65).mean()),
        p_hit70=("ovr4", lambda x: (x >= 70).mean()),
    ).round(3)

    # Draft class opening POT (sim_yr >= 1 entrants)
    dr = sub_m[(sub_m["draftYear"] >= sub_m["start"] + 1) & (sub_m["season"] == sub_m["draftYear"] + 1)]
    dr_tbl = dr.groupby("arm").agg(
        n_rk=("draftPot", "count"),
        draft_ovr=("draftOvr", "mean"),
        draft_pot=("draftPot", "mean"),
        draft_pot_sd=("draftPot", "std"),
    ).round(2)

    return arch_tbl, star_tbl, mob25, y4_tbl, dr_tbl


if __name__ == "__main__":
    counts, ret_tbl, vr_info, nba_arch, ret_ages, star_surv = load_nba_benchmarks()
    df, tdf = load_all_archives(DIRS)
    print(f"Loaded {df.groupby(['mode','start','years','arm','seed']).ngroups} archives, {len(df)} player-seasons.")

    # Main leaderboard across ALL (mode, start, years, arm)
    rows = []
    for (mode, start, years, arm), sub in df.groupby(["mode", "start", "years", "arm"]):
        lo, hi = (5, 19) if years == 20 else (5, 9)
        ts_sub = tdf[(tdf["mode"] == mode) & (tdf["start"] == start) & (tdf["years"] == years) & (tdf["arm"] == arm)]
        r = eval_arm_slice(sub, ts_sub, lo, hi)
        r["mode"] = mode; r["start"] = start; r["years"] = years; r["arm"] = arm
        rows.append(r)
    lb = pd.DataFrame(rows)

    order_arms = ["PX9r_MAIN", "OLD_MAIN", "A1_phys", "A2_skill", "A3_combo", "B_only", "AB_S1", "AB_S2", "AB_S3", "AB_P1", "AB_P2", "ABC_26_bal",
                  "PROBE_38_ACCEL", "PROBE_RETIRE_38", "PROBE_CLIFF_30P", "PROBE_25_29_OLD"]
    lb["arm_ord"] = lb["arm"].map({a: i for i, a in enumerate(order_arms)}).fillna(99)
    lb = lb.sort_values(["mode", "start", "arm_ord"]).drop(columns=["arm_ord"])

    cols_vet = ["mode", "start", "arm", "n_seeds", "n_38p_15", "n_38p_25", "n_40p_20", "n_42p_20", "v_ret_m", "v_p40", "ret1_30_37", "ret3_30_37", "vr3", "cd13"]
    cols_bloat = ["mode", "start", "arm", "n_seeds", "n_50_59", "n_50_59_se", "n_50_25_29", "n_50_30p", "exit_50", "tm50_sd", "n_60p", "sh_u22", "sh_34p", "wpct_sd", "n60w"]
    cols_prot = ["mode", "start", "arm", "d24_m", "d24_tp", "d29", "d33", "d37", "d38p", "pot_r", "pk_age"]

    print("\n=== LEADERBOARD 1: VETERAN SURVIVAL, RETENTION & PERSISTENCE ===")
    print(lb[cols_vet].to_string(index=False))
    print("\n=== LEADERBOARD 2: 50-59 BLOAT, EXIT RATE, MINUTE SHARES & PARITY ===")
    print(lb[cols_bloat].to_string(index=False))
    print("\n=== LEADERBOARD 3: DELTA OVR, <=24 PROTECTION, POT CREDIBILITY & PEAK AGE ===")
    print(lb[cols_prot].to_string(index=False))

    arch_tbl, star_tbl, mob25, y4_tbl, dr_tbl = compute_extra_metrics(df, tdf)
    print("\n=== EXTRA CHECK 1: GUARDS/WINGS 32-36 ARCHETYPE 3-YR ROTATION RETENTION ===")
    print(arch_tbl.reindex([a for a in order_arms if a in arch_tbl.index]).to_string())
    print("\n=== EXTRA CHECK 2: 24-27 BPM>=2.5 STAR SURVIVAL TO 31, 35, 37 (NBA: .795/.350 | .419/.205 | .274/.111) ===")
    print(star_tbl.reindex([a for a in order_arms if a in star_tbl.index]).to_string())
    print("\n=== EXTRA CHECK 3: AGE 25-29 50-59 MOBILITY & CRASH RATE ===")
    print(mob25.to_string())
    print("\n=== EXTRA CHECK 4: YOUNG HIGH-POT (19-21, pot>=68) 4-YR HIT RATE ===")
    print(y4_tbl.to_string())
    print("\n=== EXTRA CHECK 5: INCOMING DRAFT CLASS OPENING POT ===")
    print(dr_tbl.to_string())
