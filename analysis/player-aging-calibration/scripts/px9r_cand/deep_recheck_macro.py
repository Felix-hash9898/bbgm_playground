"""
Deep Macro Re-Audit on ALL 80 Existing Archives (Phase 1 + Batches 1-3):
1. Per-archive and per-year OVR histograms (<40..70+)
2. Age x OVR band decomposition (exact source of 50-59 bloat & 60+ talent loss)
3. 50-59 Inflow / Outflow / Breakthrough / Uncensored Sojourn by age band
4. Unified, censoring-free Career Endpoint metrics across ALL arms (including v2) & NBA
"""
import glob
import gzip
import json
import os
import sys
import numpy as np
import pandas as pd

DIRS = ("/tmp/px9r-diag-data", "/tmp/px9r-cand-data", "/tmp/px9r-cand2-data", "/tmp/px9r-cand3-data")
NBA_PATH = "/tmp/claude-501/s/334024525060/scratchpad/px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet"

ALL_ARMS = [
    "PX9r_MAIN", "OLD_MAIN",
    "A1_phys", "A2_skill", "A3_combo", "B_only",
    "AB_S1", "AB_S2", "AB_S3", "AB_S3v2",
    "AB_P1", "AB_P2", "AB_P2_iid", "AB_P2v2",
    "ABC_26_bal",
]


def load_light_all():
    rows = []
    seen = set()
    for ddir in DIRS:
        if not os.path.exists(ddir):
            continue
        for p in sorted(glob.glob(f"{ddir}/*/full__*.json.gz")):
            bn = os.path.basename(p)
            if bn in seen:
                continue
            seen.add(bn)
            with gzip.open(p, "rt") as f:
                d = json.load(f)
            arm, mode, start, seed, years = d["arm"], d["mode"], d["start"], d["seed"], d["years"]
            snap_map = {pid: tid for pid, tid, *_ in d["openingMarket"]}
            # map (pid, season)
            s_tid = {(pid, start): tid for pid, tid, *_ in d["openingMarket"]}
            for sn in d["snapshots"]:
                for pid, tid, *_ in sn["market"]:
                    s_tid[(pid, sn["season"])] = tid
            for pl in d["players"]:
                st = {}
                for s in pl["stats"]:
                    sy = s["season"]
                    if start <= sy < start + years and not s.get("playoffs"):
                        a = st.setdefault(sy, {"gp": 0, "min": 0.0, "bpm_w": 0.0})
                        mn = float(s.get("min", 0) or 0)
                        a["gp"] += int(s.get("gp", 0) or 0)
                        a["min"] += mn
                        a["bpm_w"] += ((s.get("obpm", 0) or 0) + (s.get("dbpm", 0) or 0)) * mn
                by_s = {}
                for r in pl["ratings"]:
                    if start <= r["season"] < start + years:
                        by_s.setdefault(r["season"], []).append(r)
                for sy, rlist in by_s.items():
                    rl = rlist[-1]
                    a = st.get(sy, {"gp": 0, "min": 0.0, "bpm_w": 0.0})
                    gp = a["gp"]
                    mn = a["min"]
                    rows.append({
                        "arm": arm, "mode": mode, "start": start, "seed": seed, "years": years,
                        "pid": pl["pid"], "season": sy, "sim_yr": sy - start,
                        "age": sy - pl["born"],
                        "ret_age": (pl["retiredYear"] - pl["born"]) if pl["retiredYear"] is not None else np.nan,
                        "retiredYear": pl["retiredYear"],
                        "ovr": rl["ovr"], "pot": rl["pot"], "pos": rl["pos"],
                        "tid_snap": s_tid.get((pl["pid"], sy), -1),
                        "gp": gp, "min": mn,
                        "mpg": mn / max(1, gp) if gp > 0 else 0.0,
                        "bpm": a["bpm_w"] / mn if mn > 0 else np.nan,
                    })
    df = pd.DataFrame(rows)
    return df


def main():
    df = load_light_all()
    nba = pd.read_parquet(NBA_PATH)
    n_arch = df.groupby(["arm", "mode", "start", "seed"]).ngroups
    print(f"Loaded {n_arch} unique archives, {len(df)} player-seasons.")

    df = df.sort_values(["arm", "mode", "start", "seed", "pid", "season"]).reset_index(drop=True)
    g = df.groupby(["arm", "mode", "start", "seed", "pid"])
    df["s1"] = g["season"].shift(-1) == df["season"] + 1
    df["ovr1"] = np.where(df["s1"], g["ovr"].shift(-1), np.nan)
    df["s_prev"] = g["season"].shift(1) == df["season"] - 1
    df["ovr_prev"] = np.where(df["s_prev"], g["ovr"].shift(1), np.nan)

    # 1. Exact paired 3-cell macro audit (202637, 202673, random 37) for ALL key arms incl v2
    cells3 = [("real", 2026, 202637), ("real", 2026, 202673), ("random", 2026, 37)]
    m3 = pd.Series(False, index=df.index)
    for mo, st, sd in cells3:
        m3 |= (df["mode"] == mo) & (df["start"] == st) & (df["seed"] == sd)
    s3 = df[m3 & df["sim_yr"].between(5, 19)].copy()

    print("\n=== 1. PER-ARCHIVE & MEAN FULL OVR HISTOGRAM (yr 5-19, matched 3 cells: 202637, 202673, random 37) ===")
    s3["oband"] = pd.cut(s3["ovr"], [-1, 39, 44, 49, 54, 59, 64, 69, 100],
                         labels=["<40", "40-44", "45-49", "50-54", "55-59", "60-64", "65-69", "70+"])
    arms_3 = [a for a in ["PX9r_MAIN", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2_iid", "AB_P2v2", "ABC_26_bal"] if a in s3["arm"].unique()]
    # 3 cells * 15 yrs = 45 league-seasons
    h_tbl = (s3[s3["arm"].isin(arms_3)].groupby(["arm", "oband"], observed=False).size() / 45.0).unstack("oband").reindex(arms_3)
    h_tbl["50-59"] = h_tbl["50-54"] + h_tbl["55-59"]
    h_tbl["60+"] = h_tbl["60-64"] + h_tbl["65-69"] + h_tbl["70+"]
    h_tbl["TOTAL"] = h_tbl[["<40", "40-44", "45-49", "50-54", "55-59", "60-64", "65-69", "70+"]].sum(axis=1)
    print(h_tbl.round(1).to_string())

    # Check single paired cell 202637 + random 37 (which ALSO has OLD_MAIN, A1, A2, A3, B_only!)
    cells2 = [("real", 2026, 202637), ("random", 2026, 37)]
    m2 = pd.Series(False, index=df.index)
    for mo, st, sd in cells2:
        m2 |= (df["mode"] == mo) & (df["start"] == st) & (df["seed"] == sd)
    s2 = df[m2 & df["sim_yr"].between(5, 19)].copy()
    s2["oband"] = pd.cut(s2["ovr"], [-1, 39, 44, 49, 54, 59, 64, 69, 100],
                         labels=["<40", "40-44", "45-49", "50-54", "55-59", "60-64", "65-69", "70+"])
    print("\n=== 1B. ALL-ARM OVR HISTOGRAM ON MATCHED 2 CELLS (202637 + random 37, yr 5-19, per ls) ===")
    h2 = (s2[s2["arm"].isin(ALL_ARMS)].groupby(["arm", "oband"], observed=False).size() / 30.0).unstack("oband").reindex([a for a in ALL_ARMS if a in s2["arm"].unique()])
    h2["50-59"] = h2["50-54"] + h2["55-59"]
    h2["60+"] = h2["60-64"] + h2["65-69"] + h2["70+"]
    print(h2.round(1).to_string())

    # Year-by-year trajectory of n_50_59 and n_60p (sim_yr 0..19) on real 202637
    print("\n=== 1C. YEAR-BY-YEAR DRIFT ON REAL 202637 (n_50_59 / n_60p / n_65p) ===")
    y26 = df[(df["mode"] == "real") & (df["start"] == 2026) & (df["seed"] == 202637) & df["arm"].isin(["PX9r_MAIN", "OLD_MAIN", "A3_combo", "B_only", "AB_S3v2", "AB_P2v2", "ABC_26_bal"])]
    yr_sel = y26[y26["sim_yr"].isin([0, 2, 5, 8, 11, 14, 17, 19])].copy()
    print("-- n_50_59 by sim_yr --")
    print(yr_sel[yr_sel["ovr"].between(50, 59)].groupby(["arm", "sim_yr"]).size().unstack("sim_yr").to_string())
    print("-- n_60p by sim_yr --")
    print(yr_sel[yr_sel["ovr"] >= 60].groupby(["arm", "sim_yr"]).size().unstack("sim_yr").to_string())

    # 2. Age x OVR Matrix -> Exact source of 50-59 bloat AND 60+ talent loss!
    print("\n=== 2. AGE x OVR MATRIX (matched 2 cells: 202637 + random 37, yr 5-19, per ls) ===")
    s2["age_g"] = pd.cut(s2["age"], [0, 22, 24, 29, 33, 37, 60], labels=["<=22", "23-24", "25-29", "30-33", "34-37", "38+"])
    s2["ob4"] = pd.cut(s2["ovr"], [-1, 49, 54, 59, 64, 69, 100], labels=["<=49", "50-54", "55-59", "60-64", "65-69", "70+"])
    cmp_arms = ["PX9r_MAIN", "OLD_MAIN", "A3_combo", "B_only", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2v2", "ABC_26_bal"]
    print("-- 50-59 count by age_g --")
    t50_age = (s2[s2["ovr"].between(50, 59) & s2["arm"].isin(cmp_arms)].groupby(["arm", "age_g"], observed=False).size() / 30.0).unstack("age_g").reindex(cmp_arms)
    t50_age["TOT_50_59"] = t50_age.sum(axis=1)
    print(t50_age.round(1).to_string())
    print("-- 60+ count by age_g (WHERE DO THE 60+ PLAYERS GO?) --")
    t60_age = (s2[(s2["ovr"] >= 60) & s2["arm"].isin(cmp_arms)].groupby(["arm", "age_g"], observed=False).size() / 30.0).unstack("age_g").reindex(cmp_arms)
    t60_age["TOT_60p"] = t60_age.sum(axis=1)
    t60_age["60p_<=33"] = t60_age[["<=22", "23-24", "25-29", "30-33"]].sum(axis=1)
    t60_age["60p_34p"] = t60_age[["34-37", "38+"]].sum(axis=1)
    print(t60_age.round(1).to_string())

    # 3. 50-59 Flow Decomposition (Entry, Exit, Breakthrough, Uncensored Sojourn)
    print("\n=== 3A. 50-59 INFLOW (WHERE DO 50-59 PLAYERS COME FROM PER YEAR, per ls, yr 5-19) ===")
    cur50 = s2[s2["ovr"].between(50, 59) & s2["arm"].isin(cmp_arms)].copy()
    cur50["in_from"] = np.where(~cur50["s_prev"], "new/opening", np.where(cur50["ovr_prev"] < 50, "rise_from_<50", np.where(cur50["ovr_prev"] >= 60, "drop_from_60+", "stay_50-59")))
    in_tbl = (cur50.groupby(["arm", "in_from"]).size() / 30.0).unstack("in_from").reindex(cmp_arms).fillna(0)
    print(in_tbl.round(1).to_string())

    print("\n=== 3B. 50-59 ANNUAL TRANSITION RATES BY AGE GROUP (yr 5-18, matched 2 cells) ===")
    tr50 = df[m2 & df["sim_yr"].between(5, 18) & df["ovr"].between(50, 59) & df["arm"].isin(cmp_arms)].copy()
    tr50["age_g"] = pd.cut(tr50["age"], [0, 24, 29, 33, 37, 60], labels=["<=24", "25-29", "30-33", "34-37", "38+"])
    tr50["stay"] = tr50["s1"] & tr50["ovr1"].between(50, 59)
    tr50["up60"] = tr50["s1"] & (tr50["ovr1"] >= 60)
    tr50["dn49"] = tr50["s1"] & (tr50["ovr1"] <= 49)
    tr50["ret"] = ~tr50["s1"]
    print("-- P(stay 50-59) --")
    print(tr50.groupby(["arm", "age_g"], observed=False)["stay"].mean().unstack("age_g").reindex(cmp_arms).round(3).to_string())
    print("-- P(breakout >=60) --")
    print(tr50.groupby(["arm", "age_g"], observed=False)["up60"].mean().unstack("age_g").reindex(cmp_arms).round(3).to_string())
    print("-- P(fade <=49) --")
    print(tr50.groupby(["arm", "age_g"], observed=False)["dn49"].mean().unstack("age_g").reindex(cmp_arms).round(3).to_string())

    print("\n=== 3C. UNCENSORED 50-59 SOJOURN TIME (players entering 50-59 from <50 or 60+ during sim_yr 1..7, observed 12+ yrs) ===")
    ent = df[m2 & df["sim_yr"].between(1, 7) & df["ovr"].between(50, 59) & df["s_prev"] & (~df["ovr_prev"].between(50, 59)) & df["arm"].isin(cmp_arms)].copy()
    ent["entry_type"] = np.where(ent["ovr_prev"] < 50, "young_rise(<50)", "vet_drop(60+)")
    first_ent = ent.sort_values("season").groupby(["arm", "mode", "seed", "pid"]).first().reset_index()
    # Count total years spent in 50-59 over next 12 seasons
    sub_f = df[m2 & df["arm"].isin(cmp_arms) & df["ovr"].between(50, 59)][["arm", "mode", "seed", "pid", "season"]].merge(
        first_ent[["arm", "mode", "seed", "pid", "season", "entry_type"]].rename(columns={"season": "s_ent"}),
        on=["arm", "mode", "seed", "pid"],
    )
    sub_f = sub_f[sub_f["season"].between(sub_f["s_ent"], sub_f["s_ent"] + 11)]
    soj = sub_f.groupby(["arm", "mode", "seed", "pid", "entry_type"]).size().reset_index(name="yrs_50_59")
    print(soj.groupby(["arm", "entry_type"])["yrs_50_59"].agg(
        n="count", mean="mean", p50="median", p90=lambda x: np.quantile(x, 0.90), p_ge6=lambda x: (x >= 6).mean(), p_ge8=lambda x: (x >= 8).mean()
    ).round(2).to_string())

    # 4. Unified Censoring-Free Career Endpoint Comparison across ALL arms & NBA
    print("\n=== 4. UNIFIED CENSORING-FREE FIXED-COHORT ENDPOINTS (entry age 27-30 rot15 in sim_yr 0..2, 20y sims) ===")
    s2m = df[m2 & df["arm"].isin(cmp_arms)].copy()
    coh = s2m[s2m["sim_yr"].between(0, 2) & s2m["age"].between(27, 30) & (s2m["mpg"] >= 15) & (s2m["gp"] >= 30)].sort_values("season").groupby(["arm", "mode", "seed", "pid"]).first().reset_index()
    last_rot15 = s2m[(s2m["mpg"] >= 15) & (s2m["gp"] >= 30)].groupby(["arm", "mode", "seed", "pid"])["age"].max()
    last_any100 = s2m[s2m["min"] >= 100].groupby(["arm", "mode", "seed", "pid"])["age"].max()
    ret_a = s2m[s2m["ret_age"].notna()].groupby(["arm", "mode", "seed", "pid"])["ret_age"].first()
    coh = coh.set_index(["arm", "mode", "seed", "pid"])
    coh["last_rot15"] = last_rot15; coh["last_rot15"] = coh["last_rot15"].fillna(coh["age"])
    coh["last_any100"] = last_any100; coh["last_any100"] = coh["last_any100"].fillna(coh["age"])
    coh["ret_age_obs"] = ret_a
    coh = coh.reset_index()

    nba_c = nba[nba["season"].between(1995, 2005) & nba["age"].between(27, 30) & (nba["mpg"] >= 15) & (nba["gp"] >= 30)].sort_values("season").groupby("slug").first().reset_index()
    nba_c["last_rot15"] = nba_c["slug"].map(nba[(nba["mpg"] >= 15) & (nba["gp"] >= 30)].groupby("slug")["age"].max()).fillna(nba_c["age"])
    nba_c["last_any100"] = nba_c["slug"].map(nba[nba["min"] >= 100].groupby("slug")["age"].max()).fillna(nba_c["age"])
    nba_c["final_age"] = nba_c["slug"].map(nba.groupby("slug")["age"].max())

    ep_rows = [{
        "arm": "NBA (1995-05)", "n": len(nba_c),
        "rot15_m": round(float(nba_c["last_rot15"].mean()), 2),
        "any100_m": round(float(nba_c["last_any100"].mean()), 2),
        "ret_or_fin": round(float(nba_c["final_age"].mean()), 2),
        "S34_r": round(float((nba_c["last_rot15"] >= 34).mean()), 3),
        "S36_r": round(float((nba_c["last_rot15"] >= 36).mean()), 3),
        "S38_r": round(float((nba_c["last_rot15"] >= 38).mean()), 3),
        "S40_r": round(float((nba_c["last_rot15"] >= 40).mean()), 3),
        "S42_r": round(float((nba_c["last_rot15"] >= 42).mean()), 3),
    }]
    for arm in cmp_arms:
        c = coh[coh["arm"] == arm]
        ep_rows.append({
            "arm": arm, "n": len(c),
            "rot15_m": round(float(c["last_rot15"].mean()), 2),
            "any100_m": round(float(c["last_any100"].mean()), 2),
            "ret_or_fin": round(float(c["ret_age_obs"].mean()), 2) if c["ret_age_obs"].notna().any() else np.nan,
            "S34_r": round(float((c["last_rot15"] >= 34).mean()), 3),
            "S36_r": round(float((c["last_rot15"] >= 36).mean()), 3),
            "S38_r": round(float((c["last_rot15"] >= 38).mean()), 3),
            "S40_r": round(float((c["last_rot15"] >= 40).mean()), 3),
            "S42_r": round(float((c["last_rot15"] >= 42).mean()), 3),
        })
    print(pd.DataFrame(ep_rows).to_string(index=False))


if __name__ == "__main__":
    main()
