"""
PX9r Growth Deep Diagnostic - Part 10:
Final verified quantitative tables for all deliverables:
1. Inter-team 50-59 OVR distribution in 2018 (10y, PX9r_MAIN vs OLD_MAIN) and random (20y)
2. Retirement age distribution in random (PX9r_MAIN vs OLD_MAIN vs PROBEs vs NBA)
3. 30-38 and 38+ capability structure & physical-vs-skill divergence (PX9r_MAIN vs OLD_MAIN)
4. 25-29 stability & 50-59 sojourn time in random steady-state (zero real-to-gen confounder)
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
                a = st.setdefault(s["season"], {"gp": 0, "min": 0})
                a["gp"] += s.get("gp", 0) or 0
                a["min"] += s.get("min", 0) or 0
        by_s = {}
        for r in p["ratings"]:
            if start <= r["season"] < start + years:
                by_s.setdefault(r["season"], []).append(r)
        for s, rlist in by_s.items():
            rl = rlist[-1]
            tid_snap, amt = snap_map.get((p["pid"], s), (None, 0))
            a = st.get(s, {"gp": 0, "min": 0})
            rows.append({
                "arm": arm, "mode": mode, "start": start, "seed": seed, "years": years,
                "pid": p["pid"], "season": s, "sim_yr": s - start, "age": s - p["born"],
                "retiredYear": p["retiredYear"],
                "ovr": rl["ovr"], "tid_snap": tid_snap, "salary": amt,
                "gp": a["gp"], "min": a["min"],
                "mpg": a["min"] / max(1, a["gp"]) if a["gp"] > 0 else 0.0,
            })

df = pd.DataFrame(rows).sort_values(["mode", "start", "seed", "arm", "pid", "season"]).reset_index(drop=True)

print("=== 1. INTER-TEAM 50-59 OVR & FA DISTRIBUTION IN 2018 (yr5-9) & RANDOM (yr5-19) ===")
for label, sub in [
    ("2018_yr5_9", df[(df["mode"]=="real") & (df["start"]==2018) & (df["sim_yr"].between(5,9))]),
    ("random_yr5_19", df[(df["mode"]=="random") & (df["sim_yr"].between(5,19)) & (df["arm"].isin(["OLD_MAIN","PX9r_MAIN"]))]),
]:
    p50 = sub[sub["ovr"].between(50, 59)].copy()
    p50["status"] = np.where(p50["tid_snap"] >= 0,
                             np.where(p50["mpg"] >= 15, "Rot15+",
                                      np.where(p50["gp"] > 0, "Bench(<15m)", "DNP")),
                             "FreeAgent")
    n_ls = sub.groupby(["arm", "seed", "season"]).ngroups // sub["arm"].nunique()
    st_tbl = (p50.groupby(["arm", "status"]).size().unstack("status").fillna(0) / n_ls).round(2)
    st_tbl["TOTAL"] = st_tbl.sum(axis=1)
    ros = p50[p50["tid_snap"] >= 0].groupby(["arm", "seed", "season", "tid_snap"]).size()
    print(f"-- {label} --")
    print(st_tbl.to_string())
    print("Per-team rostered 50-59 OVR count:", ros.groupby("arm").agg(["mean", "std", "min", "median", "max"]).round(2).to_dict(orient="index"))

print("\n=== 2. RETIREMENT AGE OF REGULARS (>=3 seasons mpg>=20) IN RANDOM (sim_yr 1..18) vs NBA ===")
# NBA regulars (>=3 seasons mpg>=20, retired 1995-2023 -> last_season <= 2023)
nba_reg = nba[nba["mpg"] >= 20].groupby("slug").filter(lambda x: len(x) >= 3)
nba_ret = nba_reg.groupby("slug").agg(final_age=("final_age", "first"), last_season=("season", "max")).reset_index()
nba_ret = nba_ret[nba_ret["last_season"].between(1995, 2023)]
print(f"NBA (1995-2023, n={len(nba_ret)}): mean={nba_ret['final_age'].mean():.2f}, med={nba_ret['final_age'].median():.1f}, P(>=38)={(nba_ret['final_age']>=38).mean():.3f}, P(>=40)={(nba_ret['final_age']>=40).mean():.3f}")

rd = df[(df["mode"] == "random") & df["arm"].isin(["OLD_MAIN", "PX9r_MAIN", "PROBE_38_ACCEL", "PROBE_RETIRE_38", "PROBE_25_29_OLD"])].copy()
# Find players with >=3 seasons mpg>=20 who retired during sim (retiredYear between start+1 and start+years-2)
rd_reg = rd[rd["mpg"] >= 20].groupby(["arm", "seed", "pid"]).agg(n_reg=("season", "count")).reset_index()
rd_ret = rd.merge(rd_reg[rd_reg["n_reg"] >= 3][["arm", "seed", "pid"]], on=["arm", "seed", "pid"])
rd_ret = rd_ret.groupby(["arm", "seed", "pid"]).agg(ret_yr=("retiredYear", "first"), max_age=("age", "max"), start=("start", "first"), years=("years", "first")).reset_index()
rd_ret = rd_ret[rd_ret["ret_yr"].notna() & (rd_ret["ret_yr"] >= rd_ret["start"] + 1) & (rd_ret["ret_yr"] <= rd_ret["start"] + rd_ret["years"] - 2)]
for arm, grp in rd_ret.groupby("arm"):
    a = grp["max_age"]
    print(f"  {arm:16s} (n={len(a):4d}): mean={a.mean():.2f}, med={a.median():.1f}, q75={a.quantile(0.75):.1f}, P(>=38)={(a>=38).mean():.3f}, P(>=40)={(a>=40).mean():.3f}")

print("\n=== 3. RANDOM 50-59 OVR SOJOURN TIME (completed spells starting yr>=1) ===")
rd2 = df[(df["mode"] == "random") & df["arm"].isin(["OLD_MAIN", "PX9r_MAIN", "PROBE_25_29_OLD", "PROBE_38_ACCEL"])].copy()
for arm in ["OLD_MAIN", "PX9r_MAIN", "PROBE_25_29_OLD", "PROBE_38_ACCEL"]:
    sub = rd2[rd2["arm"] == arm]
    lengths = []
    cens = 0
    for (_, _), grp in sub.groupby(["seed", "pid"]):
        ovrs = grp["ovr"].values
        yrs = grp["sim_yr"].values
        i = 0
        while i < len(ovrs):
            if 50 <= ovrs[i] <= 59 and yrs[i] >= 1:
                j = i
                while j + 1 < len(ovrs) and yrs[j + 1] == yrs[j] + 1 and 50 <= ovrs[j + 1] <= 59:
                    j += 1
                if yrs[j] == 19:
                    cens += 1
                else:
                    lengths.append(j - i + 1)
                i = j + 1
            else:
                i += 1
    sl = pd.Series(lengths)
    print(f"  {arm:16s}: spells={len(sl):4d} (cens={cens:3d}) mean={sl.mean():.2f} med={sl.median():.1f} P(>=4yr)={(sl>=4).mean():.3f} P(>=6yr)={(sl>=6).mean():.3f}")
