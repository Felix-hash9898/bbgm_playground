"""
PX9r Growth Deep Diagnostic - Part 4:
1. Causal Markov block-replacement decomposition (<=24, 25-29, 30-33, 34-37, 38+) for 50-59 OVR bloat & 38+ survival
2. Confounder audit: Real vs Generated rookies in 20y saves, and OVR inflation
3. NBA survivor-bias audit: conditional vs unconditional aging & cliff rates in NBA 1995-2025
4. Representative paired micro career trajectories (OLD vs PX8k vs PX9r + NBA)
"""
import gzip, json, glob
import numpy as np
import pandas as pd

DATA_DIR = "/tmp/claude-501/s/334024525060/scratchpad/data"
NBA_PATH = "/tmp/claude-501/s/334024525060/scratchpad/px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet"

pe = pd.read_pickle(f"{DATA_DIR}/pool_existing.pkl")
nba = pd.read_parquet(NBA_PATH)

cell_arms = pe.groupby(["start", "seed", "years"])["arm"].nunique()
matched_cells = cell_arms[cell_arms == 3].reset_index()[["start", "seed", "years"]]
pe_m = pe.merge(matched_cells, on=["start", "seed", "years"], how="inner")
pe_m = pe_m.sort_values(["arm", "start", "seed", "pid", "season"]).reset_index(drop=True)
g = pe_m.groupby(["arm", "start", "seed", "pid"])
pe_m["next_season"] = g["season"].shift(-1)
pe_m["next_ovr"] = g["ovr"].shift(-1)
pe_m["has_next"] = pe_m["next_season"] == pe_m["season"] + 1
pe_m["retire_next"] = (~pe_m["has_next"]) & (pe_m["retiredYear"] == pe_m["season"])
pe_m["sim_yr"] = pe_m["season"] - pe_m["start"]

# ------------------------------------------------------------------
# 1. CAUSAL MARKOV BLOCK-REPLACEMENT DECOMPOSITION
# State space: (age in 18..48, ovr_band in [<40, 40-49, 50-54, 55-59, 60-64, 65+]) + RETIRED
# Estimate annual entrant vector (draftees entering at sim_yr 1..15) and age-band transition matrices for OLD & PX9r
# ------------------------------------------------------------------
def ovr_b(v):
    return np.select(
        [v < 40, v < 50, v < 55, v < 60, v < 65],
        ["<40", "40-49", "50-54", "55-59", "60-64"],
        default="65+",
    )

BANDS = ["<40", "40-49", "50-54", "55-59", "60-64", "65+"]
AGES = list(range(18, 48))

pe_tr = pe_m[(pe_m["has_next"] | pe_m["retire_next"]) & (pe_m["sim_yr"] >= 1)].copy()
pe_tr["b_t"] = ovr_b(pe_tr["ovr"])
pe_tr["b_next"] = np.where(pe_tr["retire_next"], "RETIRED", ovr_b(pe_tr["next_ovr"]))
pe_tr["age_c"] = pe_tr["age"].clip(18, 46)

def build_markov_model(arm_name):
    sub = pe_tr[pe_tr["arm"] == arm_name]
    # Annual rookie entrants per league-season (draftYear == season - 1, or first season in pool with sim_yr >= 1)
    rk = pe_m[(pe_m["arm"] == arm_name) & (pe_m["sim_yr"].between(1, 15)) & (pe_m["draftYear"] == pe_m["season"] - 1)].copy()
    rk["b_t"] = ovr_b(rk["ovr"])
    rk["age_c"] = rk["age"].clip(18, 46)
    n_ls = pe_m[(pe_m["arm"] == arm_name) & (pe_m["sim_yr"].between(1, 15))].groupby(["start", "seed", "season"]).ngroups
    ent = rk.groupby(["age_c", "b_t"]).size() / n_ls

    # Transition probabilities by age_band_group -> fine age_c (use age_c if n>=80 else pooled age_group)
    # Use age groups: <=22, 23-24, 25-29, 30-33, 34-37, 38-40, 41+
    def age_grp(a):
        if a <= 22: return "<=22"
        if a <= 24: return "23-24"
        if a <= 29: return "25-29"
        if a <= 33: return "30-33"
        if a <= 37: return "34-37"
        if a <= 40: return "38-40"
        return "41+"
    sub = sub.copy()
    sub["ag"] = sub["age_c"].map(age_grp)
    # Build P[ag][b_t] -> dict of b_next -> prob
    P_ag = {}
    for (ag, bt), grp in sub.groupby(["ag", "b_t"]):
        P_ag[(ag, bt)] = grp["b_next"].value_counts(normalize=True).to_dict()
    return ent, P_ag, age_grp

ent_old, P_old, ag_fn = build_markov_model("OLD")
ent_px9, P_px9, _ = build_markov_model("PX9r")

def steady_state(ent, P_by_block, age_grp_to_src):
    # Simulate 30 years from empty to steady state (or 25 years from yr0? Steady state shows pure asymptotic stock!)
    pop = {(a, b): 0.0 for a in AGES for b in BANDS}
    for _ in range(35):
        new_pop = {(a, b): 0.0 for a in AGES for b in BANDS}
        # add entrants
        for (a, b), val in ent.items():
            new_pop[(a, b)] += val
        # advance existing
        for (a, b), count in pop.items():
            if count == 0:
                continue
            ag = ag_fn(a)
            src = age_grp_to_src.get(ag, "PX9r")
            P = P_px9 if src == "PX9r" else P_old
            probs = P.get((ag, b), {"RETIRED": 1.0})
            na = min(47, a + 1)
            for bn, pr in probs.items():
                if bn != "RETIRED":
                    new_pop[(na, bn)] += count * pr
        pop = new_pop
    df = pd.DataFrame([{"age": a, "band": b, "n": n} for (a, b), n in pop.items()])
    return df

scenarios = [
    ("Pure OLD", ent_old, {"<=22": "OLD", "23-24": "OLD", "25-29": "OLD", "30-33": "OLD", "34-37": "OLD", "38-40": "OLD", "41+": "OLD"}),
    ("PX9r entrants + OLD transitions", ent_px9, {"<=22": "OLD", "23-24": "OLD", "25-29": "OLD", "30-33": "OLD", "34-37": "OLD", "38-40": "OLD", "41+": "OLD"}),
    ("PX9r <=24, OLD 25+", ent_px9, {"<=22": "PX9r", "23-24": "PX9r", "25-29": "OLD", "30-33": "OLD", "34-37": "OLD", "38-40": "OLD", "41+": "OLD"}),
    ("PX9r <=29, OLD 30+", ent_px9, {"<=22": "PX9r", "23-24": "PX9r", "25-29": "PX9r", "30-33": "OLD", "34-37": "OLD", "38-40": "OLD", "41+": "OLD"}),
    ("PX9r <=33, OLD 34+", ent_px9, {"<=22": "PX9r", "23-24": "PX9r", "25-29": "PX9r", "30-33": "PX9r", "34-37": "OLD", "38-40": "OLD", "41+": "OLD"}),
    ("PX9r <=37, OLD 38+", ent_px9, {"<=22": "PX9r", "23-24": "PX9r", "25-29": "PX9r", "30-33": "PX9r", "34-37": "PX9r", "38-40": "OLD", "41+": "OLD"}),
    ("PX9r <=40, OLD 41+", ent_px9, {"<=22": "PX9r", "23-24": "PX9r", "25-29": "PX9r", "30-33": "PX9r", "34-37": "PX9r", "38-40": "PX9r", "41+": "OLD"}),
    ("Pure PX9r", ent_px9, {"<=22": "PX9r", "23-24": "PX9r", "25-29": "PX9r", "30-33": "PX9r", "34-37": "PX9r", "38-40": "PX9r", "41+": "PX9r"}),
]

print("=== 1. CAUSAL MARKOV BLOCK-REPLACEMENT DECOMPOSITION (STEADY STATE ACTIVE POOL) ===")
rows = []
for name, ent, mp in scenarios:
    ss = steady_state(ent, None, mp)
    n_tot = ss["n"].sum()
    n_50_59 = ss[ss["band"].isin(["50-54", "55-59"])]["n"].sum()
    n_60p = ss[ss["band"].isin(["60-64", "65+"])]["n"].sum()
    n_50_59_25_29 = ss[ss["band"].isin(["50-54", "55-59"]) & ss["age"].between(25, 29)]["n"].sum()
    n_50_59_30p = ss[ss["band"].isin(["50-54", "55-59"]) & (ss["age"] >= 30)]["n"].sum()
    n_38p_50p = ss[(ss["age"] >= 38) & ss["band"].isin(["50-54", "55-59", "60-64", "65+"])]["n"].sum()
    n_40p_50p = ss[(ss["age"] >= 40) & ss["band"].isin(["50-54", "55-59", "60-64", "65+"])]["n"].sum()
    rows.append({
        "scenario": name,
        "total_active": round(n_tot, 1),
        "n_50_59": round(n_50_59, 1),
        "n_50_59_25_29": round(n_50_59_25_29, 1),
        "n_50_59_30+": round(n_50_59_30p, 1),
        "n_60+": round(n_60p, 1),
        "n_38+_50+": round(n_38p_50p, 1),
        "n_40+_50+": round(n_40p_50p, 1),
    })
print(pd.DataFrame(rows).to_string(index=False))

# ------------------------------------------------------------------
# 2. CONFOUNDER AUDIT: REAL vs GENERATED DRAFT CLASSES IN 20-YR SAVES
# ------------------------------------------------------------------
print("\n=== 2. CONFOUNDER AUDIT: REAL vs GENERATED ROOKIES IN 20y SAVES ===")
rk20 = pe_m[(pe_m["years"] == 20) & (pe_m["sim_yr"] >= 1) & (pe_m["draftYear"] == pe_m["season"] - 1)].copy()
rk20["is_real"] = rk20["real"].astype(bool)
print("Drafted/entering rookie counts & OVR by real vs generated (20y saves):")
print(rk20.groupby(["arm", "is_real"]).agg(
    n=("pid", "count"),
    mean_ovr=("ovr", "mean"),
    mean_pot=("pot", "mean"),
    p_50p=("ovr", lambda x: (x >= 50).mean()),
    p_60p=("ovr", lambda x: (x >= 60).mean()),
).round(3).to_string())

# Also compare rookie cohort OVR at age 25 in 20y saves: real draftees vs generated draftees!
rk20_ids = rk20[["arm", "start", "seed", "pid", "is_real"]].drop_duplicates()
m25 = pe_m[(pe_m["years"] == 20) & (pe_m["age"] == 25)].merge(rk20_ids, on=["arm", "start", "seed", "pid"], how="inner")
print("Age-25 OVR of those drafted cohorts (real vs generated):")
print(m25.groupby(["arm", "is_real"]).agg(n=("ovr", "count"), mean_ovr=("ovr", "mean"), p_50_59=("ovr", lambda x: x.between(50, 59).mean()), p_60p=("ovr", lambda x: (x >= 60).mean())).round(3).to_string())

# ------------------------------------------------------------------
# 3. NBA SURVIVOR-BIAS AUDIT (1995-2025): UNCONDITIONAL COHORT SURVIVAL & CLIFF RATES
# ------------------------------------------------------------------
print("\n=== 3. NBA SURVIVOR-BIAS AUDIT (1995-2020 base seasons, followed 1 & 3 & 5 yrs) ===")
nba_s = nba[nba["season"].between(1995, 2024)].sort_values(["slug", "season"]).copy()
# Build full player-season grid from first_season to 2025 to track exits properly!
all_nba_keys = set(zip(nba["slug"], nba["season"]))
# Filter to rotation players at season t (min>=1000 or mpg>=20 & gp>=40) in base seasons 1995-2020
base = nba_s[(nba_s["season"].between(1995, 2020)) & (nba_s["mpg"] >= 20) & (nba_s["gp"] >= 40)].copy()
nba_idx = nba.set_index(["slug", "season"])

def lookup_next(slug, s, k):
    try:
        r = nba_idx.loc[(slug, s + k)]
        if isinstance(r, pd.DataFrame):
            r = r.iloc[0]
        return True, r["min"], r["mpg"], r["bpm"]
    except KeyError:
        return False, 0.0, 0.0, np.nan

for ab_name, lo, hi in [("25-29", 25, 29), ("30-33", 30, 33), ("34-37", 34, 37), ("38+", 38, 44)]:
    sub = base[base["age"].between(lo, hi)]
    # 1-yr outcomes
    out1 = [lookup_next(sl, se, 1) for sl, se in zip(sub["slug"], sub["season"])]
    p1 = pd.DataFrame(out1, columns=["play1", "min1", "mpg1", "bpm1"], index=sub.index)
    out3 = [lookup_next(sl, se, 3) for sl, se in zip(sub["slug"], sub["season"])]
    p3 = pd.DataFrame(out3, columns=["play3", "min3", "mpg3", "bpm3"], index=sub.index)
    s = pd.concat([sub[["bpm", "mpg", "min"]], p1, p3], axis=1)
    s["d1_bpm"] = s["bpm1"] - s["bpm"]
    s["d1_mpg"] = s["mpg1"] - s["mpg"]
    # "Cliff" in 1 yr: either out of league, OR mpg < 12, OR (mpg dropped >= 8 and bpm dropped >= 2), OR bpm dropped >= 4
    cliff1 = (~s["play1"]) | (s["mpg1"] < 12) | ((s["d1_mpg"] <= -8) & (s["d1_bpm"] <= -2)) | (s["d1_bpm"] <= -4)
    # 3-yr drop out of rotation (<15 mpg or out of league)
    out_rot3 = (~s["play3"]) | (s["mpg3"] < 15)
    surv_bpm = s.loc[s["play1"] & (s["min1"] >= 500), "d1_bpm"]
    print(f"  NBA {ab_name} (n={len(s):4d}): exit1={(~s['play1']).mean():.3f} mpg<15_1={((~s['play1'])|(s['mpg1']<15)).mean():.3f} cliff1={cliff1.mean():.3f} | surv_d1_bpm(mean={surv_bpm.mean():+.2f}, sd={surv_bpm.std():.2f}) | out_rot3={out_rot3.mean():.3f}")

# Compare same definition in OLD vs PX8k vs PX9r (sim_yr 1..15, mpg>=20 & gp>=40)
print("-- Same rotation-cohort cliff & 3-yr exit rates in OLD / PX8k / PX9r (20y saves, sim_yr 1..15) --")
pe20 = pe_m[(pe_m["years"] == 20)].sort_values(["arm", "start", "seed", "pid", "season"]).copy()
g20 = pe20.groupby(["arm", "start", "seed", "pid"])
for k in [1, 3]:
    pe20[f"s_p{k}"] = g20["season"].shift(-k)
    pe20[f"gp_p{k}"] = np.where(pe20[f"s_p{k}"] == pe20["season"] + k, g20["gp"].shift(-k), 0)
    pe20[f"min_p{k}"] = np.where(pe20[f"s_p{k}"] == pe20["season"] + k, g20["min"].shift(-k), 0)
    pe20[f"mpg_p{k}"] = np.where(pe20[f"s_p{k}"] == pe20["season"] + k, g20["mpg"].shift(-k), 0.0)
    pe20[f"bpm_p{k}"] = np.where(pe20[f"s_p{k}"] == pe20["season"] + k, g20["bpm"].shift(-k), np.nan)
    pe20[f"ovr_p{k}"] = np.where(pe20[f"s_p{k}"] == pe20["season"] + k, g20["ovr"].shift(-k), np.nan)

base_sim = pe20[(pe20["sim_yr"].between(1, 15)) & (pe20["mpg"] >= 20) & (pe20["gp"] >= 40)].copy()
for ab_name, lo, hi in [("25-29", 25, 29), ("30-33", 30, 33), ("34-37", 34, 37), ("38+", 38, 46)]:
    for arm in ["OLD", "PX8k", "PX9r"]:
        s = base_sim[(base_sim["arm"] == arm) & (base_sim["age"].between(lo, hi))]
        play1 = s["gp_p1"] > 0
        play3 = s["gp_p3"] > 0
        d1_bpm = s["bpm_p1"] - s["bpm"]
        d1_mpg = s["mpg_p1"] - s["mpg"]
        cliff1 = (~play1) | (s["mpg_p1"] < 12) | ((d1_mpg <= -8) & (d1_bpm <= -2)) | (d1_bpm <= -4)
        out_rot3 = (~play3) | (s["mpg_p3"] < 15)
        surv_bpm = d1_bpm[play1 & (s["min_p1"] >= 500)]
        print(f"  {arm:4s} {ab_name} (n={len(s):4d}): exit1={(~play1).mean():.3f} mpg<15_1={((~play1)|(s['mpg_p1']<15)).mean():.3f} cliff1={cliff1.mean():.3f} | surv_d1_bpm(mean={surv_bpm.mean():+.2f}, sd={surv_bpm.std():.2f}) | out_rot3={out_rot3.mean():.3f}")

# ------------------------------------------------------------------
# 4. REPRESENTATIVE PAIRED MICRO CAREER TRAJECTORIES (2011 seed 93, 20y)
# ------------------------------------------------------------------
print("\n=== 4. REPRESENTATIVE PAIRED MICRO CAREERS (2011 seed 93, OLD vs PX9r) ===")
def show_player(slug_or_name, start=2011, seed=201193):
    sub = pe_m[(pe_m["start"] == start) & (pe_m["seed"] == seed) & (pe_m["arm"].isin(["OLD", "PX9r"]))]
    m = sub[(sub["srID"] == slug_or_name) | (sub["name"] == slug_or_name)]
    if m.empty:
        return
    print(f"\n--- {m['name'].iloc[0]} (srID={m['srID'].iloc[0]}, start={start}, seed={seed}) ---")
    cols = ["season", "age", "ovr", "pot", "mpg", "bpm", "r_stre", "r_spd", "r_jmp", "r_endu", "r_oiq", "r_diq", "r_tp", "r_dnk"]
    for arm in ["OLD", "PX9r"]:
        print(f"[{arm}]")
        a = m[m["arm"] == arm][cols].copy()
        a["mpg"] = a["mpg"].round(1)
        a["bpm"] = a["bpm"].round(1)
        print(a.to_string(index=False))

for target in ["jamesle01", "duranke01", "rosede01", "paulch01", "irvinky01", "burksal01", "thomptr01"]:
    show_player(target, 2011, 201193)
