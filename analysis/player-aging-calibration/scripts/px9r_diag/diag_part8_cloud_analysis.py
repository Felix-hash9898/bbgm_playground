"""
PX9r Growth Deep Diagnostic - Part 8:
Analyze all 20 full-engine BBGM cloud runs from run 49126972243:
  1. 2018 (10y): PX9r_MAIN vs OLD_MAIN (with 2018-2025-v1 draft calibration) vs pre-calibration pool_new
  2. 2026 (20y): PX9r_MAIN vs OLD_MAIN (modern start)
  3. random (20y): PX9r_MAIN vs OLD_MAIN (pure steady-state, zero real-to-generated confounder)
  4. Causal probes on 2026 (202637) and random (37):
     PROBE_38_ACCEL, PROBE_RETIRE_38, PROBE_CLIFF_30P, PROBE_25_29_OLD
"""
import glob, gzip, json
import numpy as np
import pandas as pd

DIAG_DIR = "/tmp/px9r-diag-data"
RATINGS14 = ["stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
RATINGS15 = ["hgt"] + RATINGS14

files = sorted(glob.glob(f"{DIAG_DIR}/*/full__*.json.gz"))
print(f"Found {len(files)} full archives")

rows = []
team_rows = []
for path in files:
    d = json.load(gzip.open(path))
    arm, mode, start, seed, years = d["arm"], d["mode"], d["start"], d["seed"], d["years"]
    # map (pid, season) -> tid from snapshots (and openingMarket for season == start)
    snap_map = {}
    for pid, tid, amt, exp, inj_g in d["openingMarket"]:
        snap_map[(pid, start)] = (tid, amt, exp)
    for sn in d["snapshots"]:
        s = sn["season"]
        for pid, tid, amt, exp, inj_g in sn["market"]:
            snap_map[(pid, s)] = (tid, amt, exp)
    for ts in d["teamSeasons"]:
        if start <= ts["season"] < start + years:
            team_rows.append({
                "arm": arm, "mode": mode, "start": start, "seed": seed, "years": years,
                "season": ts["season"], "sim_yr": ts["season"] - start,
                "tid": ts["tid"], "won": ts["won"], "lost": ts["lost"],
                "wpct": ts["won"] / max(1, ts["won"] + ts["lost"]),
                "avgAge": ts.get("avgAge"), "payroll": ts.get("payrollEndOfSeason"),
            })
    for p in d["players"]:
        st = {}
        for s in p["stats"]:
            if s["season"] < start or s["season"] >= start + years:
                continue
            a = st.setdefault(s["season"], {"gp": 0, "min": 0, "bpm_w": 0.0, "ws": 0.0})
            a["gp"] += s.get("gp", 0) or 0
            a["min"] += s.get("min", 0) or 0
            a["ws"] += (s.get("ows", 0) or 0) + (s.get("dws", 0) or 0)
            a["bpm_w"] += ((s.get("obpm", 0) or 0) + (s.get("dbpm", 0) or 0)) * (s.get("min", 0) or 0)
        by_s = {}
        for r in p["ratings"]:
            if start <= r["season"] < start + years:
                by_s.setdefault(r["season"], []).append(r)
        for s, rlist in by_s.items():
            r_first, r_last = rlist[0], rlist[-1]
            tid_snap, amt, exp = snap_map.get((p["pid"], s), (None, 0, 0))
            a = st.get(s, {"gp": 0, "min": 0, "bpm_w": 0.0, "ws": 0.0})
            row = {
                "arm": arm, "mode": mode, "start": start, "seed": seed, "years": years,
                "pid": p["pid"], "name": f"{p['firstName']} {p['lastName']}", "srID": p["srID"],
                "real": p["real"], "season": s, "sim_yr": s - start, "age": s - p["born"],
                "retiredYear": p["retiredYear"],
                "ovr": r_last["ovr"], "ovr_pre": r_first["ovr"], "pot": r_last["pot"], "pos": r_last["pos"],
                "tid_snap": tid_snap, "salary": amt,
                "gp": a["gp"], "min": a["min"],
                "mpg": a["min"] / max(1, a["gp"]) if a["gp"] > 0 else 0.0,
                "bpm": a["bpm_w"] / max(1e-9, a["min"]) if a["min"] > 0 else np.nan,
                "ws": a["ws"],
            }
            for k in RATINGS15:
                row[f"r_{k}"] = r_last[k]
            rows.append(row)

df = pd.DataFrame(rows).sort_values(["mode", "start", "seed", "arm", "pid", "season"]).reset_index(drop=True)
tdf = pd.DataFrame(team_rows)
g = df.groupby(["mode", "start", "seed", "arm", "pid"])
df["next_season"] = g["season"].shift(-1)
df["has_next"] = df["next_season"] == df["season"] + 1
df["next_ovr"] = g["ovr"].shift(-1)
df["d1_ovr"] = np.where(df["has_next"], df["next_ovr"] - df["ovr"], np.nan)
df["age_dev"] = df["age"] + 1
df["retire_next"] = (~df["has_next"]) & (df["retiredYear"] == df["season"])

def summarize_runs(sub, grp_cols):
    d = sub.reset_index(drop=True).copy()
    d["in_50_59"] = d["ovr"].between(50, 59)
    d["in_50_59_fa"] = d["in_50_59"] & (d["tid_snap"] == -1)
    d["in_50_59_ros"] = d["in_50_59"] & (d["tid_snap"] >= 0)
    d["in_50_59_25_29"] = d["in_50_59"] & d["age"].between(25, 29)
    d["in_50_59_30p"] = d["in_50_59"] & (d["age"] >= 30)
    d["in_60p"] = d["ovr"] >= 60
    d["c38_any"] = (d["age"] >= 38) & (d["gp"] > 0)
    d["c38_m15"] = (d["age"] >= 38) & (d["mpg"] >= 15)
    d["c38_m25"] = (d["age"] >= 38) & (d["mpg"] >= 25)
    d["c40_m20"] = (d["age"] >= 40) & (d["mpg"] >= 20)
    d["c42_m20"] = (d["age"] >= 42) & (d["mpg"] >= 20)
    d["min_u22"] = np.where(d["age"] <= 22, d["min"], 0.0)
    d["min_34p"] = np.where(d["age"] >= 34, d["min"], 0.0)
    ls = d.groupby(grp_cols + ["seed", "season"], observed=True).agg(
        n_active=("pid", "count"),
        n_50_59=("in_50_59", "sum"),
        n_50_59_fa=("in_50_59_fa", "sum"),
        n_50_59_ros=("in_50_59_ros", "sum"),
        n_50_59_25_29=("in_50_59_25_29", "sum"),
        n_50_59_30p=("in_50_59_30p", "sum"),
        n_60p=("in_60p", "sum"),
        n38_any=("c38_any", "sum"),
        n38_m15=("c38_m15", "sum"),
        n38_m25=("c38_m25", "sum"),
        n40_m20=("c40_m20", "sum"),
        n42_m20=("c42_m20", "sum"),
        sh_min_u22=("min_u22", lambda x: x.sum() / max(1.0, d.loc[x.index, "min"].sum())),
        sh_min_34p=("min_34p", lambda x: x.sum() / max(1.0, d.loc[x.index, "min"].sum())),
        mean_ovr=("ovr", "mean"),
    ).reset_index()
    return ls.groupby(grp_cols, observed=True).mean(numeric_only=True).round(2)

# Fix lambda index issue by computing min shares directly
def summarize_clean(sub, grp_cols):
    d = sub.reset_index(drop=True).copy()
    d["in_50_59"] = d["ovr"].between(50, 59)
    d["in_50_59_fa"] = d["in_50_59"] & (d["tid_snap"] == -1)
    d["in_50_59_ros"] = d["in_50_59"] & (d["tid_snap"] >= 0)
    d["in_50_59_25_29"] = d["in_50_59"] & d["age"].between(25, 29)
    d["in_50_59_30p"] = d["in_50_59"] & (d["age"] >= 30)
    d["in_60p"] = d["ovr"] >= 60
    d["c38_any"] = (d["age"] >= 38) & (d["gp"] > 0)
    d["c38_m15"] = (d["age"] >= 38) & (d["mpg"] >= 15)
    d["c38_m25"] = (d["age"] >= 38) & (d["mpg"] >= 25)
    d["c40_m20"] = (d["age"] >= 40) & (d["mpg"] >= 20)
    d["c42_m20"] = (d["age"] >= 42) & (d["mpg"] >= 20)
    d["min_u22"] = np.where(d["age"] <= 22, d["min"], 0.0)
    d["min_34p"] = np.where(d["age"] >= 34, d["min"], 0.0)
    ls = d.groupby(grp_cols + ["seed", "season"], observed=True).agg(
        n_active=("pid", "count"),
        n_50_59=("in_50_59", "sum"),
        n_50_59_fa=("in_50_59_fa", "sum"),
        n_50_59_ros=("in_50_59_ros", "sum"),
        n_50_59_25_29=("in_50_59_25_29", "sum"),
        n_50_59_30p=("in_50_59_30p", "sum"),
        n_60p=("in_60p", "sum"),
        n38_any=("c38_any", "sum"),
        n38_m15=("c38_m15", "sum"),
        n38_m25=("c38_m25", "sum"),
        n40_m20=("c40_m20", "sum"),
        n42_m20=("c42_m20", "sum"),
        min_tot=("min", "sum"),
        min_u22=("min_u22", "sum"),
        min_34p=("min_34p", "sum"),
        mean_ovr=("ovr", "mean"),
    ).reset_index()
    ls["sh_u22"] = ls["min_u22"] / ls["min_tot"]
    ls["sh_34p"] = ls["min_34p"] / ls["min_tot"]
    return ls.groupby(grp_cols, observed=True).mean(numeric_only=True).round(3)

print("\n=== 1. CURRENT MAIN TRUTH CHECK: 2018 (10y, with 2018-2025-v1) ===")
s18 = df[(df["mode"] == "real") & (df["start"] == 2018)].copy()
s18["yr_bin"] = pd.cut(s18["sim_yr"], [-1, 0, 4, 9], labels=["yr0", "yr1-4", "yr5-9"])
print(summarize_clean(s18, ["yr_bin", "arm"])[["n_active", "n_50_59", "n_50_59_fa", "n_50_59_25_29", "n_50_59_30p", "n_60p", "n38_m15", "n40_m20", "sh_u22", "sh_34p", "mean_ovr"]].to_string())

print("\n=== 2. CURRENT MAIN TRUTH CHECK: 2026 START (20y, seeds 202637/202659) ===")
s26 = df[(df["mode"] == "real") & (df["start"] == 2026) & (df["arm"].isin(["OLD_MAIN", "PX9r_MAIN"]))].copy()
s26["yr_bin"] = pd.cut(s26["sim_yr"], [-1, 0, 4, 9, 14, 19], labels=["yr0", "yr1-4", "yr5-9", "yr10-14", "yr15-19"])
print(summarize_clean(s26, ["yr_bin", "arm"])[["n_active", "n_50_59", "n_50_59_fa", "n_50_59_25_29", "n_50_59_30p", "n_60p", "n38_m15", "n38_m25", "n40_m20", "n42_m20", "sh_u22", "sh_34p"]].to_string())

print("\n=== 3. PURE RANDOM-PLAYERS STEADY-STATE (20y, seeds 37/59, NO real-to-gen confounder) ===")
srd = df[(df["mode"] == "random") & (df["arm"].isin(["OLD_MAIN", "PX9r_MAIN"]))].copy()
srd["yr_bin"] = pd.cut(srd["sim_yr"], [-1, 0, 4, 9, 14, 19], labels=["yr0", "yr1-4", "yr5-9", "yr10-14", "yr15-19"])
print(summarize_clean(srd, ["yr_bin", "arm"])[["n_active", "n_50_59", "n_50_59_fa", "n_50_59_25_29", "n_50_59_30p", "n_60p", "n38_m15", "n38_m25", "n40_m20", "n42_m20", "sh_u22", "sh_34p", "mean_ovr"]].to_string())

print("\n=== 4. FULL-ENGINE CAUSAL PROBES (yr 5-19, paired seeds: real 2026/202637 & random 2026/37) ===")
p26 = df[(df["mode"] == "real") & (df["start"] == 2026) & (df["seed"] == 202637) & (df["sim_yr"].between(5, 19))]
prd = df[(df["mode"] == "random") & (df["start"] == 2026) & (df["seed"] == 37) & (df["sim_yr"].between(5, 19))]
print("-- REAL 2026 seed 202637 (yr 5-19 avg) --")
print(summarize_clean(p26, ["arm"])[["n_active", "n_50_59", "n_50_59_fa", "n_50_59_25_29", "n_50_59_30p", "n_60p", "n38_m15", "n38_m25", "n40_m20", "n42_m20", "sh_u22", "sh_34p"]].to_string())
print("-- RANDOM 2026 seed 37 (yr 5-19 avg) --")
print(summarize_clean(prd, ["arm"])[["n_active", "n_50_59", "n_50_59_fa", "n_50_59_25_29", "n_50_59_30p", "n_60p", "n38_m15", "n38_m25", "n40_m20", "n42_m20", "sh_u22", "sh_34p"]].to_string())

print("\n=== 5. PROBE DELTA-OVR & PARITY & YOUNG PROTECTION CHECK ===")
# Check 19-24 young protection across probes, and 30-37 & 38+ d1_ovr, plus team win% sd
tr = df[df["has_next"] & ((df["seed"] == 202637) | (df["seed"] == 37))].copy()
tr["ab"] = pd.cut(tr["age_dev"], [18, 24, 29, 37, 60], labels=["19-24", "25-29", "30-37", "38+"])
print(tr.groupby(["ab", "arm"], observed=False)["d1_ovr"].agg(["count", "mean", "std", lambda x: (x <= -3).mean(), lambda x: (x <= -4).mean()]).rename(columns={"<lambda_0>": "p_drop3", "<lambda_1>": "p_drop4"}).round(3).to_string())

print("\n-- Team win% SD & 60+ win teams (yr 5-19, paired seeds 202637 & 37) --")
t_sub = tdf[((tdf["seed"] == 202637) | (tdf["seed"] == 37)) & (tdf["sim_yr"].between(5, 19))]
print(t_sub.groupby(["mode", "arm", "season"]).agg(wpct_sd=("wpct", "std"), n60w=("won", lambda x: (x >= 60).sum()), avgAge=("avgAge", "mean")).reset_index().groupby(["mode", "arm"]).mean(numeric_only=True).round(3).to_string())
