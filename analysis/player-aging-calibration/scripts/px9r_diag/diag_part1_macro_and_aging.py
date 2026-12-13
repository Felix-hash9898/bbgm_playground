"""
PX9r Growth Deep Diagnostic - Part 1:
Macro league structure, 50-59/50-60 OVR mid-tier pool, and 25-29 / 30-38 / 38+ aging
using matched-seed comparisons across pool_existing (shared) and pool_new (candidate: real + fd)
vs NBA reference (nba_player_seasons.parquet).
"""
import numpy as np
import pandas as pd

DATA_DIR = "/tmp/claude-501/s/334024525060/scratchpad/data"
NBA_PATH = "/tmp/claude-501/s/334024525060/scratchpad/px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet"

pe = pd.read_pickle(f"{DATA_DIR}/pool_existing.pkl")
pn = pd.read_pickle(f"{DATA_DIR}/pool_new.pkl")
te = pd.read_pickle(f"{DATA_DIR}/teams_existing.pkl")
tn = pd.read_pickle(f"{DATA_DIR}/teams_new.pkl")
nba = pd.read_parquet(NBA_PATH)

# 1. Identify matched (start, seed) cells across all 3 arms in pool_existing
cell_arms = pe.groupby(["start", "seed", "years"])["arm"].nunique()
matched_cells = cell_arms[cell_arms == 3].reset_index()[["start", "seed", "years"]]
pe_m = pe.merge(matched_cells, on=["start", "seed", "years"], how="inner")
te_m = te.merge(matched_cells[["start", "seed"]], on=["start", "seed"], how="inner")

print("=== MATCHED CELLS IN EXISTING (shared) ===")
print(matched_cells.groupby(["start", "years"])["seed"].apply(list))
print(f"Total matched rows: {len(pe_m)} (from {len(pe)})")

# Also tag sim_year = season - start
for df in [pe_m, pn]:
    df["sim_yr"] = df["season"] - df["start"]
    df["rostered"] = df["tid"].notna() & (df["tid"] >= 0)  # played >= 1 game for a team (note: check 0-min rostered later!)

# Helper: compute next-season columns within each (kind, arm, start, seed, pid)
def add_transitions(df):
    df = df.sort_values(["kind", "arm", "start", "seed", "pid", "season"]).copy()
    g = df.groupby(["kind", "arm", "start", "seed", "pid"])
    df["next_season"] = g["season"].shift(-1)
    df["next_ovr"] = g["ovr"].shift(-1)
    df["next_mpg"] = g["mpg"].shift(-1)
    df["next_gp"] = g["gp"].shift(-1)
    df["next_min"] = g["min"].shift(-1)
    df["next_bpm"] = g["bpm"].shift(-1)
    df["prev_season"] = g["season"].shift(1)
    df["prev_ovr"] = g["ovr"].shift(1)
    df["prev_mpg"] = g["mpg"].shift(1)
    df["prev_gp"] = g["gp"].shift(1)
    df["prev_min"] = g["min"].shift(1)
    df["prev_bpm"] = g["bpm"].shift(1)
    # Consecutive seasons check
    df["has_next"] = df["next_season"] == df["season"] + 1
    df["has_prev"] = df["prev_season"] == df["season"] - 1
    df["d_ovr_fwd"] = np.where(df["has_next"], df["next_ovr"] - df["ovr"], np.nan)
    df["d_ovr_bwd"] = np.where(df["has_prev"], df["ovr"] - df["prev_ovr"], np.nan)
    df["retired_next"] = (~df["has_next"]) & (df["retiredYear"] == df["season"])
    return df

pe_m = add_transitions(pe_m)
pn = add_transitions(pn)

print("\n=== 1. MACRO OVR DISTRIBUTION BY SIM_YR (20-season runs, matched 2011+2018 seeds 93,97) ===")
pe_20 = pe_m[pe_m["years"] == 20].copy()
def ovr_band_summary(df, grp_cols):
    d = df.reset_index(drop=True).copy()
    d["in_50_59"] = d["ovr"].between(50, 59)
    d["in_50_60"] = d["ovr"].between(50, 60)
    d["in_60p"] = d["ovr"] >= 60
    d["in_40_49"] = d["ovr"].between(40, 49)
    d["in_lt40"] = d["ovr"] < 40
    d["played"] = d["gp"] > 0
    d["rot15"] = d["mpg"] >= 15
    d["in_50_59_played"] = d["in_50_59"] & d["played"]
    d["in_50_59_rot15"] = d["in_50_59"] & d["rot15"]
    ls = d.groupby(grp_cols + ["start", "seed", "season"], observed=True).agg(
        n_active=("pid", "count"),
        n_played=("played", "sum"),
        n_rot15=("rot15", "sum"),
        n_lt40=("in_lt40", "sum"),
        n_40_49=("in_40_49", "sum"),
        n_50_59=("in_50_59", "sum"),
        n_50_60=("in_50_60", "sum"),
        n_60p=("in_60p", "sum"),
        n_50_59_played=("in_50_59_played", "sum"),
        n_50_59_rot15=("in_50_59_rot15", "sum"),
        mean_ovr=("ovr", "mean"),
        mean_ovr_top300=("ovr", lambda x: x.nlargest(300).mean()),
        mean_ovr_top150=("ovr", lambda x: x.nlargest(150).mean()),
    ).reset_index()
    return ls.groupby(grp_cols, observed=True).mean(numeric_only=True).round(2)

pe_20["yr_bin"] = pd.cut(pe_20["sim_yr"], [-1, 0, 4, 9, 14, 19], labels=["yr0", "yr1-4", "yr5-9", "yr10-14", "yr15-19"])
print(ovr_band_summary(pe_20, ["yr_bin", "arm"]).to_string())

print("\n=== 1B. MACRO OVR DISTRIBUTION IN 10-SEASON MATCHED RUNS (existing shared vs new candidate) ===")
pe_10 = pe_m[pe_m["years"] == 10].copy()
pe_10["yr_bin"] = pd.cut(pe_10["sim_yr"], [-1, 0, 4, 9], labels=["yr0", "yr1-4", "yr5-9"])
print("-- existing (shared) 10y (n=14 matched cells/arm) --")
print(ovr_band_summary(pe_10, ["yr_bin", "arm"]).to_string())

pn_real = pn[pn["kind"] == "real"].copy()
pn_real["yr_bin"] = pd.cut(pn_real["sim_yr"], [-1, 0, 4, 9], labels=["yr0", "yr1-4", "yr5-9"])
print("-- new (candidate real) 10y (n=6 cells/arm) --")
print(ovr_band_summary(pn_real, ["yr_bin", "arm"]).to_string())

print("\n=== 2. AGE COMPOSITION OF 50-59 OVR POOL (yr 5-9 in 10y, yr 10-19 in 20y) ===")
for label, sub in [("existing_10y_yr5_9", pe_10[pe_10["sim_yr"].between(5, 9)]),
                   ("new_real_yr5_9", pn_real[pn_real["sim_yr"].between(5, 9)]),
                   ("existing_20y_yr10_19", pe_20[pe_20["sim_yr"].between(10, 19)])]:
    s = sub[sub["ovr"].between(50, 59)].copy()
    s["age_bin"] = pd.cut(s["age"], [17, 22, 24, 29, 33, 37, 60],
                          labels=["<=22", "23-24", "25-29", "30-33", "34-37", "38+"])
    n_ls = sub.groupby(["arm", "start", "seed", "season"]).ngroups // 3
    # per league-season counts by age_bin x arm
    cnt = s.groupby(["arm", "start", "seed", "season", "age_bin"], observed=False).size().reset_index(name="n")
    avg = cnt.groupby(["arm", "age_bin"], observed=False)["n"].mean().unstack("age_bin").round(2)
    avg["TOTAL_50_59"] = avg.sum(axis=1)
    print(f"-- {label} (per league-season) --")
    print(avg.to_string())

print("\n=== 3. P0: 38+ AND 30-38 VETERAN COUNTS PER LEAGUE-SEASON ===")
def vet_counts(df, grp_cols):
    d = df.reset_index(drop=True).copy()
    d["c34_any"] = (d["age"] >= 34) & (d["gp"] > 0)
    d["c36_m20"] = (d["age"] >= 36) & (d["mpg"] >= 20)
    d["c38_any"] = (d["age"] >= 38) & (d["gp"] > 0)
    d["c38_m15"] = (d["age"] >= 38) & (d["mpg"] >= 15)
    d["c38_m25"] = (d["age"] >= 38) & (d["mpg"] >= 25)
    d["c40_any"] = (d["age"] >= 40) & (d["gp"] > 0)
    d["c40_m20"] = (d["age"] >= 40) & (d["mpg"] >= 20)
    d["c42_m20"] = (d["age"] >= 42) & (d["mpg"] >= 20)
    d["age_m15"] = np.where(d["mpg"] >= 15, d["age"], np.nan)
    ls = d.groupby(grp_cols + ["start", "seed", "season"], observed=True).agg(
        n34_any=("c34_any", "sum"),
        n36_m20=("c36_m20", "sum"),
        n38_any=("c38_any", "sum"),
        n38_m15=("c38_m15", "sum"),
        n38_m25=("c38_m25", "sum"),
        n40_any=("c40_any", "sum"),
        n40_m20=("c40_m20", "sum"),
        n42_m20=("c42_m20", "sum"),
        max_age_m15=("age_m15", "max"),
    ).reset_index()
    return ls.groupby(grp_cols, observed=True).mean(numeric_only=True).round(2)

print("-- existing 20y by yr_bin --")
print(vet_counts(pe_20, ["yr_bin", "arm"]).to_string())
print("-- new real 10y by yr_bin --")
print(vet_counts(pn_real, ["yr_bin", "arm"]).to_string())

# NBA reference for same vet counts (1995-2025)
nba_modern = nba[nba["season"].between(1995, 2025)].copy()
nba_ls = nba_modern.groupby("season").agg(
    n34_any=("age", lambda x: ((x >= 34) & (nba_modern.loc[x.index, "gp"] > 0)).sum()),
    n36_m20=("age", lambda x: ((x >= 36) & (nba_modern.loc[x.index, "mpg"] >= 20)).sum()),
    n38_any=("age", lambda x: ((x >= 38) & (nba_modern.loc[x.index, "gp"] > 0)).sum()),
    n38_m15=("age", lambda x: ((x >= 38) & (nba_modern.loc[x.index, "mpg"] >= 15)).sum()),
    n38_m25=("age", lambda x: ((x >= 38) & (nba_modern.loc[x.index, "mpg"] >= 25)).sum()),
    n40_any=("age", lambda x: ((x >= 40) & (nba_modern.loc[x.index, "gp"] > 0)).sum()),
    n40_m20=("age", lambda x: ((x >= 40) & (nba_modern.loc[x.index, "mpg"] >= 20)).sum()),
    n42_m20=("age", lambda x: ((x >= 42) & (nba_modern.loc[x.index, "mpg"] >= 20)).sum()),
    max_age_m15=("age", lambda x: x[nba_modern.loc[x.index, "mpg"] >= 15].max() if (nba_modern.loc[x.index, "mpg"] >= 15).any() else np.nan),
).mean().round(2)
print("-- NBA 1995-2025 mean per season --")
print(nba_ls.to_dict())
