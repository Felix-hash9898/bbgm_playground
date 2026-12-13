"""
PX9r Growth Deep Diagnostic - Part 9:
Deep checks on cloud data:
1. 2018 (10y) & 2026 (20y) & random (20y): OVR full histogram, 50-59 inter-team distribution, FA vs Bench vs Rot
2. 30-38 and 38+ age-by-age survival & retention in random steady-state (PX9r_MAIN vs OLD_MAIN vs PROBEs vs NBA)
3. Representative modern 2026-start & 2018-start micro career examples on PX9r_MAIN (e.g. Jokic, Giannis, Doncic, Tatum, Wembanyama, Curry)
4. 25-29 stability & bust/breakout trade-off (PX9r_MAIN vs PROBE_25_29_OLD vs OLD_MAIN)
"""
import glob, gzip, json
import numpy as np
import pandas as pd

DIAG_DIR = "/tmp/px9r-diag-data"
NBA_PATH = "/tmp/claude-501/s/334024525060/scratchpad/px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet"
nba = pd.read_parquet(NBA_PATH)

files = sorted(glob.glob(f"{DIAG_DIR}/*/full__*.json.gz"))
rows = []
for path in files:
    d = json.load(gzip.open(path))
    arm, mode, start, seed, years = d["arm"], d["mode"], d["start"], d["seed"], d["years"]
    snap_map = {}
    for pid, tid, amt, exp, inj_g in d["openingMarket"]:
        snap_map[(pid, start)] = (tid, amt)
    for sn in d["snapshots"]:
        for pid, tid, amt, exp, inj_g in sn["market"]:
            snap_map[(pid, sn["season"])] = (tid, amt)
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
                "pid": p["pid"], "name": f"{p['firstName']} {p['lastName']}", "srID": p["srID"],
                "season": s, "sim_yr": s - start, "age": s - p["born"], "retiredYear": p["retiredYear"],
                "ovr": rl["ovr"], "pot": rl["pot"], "pos": rl["pos"],
                "tid_snap": tid_snap, "salary": amt,
                "gp": a["gp"], "min": a["min"],
                "mpg": a["min"] / max(1, a["gp"]) if a["gp"] > 0 else 0.0,
                "bpm": a["bpm_w"] / max(1e-9, a["min"]) if a["min"] > 0 else np.nan,
                "spd": rl["spd"], "jmp": rl["jmp"], "endu": rl["endu"], "stre": rl["stre"],
                "oiq": rl["oiq"], "diq": rl["diq"], "tp": rl["tp"],
            })

df = pd.DataFrame(rows).sort_values(["mode", "start", "seed", "arm", "pid", "season"]).reset_index(drop=True)
g = df.groupby(["mode", "start", "seed", "arm", "pid"])
df["has_next"] = g["season"].shift(-1) == df["season"] + 1
df["gp_p1"] = np.where(df["has_next"], g["gp"].shift(-1), 0)
df["mpg_p1"] = np.where(df["has_next"], g["mpg"].shift(-1), 0.0)
df["ovr_p1"] = np.where(df["has_next"], g["ovr"].shift(-1), np.nan)
df["d1_ovr"] = np.where(df["has_next"], df["ovr_p1"] - df["ovr"], np.nan)

print("=== 1. FULL OVR HISTOGRAM IN 2018 (yr5-9) AND RANDOM (yr5-19) ===")
for label, sub in [
    ("2018_yr5_9", df[(df["mode"]=="real") & (df["start"]==2018) & (df["sim_yr"].between(5,9))]),
    ("2026_yr10_19", df[(df["mode"]=="real") & (df["start"]==2026) & (df["sim_yr"].between(10,19)) & (df["arm"].isin(["OLD_MAIN","PX9r_MAIN"]))]),
    ("random_yr5_19", df[(df["mode"]=="random") & (df["sim_yr"].between(5,19)) & (df["arm"].isin(["OLD_MAIN","PX9r_MAIN"]))]),
]:
    s = sub.copy()
    s["oband"] = pd.cut(s["ovr"], [-1, 39, 49, 54, 59, 64, 69, 100], labels=["<40","40-49","50-54","55-59","60-64","65-69","70+"])
    n_ls = s.groupby(["arm", "seed", "season"]).ngroups // s["arm"].nunique()
    tbl = (s.groupby(["arm", "oband"], observed=False).size() / n_ls).unstack("oband").round(1)
    tbl["50-59"] = tbl["50-54"] + tbl["55-59"]
    tbl["TOTAL"] = tbl.drop(columns=["50-59"]).sum(axis=1)
    print(f"-- {label} (per league-season) --")
    print(tbl.to_string())

print("\n=== 2. REGULAR RETENTION P(next yr mpg>=20 & gp>=40) IN RANDOM STEADY-STATE ===")
rd_reg = df[(df["mode"]=="random") & (df["sim_yr"].between(1, 17)) & (df["mpg"]>=25) & (df["gp"]>=40) & (df["arm"].isin(["OLD_MAIN","PX9r_MAIN","PROBE_38_ACCEL","PROBE_25_29_OLD","PROBE_RETIRE_38"]))].copy()
rd_reg["age_b"] = pd.cut(rd_reg["age"], [24, 29, 32, 35, 37, 45], labels=["25-29","30-32","33-35","36-37","38+"])
rd_reg["keep_reg"] = (rd_reg["mpg_p1"] >= 20) & (rd_reg["gp_p1"] >= 40)
print(rd_reg.groupby(["age_b", "arm"], observed=False).agg(n=("keep_reg","count"), keep_reg=("keep_reg","mean")).unstack("arm").round(3).to_string())

print("\n=== 3. 25-29 TRADEOFF CHECK: BUST vs BREAKOUT AT 25-29 (random yr 1-18) ===")
p25 = df[(df["mode"]=="random") & df["has_next"] & (df["age"]+1).between(25, 29) & (df["arm"].isin(["OLD_MAIN","PX9r_MAIN","PROBE_25_29_OLD"]))].copy()
p25["b_t"] = pd.cut(p25["ovr"], [0, 49, 54, 59, 64, 100], labels=["<50","50-54","55-59","60-64","65+"])
print(p25.groupby(["b_t", "arm"], observed=False)["d1_ovr"].agg(
    n="count", mean="mean", sd="std",
    p_flat=lambda x: (x.abs() <= 1).mean(),
    p_drop3=lambda x: (x <= -3).mean(),
    p_gain3=lambda x: (x >= 3).mean(),
).round(3).to_string())

print("\n=== 4. MODERN 2026-START MICRO CASES ON PX9r_MAIN (seed 202637) ===")
m26 = df[(df["mode"]=="real") & (df["start"]==2026) & (df["seed"]==202637) & (df["arm"].isin(["OLD_MAIN","PX9r_MAIN"]))]
# Find top 38+ mpg>=25 players in PX9r_MAIN 2026 seed 202637
top_old = m26[(m26["arm"]=="PX9r_MAIN") & (m26["age"]>=40) & (m26["mpg"]>=25)].sort_values(["age","mpg"], ascending=False)
print("Top 40+ playing >=25 mpg in PX9r_MAIN 2026/202637 (sample 15):")
print(top_old[["name","season","age","ovr","mpg","bpm","spd","jmp","endu","oiq","diq","tp"]].head(15).round(1).to_string(index=False))

for slug in ["jokicni01", "doncilu01", "wembavi01", "curryst01"]:
    sub = m26[m26["srID"]==slug]
    if sub.empty: continue
    print(f"\n--- {sub['name'].iloc[0]} (2026 start, seed 202637) ---")
    for arm in ["OLD_MAIN", "PX9r_MAIN"]:
        print(f"[{arm}]")
        a = sub[sub["arm"]==arm][["season","age","ovr","pot","mpg","bpm","spd","jmp","endu","oiq","diq","tp"]].copy()
        a["mpg"] = a["mpg"].round(1); a["bpm"] = a["bpm"].round(1)
        print(a.to_string(index=False))
