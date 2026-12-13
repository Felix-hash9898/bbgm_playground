"""
PX9r Growth Deep Diagnostic - Part 7:
1. Young-player protection baseline metrics (<=24, top picks, POT reliability, shooting development)
2. NBA position/archetype aging comparison (guard vs wing vs big survival & BPM decline after 30)
3. Check 2018-2025-v1 draft calibration summary in run_48643345277 vs run_48639000597
"""
import gzip, json, glob
import numpy as np
import pandas as pd

DATA_DIR = "/tmp/claude-501/s/334024525060/scratchpad/data"
NBA_PATH = "/tmp/claude-501/s/334024525060/scratchpad/px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet"

pe = pd.read_pickle(f"{DATA_DIR}/pool_existing.pkl")
pn = pd.read_pickle(f"{DATA_DIR}/pool_new.pkl")
nba = pd.read_parquet(NBA_PATH)

cell_arms = pe.groupby(["start", "seed", "years"])["arm"].nunique()
matched_cells = cell_arms[cell_arms == 3].reset_index()[["start", "seed", "years"]]
pe_m = pe.merge(matched_cells, on=["start", "seed", "years"], how="inner")
pe_m = pe_m.sort_values(["arm", "start", "seed", "pid", "season"]).reset_index(drop=True)
g = pe_m.groupby(["arm", "start", "seed", "pid"])
pe_m["next_season"] = g["season"].shift(-1)
pe_m["next_ovr"] = g["ovr"].shift(-1)
pe_m["has_next"] = pe_m["next_season"] == pe_m["season"] + 1
pe_m["d1_ovr"] = np.where(pe_m["has_next"], pe_m["next_ovr"] - pe_m["ovr"], np.nan)
pe_m["age_dev"] = pe_m["age"] + 1
pe_m["sim_yr"] = pe_m["season"] - pe_m["start"]

# 1. Young-player regression-guard baseline (19-24)
print("=== 1. YOUNG-PLAYER PROTECTION BASELINE (age_dev 19-24, matched existing) ===")
y = pe_m[pe_m["has_next"] & pe_m["age_dev"].between(19, 24)].copy()
y["age_b"] = pd.cut(y["age_dev"], [18, 21, 23, 24], labels=["19-21", "22-23", "24"])
yt = y.groupby(["age_b", "arm"], observed=False).agg(
    n=("d1_ovr", "count"),
    mean=("d1_ovr", "mean"),
    sd=("d1_ovr", "std"),
    p_drop3=("d1_ovr", lambda x: (x <= -3).mean()),
    p_drop1=("d1_ovr", lambda x: (x <= -1).mean()),
    p_gain3=("d1_ovr", lambda x: (x >= 3).mean()),
    p_gain6=("d1_ovr", lambda x: (x >= 6).mean()),
).round(3)
print(yt.to_string())

# Also check young high-POT (age 19-21, pot >= 68) 4-year outcomes
y4 = pe_m[(pe_m["sim_yr"].between(0, 5)) & pe_m["age"].between(19, 21) & (pe_m["pot"] >= 68)].copy()
# find ovr at season+4
lookup = pe_m.set_index(["arm", "start", "seed", "pid", "season"])["ovr"]
y4_keys = list(zip(y4["arm"], y4["start"], y4["seed"], y4["pid"], y4["season"] + 4))
y4["ovr_p4"] = [lookup.get(k, np.nan) for k in y4_keys]
y4 = y4.dropna(subset=["ovr_p4"])
y4["gain4"] = y4["ovr_p4"] - y4["ovr"]
print("\n-- High-POT young (age 19-21, pot>=68) 4-year outcomes --")
print(y4.groupby("arm").agg(
    n=("gain4", "count"),
    mean_gain4=("gain4", "mean"),
    p_bust_neg=("gain4", lambda x: (x < 0).mean()),
    p_stagnate_le2=("gain4", lambda x: (x <= 2).mean()),
    p_hit65=("ovr_p4", lambda x: (x >= 65).mean()),
    p_hit70=("ovr_p4", lambda x: (x >= 70).mean()),
).round(3).to_string())

# 2. NBA archetype / position survival after age 30 (1995-2020 base, mpg>=20, gp>=40)
print("\n=== 2. NBA POSITION-GROUP SURVIVAL AFTER AGE 30 (1995-2020, mpg>=20 & gp>=40) ===")
nba_idx = nba.set_index(["slug", "season"])
base = nba[(nba["season"].between(1995, 2020)) & (nba["mpg"] >= 20) & (nba["gp"] >= 40) & (nba["age"].between(30, 37))].copy()
base["age_g"] = np.where(base["age"] <= 33, "30-33", "34-37")
# Look up +3 yrs
def play_mpg(slug, s, k):
    try:
        r = nba_idx.loc[(slug, s + k)]
        if isinstance(r, pd.DataFrame): r = r.iloc[0]
        return r["mpg"]
    except KeyError:
        return 0.0

base["mpg_p3"] = [play_mpg(sl, se, 3) for sl, se in zip(base["slug"], base["season"])]
base["still_rot15_p3"] = base["mpg_p3"] >= 15
base["still_any_p3"] = base["mpg_p3"] > 0
print(base.groupby(["age_g", "pos_group"]).agg(
    n=("mpg_p3", "count"),
    still_any_p3=("still_any_p3", "mean"),
    still_rot15_p3=("still_rot15_p3", "mean"),
).round(3).to_string())

# Also check athletic vs shooting/skill in NBA (using blk36+stl36+dunk/orb vs tp_pct/tpar)
# High-TPar (>= 0.30) vs Low-TPar (< 0.15) among guards/wings aged 30-37
gw = base[base["pos_group"].isin(["guard", "wing"])].copy()
gw["shooter_type"] = np.where(gw["tpar"] >= 0.30, "High3PT(>=.30)", np.where(gw["tpar"] >= 0.12, "Mid3PT", "Low3PT(<.12)"))
print("\n-- NBA Guards/Wings 30-37 survival by 3PT reliance --")
print(gw.groupby(["age_g", "shooter_type"]).agg(
    n=("mpg_p3", "count"),
    still_any_p3=("still_any_p3", "mean"),
    still_rot15_p3=("still_rot15_p3", "mean"),
).round(3).to_string())

# 3. Check 2018-2025-v1 snapshots in run_48643345277 vs run_48639000597
print("\n=== 3. DRAFT CALIBRATION 2018-2025-v1 CHECK (run_48643345277 vs run_48639000597) ===")
for label, pat in [("original", "run_48639000597/draft_league__original__20180*"), ("final_v1", "run_48643345277/draft_league__final__20180*")]:
    paths = sorted(glob.glob(f"/Users/felixhuang/desktop/bbgm/zengm - playground/analysis/draft-class-calibration/sim/out_league/{pat}/league__*.json.gz"))
    rows = []
    for p in paths:
        d = json.load(gzip.open(p))
        for sn in d["snapshots"]:
            rows.append({"season": sn["season"], "active_mean": sn["activeOvrMean"], "n_ge55": sn["activeGe55"], "n_ge65": sn["activeGe65"], "fa_ge50": sn["faGe50"]})
    print(f"-- {label} (n={len(paths)} seeds) --")
    print(pd.DataFrame(rows).groupby("season").mean().round(2).to_string())
