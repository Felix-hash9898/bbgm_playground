"""
PX9r Growth Deep Diagnostic - Part 3 (from raw .json.gz archives):
1. Pure growth vs in-season injury drops (first ratings row vs last ratings row of season)
2. Rostered vs Free Agent breakdown of 50-59 OVR pool + Inter-team 50-59 distribution & parity
3. Retirement hazard by age x OVR x FA/Rostered (empirical check of shouldRetire.ts)
4. Joint correlation matrix of 14 attribute changes (30-38, 38+) & archetype stratification
5. Representative paired micro career trajectories (OLD vs PX8k vs PX9r)
"""
import glob, gzip, json
import numpy as np
import pandas as pd

DATA_DIR = "/tmp/claude-501/s/334024525060/scratchpad/data"
RATINGS14 = ["stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
RATINGS15 = ["hgt"] + RATINGS14

# Load matched 20y saves (2011 & 2018, seeds 93 & 97) AND a set of matched 10y saves (2011/2016/2018, seeds 47,63)
# Plus new candidate real 2018 seed 37 & 59
def load_archives(patterns):
    out = []
    for pat in patterns:
        for path in sorted(glob.glob(pat)):
            with gzip.open(path) as f:
                out.append(json.load(f))
    return out

arcs_20y = load_archives([f"{DATA_DIR}/existing/shared__*__201[18]__201[18]9[37]/full__*.json.gz"])
arcs_10y = load_archives([f"{DATA_DIR}/existing/shared__*__201[168]__201[168]47/full__*.json.gz",
                          f"{DATA_DIR}/existing/shared__*__201[168]__201[168]63/full__*.json.gz"])
arcs_new = load_archives([f"{DATA_DIR}/new/real__*__201[168]__201[168]37/full__*.json.gz"])

print(f"Loaded: 20y={len(arcs_20y)}, 10y={len(arcs_10y)}, new_real_37={len(arcs_new)}")

# 1. Pure growth vs injury drops & snapshot roster/FA status (using snapshots[-1] market or player tid at end)
# Note: archive has `snapshots` at each season preseason! snapshots[i] has `season` and `market`: [pid, tid, contractAmount, contractExp, gamesRemaining]
# Let's verify snapshots!
sample_d = arcs_20y[0]
print("Snapshot keys:", sample_d["snapshots"][0].keys(), "len:", len(sample_d["snapshots"]), "seasons:", [s["season"] for s in sample_d["snapshots"][:5]])

def build_preseason_and_market(arcs):
    rows = []
    team_rows = []
    for d in arcs:
        arm, start, seed, years = d["arm"], d["start"], d["seed"], d["years"]
        # map (pid, season) -> tid from snapshots (snapshot is taken at preseason of `season`!)
        snap_map = {}
        for sn in d["snapshots"]:
            s = sn["season"]
            for pid, tid, amt, exp, inj_g in sn["market"]:
                snap_map[(pid, s)] = (tid, amt, exp)
        # team records
        wins_map = {}
        for ts in d["teamSeasons"]:
            if start <= ts["season"] < start + years:
                wins_map[(ts["tid"], ts["season"])] = ts["won"] / max(1, ts["won"] + ts["lost"])
        # stats map (gp, min, ws, bpm)
        for p in d["players"]:
            st = {}
            for s in p["stats"]:
                if s["season"] < start:
                    continue
                a = st.setdefault(s["season"], {"gp": 0, "min": 0, "ws": 0.0, "bpm_w": 0.0})
                a["gp"] += s.get("gp", 0) or 0
                a["min"] += s.get("min", 0) or 0
                a["ws"] += (s.get("ows", 0) or 0) + (s.get("dws", 0) or 0)
                a["bpm_w"] += ((s.get("obpm", 0) or 0) + (s.get("dbpm", 0) or 0)) * (s.get("min", 0) or 0)
            # group ratings rows by season: first = preseason (post-growth), last = post-injury
            by_s = {}
            for r in p["ratings"]:
                by_s.setdefault(r["season"], []).append(r)
            inj_drop_by_s = {}
            for inj in p.get("injuries", []):
                inj_drop_by_s[inj["season"]] = inj_drop_by_s.get(inj["season"], 0) + (inj.get("ovrDrop", 0) or 0)
            max_ovr_so_far = 0
            for s in sorted(by_s.keys()):
                if s < start or s >= start + years:
                    continue
                r_first = by_s[s][0]
                r_last = by_s[s][-1]
                max_ovr_so_far = max(max_ovr_so_far, r_first["ovr"])
                tid_snap, amt, exp = snap_map.get((p["pid"], s), (None, 0, 0))
                a = st.get(s, {"gp": 0, "min": 0, "ws": 0.0, "bpm_w": 0.0})
                row = {
                    "arm": arm, "start": start, "seed": seed, "years": years,
                    "pid": p["pid"], "name": f"{p['firstName']} {p['lastName']}", "srID": p["srID"],
                    "real": p["real"], "season": s, "sim_yr": s - start,
                    "age": s - p["born"], "retiredYear": p["retiredYear"],
                    "ovr_pre": r_first["ovr"], "ovr_end": r_last["ovr"],
                    "max_ovr_pre": max_ovr_so_far,
                    "inj_drop": inj_drop_by_s.get(s, 0),
                    "pos": r_first["pos"],
                    "tid_snap": tid_snap, "salary": amt, "exp": exp,
                    "gp": a["gp"], "min": a["min"],
                    "mpg": a["min"] / max(1, a["gp"]) if a["gp"] > 0 else 0.0,
                    "ws": a["ws"],
                    "bpm": a["bpm_w"] / max(1e-9, a["min"]) if a["min"] > 0 else np.nan,
                }
                for k in RATINGS15:
                    row[f"pre_{k}"] = r_first[k]
                    row[f"end_{k}"] = r_last[k]
                rows.append(row)
    df = pd.DataFrame(rows)
    df = df.sort_values(["arm", "start", "seed", "pid", "season"]).reset_index(drop=True)
    g = df.groupby(["arm", "start", "seed", "pid"])
    df["next_season"] = g["season"].shift(-1)
    df["has_next"] = df["next_season"] == df["season"] + 1
    df["next_ovr_pre"] = g["ovr_pre"].shift(-1)
    df["next_ovr_end"] = g["ovr_end"].shift(-1)
    df["pure_d_ovr"] = np.where(df["has_next"], df["next_ovr_pre"] - df["ovr_end"], np.nan)
    df["tot_d_ovr"] = np.where(df["has_next"], df["next_ovr_end"] - df["ovr_end"], np.nan)
    for k in RATINGS14:
        df[f"pure_d_{k}"] = np.where(df["has_next"], g[f"pre_{k}"].shift(-1) - df[f"end_{k}"], np.nan)
    df["age_dev"] = df["age"] + 1
    df["retired_after_s"] = (~df["has_next"]) & (df["retiredYear"] == df["season"])
    return df

df20 = build_preseason_and_market(arcs_20y)
print(f"Built df20: {df20.shape}")

print("\n=== 1. PURE GROWTH vs IN-SEASON INJURY CONTRIBUTION TO DELTA OVR (20y matched) ===")
tr20 = df20[df20["has_next"] & (df20["sim_yr"] >= 0)].copy()
tr20["age_bin"] = pd.cut(tr20["age_dev"], [18, 24, 29, 33, 37, 60], labels=["19-24", "25-29", "30-33", "34-37", "38+"])
inj_summary = tr20.groupby(["age_bin", "arm"], observed=False).agg(
    n=("pure_d_ovr", "count"),
    pure_mean=("pure_d_ovr", "mean"),
    pure_sd=("pure_d_ovr", "std"),
    pure_p_drop4=("pure_d_ovr", lambda x: (x <= -4).mean()),
    tot_mean=("tot_d_ovr", "mean"),
    tot_sd=("tot_d_ovr", "std"),
    tot_p_drop4=("tot_d_ovr", lambda x: (x <= -4).mean()),
    next_inj_drop_mean=("inj_drop", lambda x: tr20.loc[x.index, "inj_drop"].mean()),
).round(3)
print(inj_summary.to_string())

print("\n=== 2. 50-59 OVR POOL: ROSTERED vs FREE AGENT & INTER-TEAM DISTRIBUTION (20y matched, yr 5..19) ===")
sub20 = df20[df20["sim_yr"].between(5, 19)].copy()
sub20["status"] = np.where(sub20["tid_snap"] >= 0,
                           np.where(sub20["mpg"] >= 15, "Roster_Rot15+",
                                    np.where(sub20["gp"] > 0, "Roster_Bench(<15m)", "Roster_DNP")),
                           np.where(sub20["tid_snap"] == -1, "FreeAgent", "Unknown"))
p50_st = sub20[sub20["ovr_end"].between(50, 59)]
# counts per league-season (4 leagues * 15 seasons = 60 league-seasons per arm)
st_tbl = p50_st.groupby(["arm", "status"]).size().unstack("status").fillna(0) / 60.0
st_tbl["TOTAL_50_59"] = st_tbl.sum(axis=1)
print("Per league-season 50-59 OVR breakdown by roster/FA status (20y yr5-19):")
print(st_tbl.round(2).to_string())

# Inter-team distribution of 50-59 OVR rostered players (tid_snap >= 0)
ros50 = sub20[(sub20["tid_snap"] >= 0) & (sub20["ovr_end"].between(50, 59))]
team_cnt = ros50.groupby(["arm", "start", "seed", "season", "tid_snap"]).size().reset_index(name="n50_59")
# Include teams with 0 if any, across all 30 teams
print("Per-team 50-59 OVR rostered player count stats (20y yr5-19):")
print(team_cnt.groupby("arm")["n50_59"].agg(["mean", "std", "min", lambda x: x.quantile(0.25), "median", lambda x: x.quantile(0.75), "max"]).rename(columns={"<lambda_0>": "p25", "<lambda_1>": "p75"}).round(2).to_string())

# Same for yr 5-9 in 10y archives (6 matched cells)
df10 = build_preseason_and_market(arcs_10y)
sub10 = df10[df10["sim_yr"].between(5, 9)].copy()
sub10["status"] = np.where(sub10["tid_snap"] >= 0,
                           np.where(sub10["mpg"] >= 15, "Roster_Rot15+",
                                    np.where(sub10["gp"] > 0, "Roster_Bench(<15m)", "Roster_DNP")),
                           np.where(sub10["tid_snap"] == -1, "FreeAgent", "Unknown"))
p50_10 = sub10[sub10["ovr_end"].between(50, 59)]
st10 = p50_10.groupby(["arm", "status"]).size().unstack("status").fillna(0) / (6 * 5.0)
st10["TOTAL_50_59"] = st10.sum(axis=1)
print("\nPer league-season 50-59 OVR breakdown (10y yr5-9, 6 matched cells):")
print(st10.round(2).to_string())

print("\n=== 3. EMPIRICAL RETIREMENT RATE BY AGE x OVR x ROSTER STATUS (20y, sim_yr 1..18) ===")
ret_sub = df20[df20["sim_yr"].between(1, 18) & (df20["age"] >= 33)].copy()
ret_sub["age_g"] = pd.cut(ret_sub["age"], [32, 35, 37, 39, 41, 55], labels=["33-35", "36-37", "38-39", "40-41", "42+"])
ret_sub["ovr_g"] = pd.cut(ret_sub["ovr_end"], [0, 44, 49, 54, 59, 64, 100], labels=["<45", "45-49", "50-54", "55-59", "60-64", "65+"])
ret_sub["is_fa"] = ret_sub["tid_snap"] == -1
print("Retirement rate P(retire after season s) by age_g x ovr_g (PX9r vs OLD):")
rp = ret_sub.groupby(["arm", "age_g", "ovr_g"], observed=False).agg(
    n=("retired_after_s", "count"),
    ret_rate=("retired_after_s", "mean"),
    fa_share=("is_fa", "mean"),
).round(3)
print(rp.loc[["OLD", "PX9r"]].unstack("ovr_g").to_string())

print("\n=== 4. JOINT CORRELATION MATRIX OF PURE ANNUAL ATTRIBUTE CHANGES IN PX9r (AGE 30-38) ===")
px9_30 = tr20[(tr20["arm"] == "PX9r") & (tr20["age_dev"].between(30, 38))]
dcols = [f"pure_d_{k}" for k in RATINGS14]
corr = px9_30[dcols].corr().round(2)
corr.index = RATINGS14
corr.columns = RATINGS14
print(corr.to_string())

print("\n=== 5. ARCHETYPE & BODY-DEPENDENCE DECAY (AGE 30-38, PX9r vs OLD) ===")
# Define archetype at age 29-30: High-Ath (spd+jmp)/2 >= 60 vs Low-Ath < 50; Guard/Wing vs Big (hgt >= 60)
tr_vet = tr20[tr20["age_dev"].between(30, 38)].copy()
tr_vet["ath0"] = (tr_vet["end_spd"] + tr_vet["end_jmp"]) / 2.0
tr_vet["ath_grp"] = np.where(tr_vet["ath0"] >= 58, "HighAth(>=58)", np.where(tr_vet["ath0"] >= 45, "MidAth(45-57)", "LowAth(<45)"))
tr_vet["hgt_grp"] = np.where(tr_vet["pre_hgt"] >= 60, "Big(hgt>=60)", np.where(tr_vet["pre_hgt"] >= 42, "Wing(42-59)", "Guard(<42)"))
print("-- By Athleticism tier --")
print(tr_vet.groupby(["arm", "ath_grp"]).agg(n=("pure_d_ovr", "count"), pure_d_ovr=("pure_d_ovr", "mean"), pure_d_spd=("pure_d_spd", "mean"), pure_d_oiq=("pure_d_oiq", "mean")).round(2).to_string())
print("-- By Height/Role tier --")
print(tr_vet.groupby(["arm", "hgt_grp"]).agg(n=("pure_d_ovr", "count"), pure_d_ovr=("pure_d_ovr", "mean"), pure_d_spd=("pure_d_spd", "mean"), pure_d_oiq=("pure_d_oiq", "mean")).round(2).to_string())
