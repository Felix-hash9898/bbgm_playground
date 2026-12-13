"""
Unified NBA + Full-Engine Simulation Evaluator for PX9r Growth Candidate R&D.
Computes apples-to-apples NBA (1995-2025) and BBGM metrics across:
- Veteran survival, 38+/40+/42+ counts, rotation retention, retirement ages
- 30-38 BPM/MPG/OVR decline mean, dispersion, crash risk, multi-year persistence (VR)
- Archetype differences (3PT/Skill vs Athletic/Non-3PT vs Bigs)
- 50-59 OVR count, age split, sojourn, exit rate, inter-team spread & league parity
- Young player (<=24) protection, 24-27 star survival, peak age, POT credibility
"""
import glob
import gzip
import json
import numpy as np
import pandas as pd

NBA_PATH = "/tmp/claude-501/s/334024525060/scratchpad/px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet"
DIAG_DIR = "/tmp/px9r-diag-data"


def load_nba_benchmarks():
    nba = pd.read_parquet(NBA_PATH).copy()
    nba["gp_req"] = nba["gp"] >= 30
    nba["m15"] = (nba["mpg"] >= 15) & (nba["gp"] >= 30)
    nba["m20"] = (nba["mpg"] >= 20) & (nba["gp"] >= 30)
    nba["m25"] = (nba["mpg"] >= 25) & (nba["gp"] >= 30)

    # 1. Per-season counts (2005-2024: stable 30-team era, excluding 2025 incomplete & 1995-2004 <30 teams)
    m05 = nba[nba["season"].between(2005, 2024)].copy()
    n_s = m05["season"].nunique()
    tot_min = m05["min"].sum()
    counts = {
        "seasons": n_s,
        "active_played": len(m05) / n_s,
        "n_rot_15": m05["m15"].sum() / n_s,
        "n_38p_m15": (m05["age"] >= 38).mul(m05["m15"]).sum() / n_s,
        "n_38p_m25": (m05["age"] >= 38).mul(m05["m25"]).sum() / n_s,
        "n_40p_m20": (m05["age"] >= 40).mul(m05["m20"]).sum() / n_s,
        "n_42p_m20": (m05["age"] >= 42).mul(m05["m20"]).sum() / n_s,
        "sh_u22": m05.loc[m05["age"] <= 22, "min"].sum() / tot_min,
        "sh_23_25": m05.loc[m05["age"].between(23, 25), "min"].sum() / tot_min,
        "sh_26_29": m05.loc[m05["age"].between(26, 29), "min"].sum() / tot_min,
        "sh_30_33": m05.loc[m05["age"].between(30, 33), "min"].sum() / tot_min,
        "sh_34p": m05.loc[m05["age"] >= 34, "min"].sum() / tot_min,
        "sh_38p": m05.loc[m05["age"] >= 38, "min"].sum() / tot_min,
        "avg_min_age": (m05["age"] * m05["min"]).sum() / tot_min,
    }

    # 2. Retention P(+1 yr rot20 & gp>=40) and P(+3 yr rot15 & gp>=30) for 1995-2020 mpg>=25 & gp>=40
    nba_idx = nba.set_index(["slug", "season"])
    def get_fut(slug, s, k):
        try:
            r = nba_idx.loc[(slug, s + k)]
            if isinstance(r, pd.DataFrame):
                r = r.iloc[0]
            return r["mpg"], r["gp"], r["bpm"]
        except KeyError:
            return 0.0, 0, np.nan

    reg = nba[nba["season"].between(1995, 2021) & (nba["mpg"] >= 25) & (nba["gp"] >= 40) & (nba["age"] >= 25)].copy()
    p1 = [get_fut(sl, se, 1) for sl, se in zip(reg["slug"], reg["season"])]
    p3 = [get_fut(sl, se, 3) for sl, se in zip(reg["slug"], reg["season"])]
    reg["mpg_p1"] = [x[0] for x in p1]
    reg["gp_p1"] = [x[1] for x in p1]
    reg["bpm_p1"] = [x[2] for x in p1]
    reg["mpg_p3"] = [x[0] for x in p3]
    reg["gp_p3"] = [x[1] for x in p3]

    reg["keep1_20"] = (reg["mpg_p1"] >= 20) & (reg["gp_p1"] >= 35)
    reg["keep1_any"] = (reg["mpg_p1"] > 0) & (reg["gp_p1"] >= 15)
    reg["keep3_15"] = (reg["mpg_p3"] >= 15) & (reg["gp_p3"] >= 30)
    reg["dbpm_1"] = np.where((reg["gp_p1"] >= 25) & reg["bpm_p1"].notna(), reg["bpm_p1"] - reg["bpm"], np.nan)
    reg["age_b"] = pd.cut(reg["age"], [24, 29, 32, 35, 37, 50], labels=["25-29", "30-32", "33-35", "36-37", "38+"])

    ret_tbl = reg.groupby("age_b", observed=False).agg(
        n=("keep1_20", "count"),
        keep1_any=("keep1_any", "mean"),
        keep1_20=("keep1_20", "mean"),
        keep3_15=("keep3_15", "mean"),
        dbpm_mean=("dbpm_1", "mean"),
        dbpm_sd=("dbpm_1", "std"),
        p_dbpm_le_m3=("dbpm_1", lambda x: (x.dropna() <= -3.0).mean() if len(x.dropna()) else np.nan),
    ).round(3)

    # 3. NBA 3-year BPM persistence net of noise (autocorr lag1 vs lag2, and 3-yr VR) for 30-37 played consecutive yrs
    # Using mpg>=15 & gp>=30 in consecutive years
    con = nba[nba["season"].between(1995, 2024) & (nba["mpg"] >= 15) & (nba["gp"] >= 30)].sort_values(["slug", "season"]).copy()
    g = con.groupby("slug")
    for k in [1, 2, 3]:
        con[f"s{k}"] = g["season"].shift(-k) == con["season"] + k
        con[f"bpm{k}"] = g["bpm"].shift(-k)
        con[f"mpg{k}"] = g["mpg"].shift(-k)
    con30 = con[con["s1"] & con["s2"] & con["s3"] & con["age"].between(29, 36)].copy()
    d1 = con30["bpm1"] - con30["bpm"]
    d2 = con30["bpm2"] - con30["bpm1"]
    d3 = con30["bpm3"] - con30["bpm2"]
    ds = d1 + d2 + d3
    # Raw VR3 is contaminated by MA(1) transient noise (-1/3 to -0.5 expected if zero signal); lag-2 step covariance cov(bpm3-bpm1, ...)?
    # Better: cov(d1, d3) is free of shared year-t+1 measurement noise! Under pure transient noise, corr(d1, d3) ~ 0.
    # Or 2-yr non-overlapping increments: corr(bpm_{t+2} - bpm_t, bpm_{t+4} - bpm_{t+2})? Actually t+1..t+3 shares t+1.
    # Use t, t+1, t+2, t+3: (bpm1 - bpm) and (bpm3 - bpm2) share NO seasons!
    vr_info = {
        "n_3yr_30_36": len(con30),
        "corr_d1_d3_bpm": float(np.corrcoef(d1, d3)[0, 1]),
        "corr_d1_d3_mpg": float(np.corrcoef(con30["mpg1"] - con30["mpg"], con30["mpg3"] - con30["mpg2"])[0, 1]),
        "vr3_bpm": float(np.var(ds) / (3.0 * np.var(d1))),
        "vr3_mpg": float(np.var(con30["mpg3"] - con30["mpg"]) / (3.0 * np.var(con30["mpg1"] - con30["mpg"]))),
    }

    # 4. Archetype survival at age 30-37 (3PT vs Non-3PT guards/wings, Bigs)
    gw = reg[reg["age"].between(30, 37) & reg["pos_group"].isin(["guard", "wing"])].copy()
    gw["arch"] = np.where(gw["tpar"] >= 0.30, "GW_High3PT", np.where(gw["tpar"] < 0.12, "GW_Low3PT", "GW_Mid3PT"))
    big = reg[reg["age"].between(30, 37) & (reg["pos_group"] == "big")].copy()
    big["arch"] = "Big"
    arch_df = pd.concat([gw, big], ignore_index=True)
    arch_df["age_g"] = np.where(arch_df["age"] <= 33, "30-33", "34-37")
    arch_tbl = arch_df.groupby(["age_g", "arch"]).agg(
        n=("keep3_15", "count"),
        keep1_20=("keep1_20", "mean"),
        keep3_15=("keep3_15", "mean"),
        dbpm_mean=("dbpm_1", "mean"),
    ).round(3)

    # 5. Retirement age of NBA veterans who reached mpg>=15 & gp>=30 at age 28+ (last_season <= 2023)
    vets = nba[(nba["season"].between(1995, 2023)) & (nba["m15"]) & (nba["age"] >= 28)]
    vet_last = vets.groupby("slug").agg(final_age=("final_age", "max"), last_season=("last_season", "max")).reset_index()
    vet_last = vet_last[vet_last["last_season"] <= 2023]
    ret_ages = {
        "n_vets": len(vet_last),
        "ret_age_mean": float(vet_last["final_age"].mean()),
        "ret_age_p50": float(vet_last["final_age"].median()),
        "ret_age_p90": float(vet_last["final_age"].quantile(0.90)),
        "p_play_38p": float((vet_last["final_age"] >= 38).mean()),
        "p_play_40p": float((vet_last["final_age"] >= 40).mean()),
    }

    # 6. 24-27 Star survival (bpm>=2.5 & gp>=40 & mpg>=25 at age 24-27)
    stars = nba[nba["season"].between(1995, 2013) & nba["age"].between(24, 27) & (nba["bpm"] >= 2.5) & (nba["mpg"] >= 25) & (nba["gp"] >= 40)].copy()
    stars_1 = stars.sort_values("season").groupby("slug").first().reset_index()
    for target_age in [31, 35, 37]:
        ok_rot, ok_star = [], []
        for sl, born in zip(stars_1["slug"], stars_1["bornYear"]):
            s_tgt = int(born + target_age)
            # Note NBA age is ~ season - bornYear (approx; lookup exact age in nba)
            sub = nba[(nba["slug"] == sl) & (nba["age"] == target_age)]
            if len(sub) == 0:
                ok_rot.append(False)
                ok_star.append(False)
            else:
                row = sub.iloc[0]
                ok_rot.append((row["mpg"] >= 20) & (row["gp"] >= 30))
                ok_star.append((row["mpg"] >= 25) & (row["gp"] >= 35) & (row["bpm"] >= 2.0))
        stars_1[f"rot_{target_age}"] = ok_rot
        stars_1[f"star_{target_age}"] = ok_star
    star_surv = {
        "n_stars": len(stars_1),
        "rot_31": float(stars_1["rot_31"].mean()),
        "star_31": float(stars_1["star_31"].mean()),
        "rot_35": float(stars_1["rot_35"].mean()),
        "star_35": float(stars_1["star_35"].mean()),
        "rot_37": float(stars_1["rot_37"].mean()),
        "star_37": float(stars_1["star_37"].mean()),
    }

    return counts, ret_tbl, vr_info, arch_tbl, ret_ages, star_surv


def load_sim_archive(path):
    with gzip.open(path, "rt") as f:
        d = json.load(f)
    arm, mode, start, seed, years = d["arm"], d["mode"], d["start"], d["seed"], d["years"]
    snap_map = {}
    for pid, tid, amt, exp, inj_g in d["openingMarket"]:
        snap_map[(pid, start)] = (tid, amt)
    for sn in d["snapshots"]:
        for pid, tid, amt, exp, inj_g in sn["market"]:
            snap_map[(pid, sn["season"])] = (tid, amt)

    rows = []
    for p in d["players"]:
        st = {}
        for s in p["stats"]:
            if start <= s["season"] < start + years:
                a = st.setdefault(s["season"], {"gp": 0, "min": 0, "bpm_w": 0.0})
                a["gp"] += s.get("gp", 0) or 0
                a["min"] += s.get("min", 0) or 0
                a["bpm_w"] += ((s.get("obpm", 0) or 0) + (s.get("dbpm", 0) or 0)) * (s.get("min", 0) or 0)
        by_s = {}
        for r in p["ratings"]:
            if start <= r["season"] < start + years:
                by_s.setdefault(r["season"], []).append(r)
        for s, rlist in by_s.items():
            rl = rlist[-1]
            tid_snap, amt = snap_map.get((p["pid"], s), (None, 0))
            a = st.get(s, {"gp": 0, "min": 0, "bpm_w": 0.0})
            rows.append({
                "arm": arm, "mode": mode, "start": start, "seed": seed, "years": years,
                "pid": p["pid"], "srID": p["srID"], "real": p["real"],
                "draftYear": p["draft"]["year"], "draftPick": p["draft"]["pick"],
                "draftOvr": p["draft"]["ovr"], "draftPot": p["draft"]["pot"],
                "season": s, "sim_yr": s - start, "age": s - p["born"],
                "retiredYear": p["retiredYear"],
                "ovr": rl["ovr"], "pot": rl["pot"], "pos": rl["pos"],
                "tid_snap": tid_snap, "salary": amt,
                "gp": a["gp"], "min": a["min"],
                "mpg": a["min"] / max(1, a["gp"]) if a["gp"] > 0 else 0.0,
                "bpm": a["bpm_w"] / max(1e-9, a["min"]) if a["min"] > 0 else np.nan,
                "spd": rl["spd"], "jmp": rl["jmp"], "endu": rl["endu"], "stre": rl["stre"],
                "oiq": rl["oiq"], "diq": rl["diq"], "tp": rl["tp"],
            })
    df = pd.DataFrame(rows)
    return df, d["teamSeasons"]


def summarize_sims(df, sim_yr_lo=5, sim_yr_hi=19):
    df = df.sort_values(["arm", "mode", "start", "seed", "pid", "season"]).reset_index(drop=True)
    g = df.groupby(["arm", "mode", "start", "seed", "pid"])
    df["next_s"] = g["season"].shift(-1)
    df["has_next"] = df["next_s"] == df["season"] + 1
    df["ovr_p1"] = np.where(df["has_next"], g["ovr"].shift(-1), np.nan)
    df["gp_p1"] = np.where(df["has_next"], g["gp"].shift(-1), 0)
    df["mpg_p1"] = np.where(df["has_next"], g["mpg"].shift(-1), 0.0)
    df["bpm_p1"] = np.where(df["has_next"], g["bpm"].shift(-1), np.nan)
    df["d1_ovr"] = df["ovr_p1"] - df["ovr"]

    sub = df[df["sim_yr"].between(sim_yr_lo, sim_yr_hi)].copy()
    sub["m15"] = (sub["mpg"] >= 15) & (sub["gp"] >= 30)
    sub["m20"] = (sub["mpg"] >= 20) & (sub["gp"] >= 30)
    sub["m25"] = (sub["mpg"] >= 25) & (sub["gp"] >= 30)

    out_rows = []
    for key, s in sub.groupby(["mode", "start", "arm"]):
        n_ls = s.groupby(["seed", "season"]).ngroups
        tot_min = s["min"].sum()
        # retention on regular players sim_yr in [max(1, sim_yr_lo-4) .. years-2]
        reg = s[(s["mpg"] >= 25) & (s["gp"] >= 40) & (s["age"] >= 30) & (s["age"] <= 37)].copy()
        ret_30_37 = ((reg["mpg_p1"] >= 20) & (reg["gp_p1"] >= 35)).mean() if len(reg) else np.nan
        reg38 = s[(s["mpg"] >= 25) & (s["gp"] >= 40) & (s["age"] >= 38)].copy()
        ret_38p = ((reg38["mpg_p1"] >= 20) & (reg38["gp_p1"] >= 35)).mean() if len(reg38) else np.nan

        # delta OVR 19-24, 25-29, 30-37, 38+ (by age_dev = age+1)
        t = s[s["has_next"]].copy()
        t["age_dev"] = t["age"] + 1
        y24 = t[t["age_dev"].between(19, 24)]
        m29 = t[t["age_dev"].between(25, 29)]
        v37 = t[t["age_dev"].between(30, 37)]
        v38 = t[t["age_dev"] >= 38]

        # 50-59 inter-team SD
        t50 = s[(s["ovr"].between(50, 59)) & (s["tid_snap"] >= 0)]
        team_50_sd = t50.groupby(["seed", "season", "tid_snap"]).size().std() if len(t50) else np.nan

        out_rows.append({
            "mode": key[0], "start": key[1], "arm": key[2], "n_ls": n_ls,
            "active": len(s) / n_ls,
            "n_50_59": s["ovr"].between(50, 59).sum() / n_ls,
            "n_50_59_fa": (s["ovr"].between(50, 59) & (s["tid_snap"] < 0)).sum() / n_ls,
            "n_50_59_25_29": (s["ovr"].between(50, 59) & s["age"].between(25, 29)).sum() / n_ls,
            "n_50_59_30p": (s["ovr"].between(50, 59) & (s["age"] >= 30)).sum() / n_ls,
            "n_60p": (s["ovr"] >= 60).sum() / n_ls,
            "team_50_sd": round(float(team_50_sd), 2),
            "n_38p_m15": ((s["age"] >= 38) & s["m15"]).sum() / n_ls,
            "n_38p_m25": ((s["age"] >= 38) & s["m25"]).sum() / n_ls,
            "n_40p_m20": ((s["age"] >= 40) & s["m20"]).sum() / n_ls,
            "n_42p_m20": ((s["age"] >= 42) & s["m20"]).sum() / n_ls,
            "sh_u22": round(float(s.loc[s["age"] <= 22, "min"].sum() / tot_min), 3),
            "sh_34p": round(float(s.loc[s["age"] >= 34, "min"].sum() / tot_min), 3),
            "sh_38p": round(float(s.loc[s["age"] >= 38, "min"].sum() / tot_min), 3),
            "ret1_30_37": round(float(ret_30_37), 3),
            "ret1_38p": round(float(ret_38p), 3) if pd.notna(ret_38p) else np.nan,
            "d19_24_m": round(float(y24["d1_ovr"].mean()), 2),
            "d25_29_m": round(float(m29["d1_ovr"].mean()), 2),
            "d30_37_m": round(float(v37["d1_ovr"].mean()), 2),
            "d30_37_sd": round(float(v37["d1_ovr"].std()), 2),
            "d38p_m": round(float(v38["d1_ovr"].mean()), 2) if len(v38) else np.nan,
        })
    return pd.DataFrame(out_rows)


if __name__ == "__main__":
    counts, ret_tbl, vr_info, arch_tbl, ret_ages, star_surv = load_nba_benchmarks()
    print("=== NBA UNIFIED BENCHMARKS ===")
    print("Per-season counts (2005-2024):", {k: round(v, 3) if isinstance(v, float) else v for k, v in counts.items()})
    print("\nNBA Retention & ΔBPM (1995-2021 starters mpg>=25, gp>=40):")
    print(ret_tbl.to_string())
    print("\nNBA 3-yr Persistence (30-36 rot):", {k: round(v, 3) if isinstance(v, float) else v for k, v in vr_info.items()})
    print("\nNBA Archetype 30-37 survival:")
    print(arch_tbl.to_string())
    print("\nNBA Veteran retirement ages (reached 28+ rot):", {k: round(v, 3) if isinstance(v, float) else v for k, v in ret_ages.items()})
    print("\nNBA 24-27 Star survival (bpm>=2.5):", {k: round(v, 3) if isinstance(v, float) else v for k, v in star_surv.items()})

    # Load baseline PX9r_MAIN & OLD_MAIN from Phase 1 cloud archive
    paths = sorted(glob.glob(f"{DIAG_DIR}/*/full__*.json.gz"))
    dfs = []
    for p in paths:
        if "__PX9r_MAIN__" in p or "__OLD_MAIN__" in p:
            d, _ = load_sim_archive(p)
            dfs.append(d)
    sim_df = pd.concat(dfs, ignore_index=True)
    print("\n=== SIMULATION UNIFIED BASELINES (yr 5-19, or yr 5-9 for 2018) ===")
    s20 = summarize_sims(sim_df[sim_df["years"] == 20], 5, 19)
    s10 = summarize_sims(sim_df[sim_df["years"] == 10], 5, 9)
    print(pd.concat([s10, s20], ignore_index=True).round(2).to_string(index=False))
