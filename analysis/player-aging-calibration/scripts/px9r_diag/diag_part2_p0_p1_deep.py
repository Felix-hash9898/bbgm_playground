"""
PX9r Growth Deep Diagnostic - Part 2:
1. Age-by-age (19-45) delta OVR & 14 attributes: mean, sd, p5, p10, p90, kurt, active vs min-survivor
2. Persistence & multi-year variance ratios (30-38, 38+) vs NBA BPM/MPG
3. 50-59 OVR Markov flows, entry/exit, sojourn time, rostered vs FA (from raw json.gz!), inter-team dist
4. 25-29 stability & mobility
5. 20-season confounder check (real vs generated rookies, OVR inflation)
"""
import glob, gzip, json
import numpy as np
import pandas as pd

DATA_DIR = "/tmp/claude-501/s/334024525060/scratchpad/data"
NBA_PATH = "/tmp/claude-501/s/334024525060/scratchpad/px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet"
RATINGS15 = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]

pe = pd.read_pickle(f"{DATA_DIR}/pool_existing.pkl")
pn = pd.read_pickle(f"{DATA_DIR}/pool_new.pkl")
nba = pd.read_parquet(NBA_PATH)

cell_arms = pe.groupby(["start", "seed", "years"])["arm"].nunique()
matched_cells = cell_arms[cell_arms == 3].reset_index()[["start", "seed", "years"]]
pe_m = pe.merge(matched_cells, on=["start", "seed", "years"], how="inner")

# Sort and compute 1-yr, 2-yr, 3-yr, 5-yr transitions on pe_m
pe_m = pe_m.sort_values(["arm", "start", "seed", "pid", "season"]).reset_index(drop=True)
g = pe_m.groupby(["arm", "start", "seed", "pid"])
for k in [1, 2, 3, 5]:
    pe_m[f"s_p{k}"] = g["season"].shift(-k)
    pe_m[f"ovr_p{k}"] = g["ovr"].shift(-k)
    pe_m[f"valid_p{k}"] = pe_m[f"s_p{k}"] == pe_m["season"] + k
    pe_m[f"d{k}_ovr"] = np.where(pe_m[f"valid_p{k}"], pe_m[f"ovr_p{k}"] - pe_m["ovr"], np.nan)

pe_m["d1_ovr_prev"] = g["d1_ovr"].shift(1)
pe_m["has_prev"] = g["season"].shift(1) == pe_m["season"] - 1
for r in RATINGS15:
    pe_m[f"d1_{r}"] = np.where(pe_m["valid_p1"], g[f"r_{r}"].shift(-1) - pe_m[f"r_{r}"], np.nan)
pe_m["sim_yr"] = pe_m["season"] - pe_m["start"]
pe_m["retire_next"] = (~pe_m["valid_p1"]) & (pe_m["retiredYear"] == pe_m["season"])

print("=== 1. AGE-BY-AGE 1-YR DELTA OVR (ALL ACTIVE vs MPG>=20 SURVIVORS, matched existing) ===")
# Exclude final season of sim where valid_p1 is false anyway; age is age at season t (developing into t+1 at age+1!)
# Note: in BBGM newPhasePreseason, season increments to t+1 and age is (t+1 - born) = age_t + 1!
# Let's index by age_next = age + 1 (the age at which developSeason runs!) AND print age_t clearly.
pe_m["age_next"] = pe_m["age"] + 1
tr = pe_m[pe_m["valid_p1"]].copy()

def age_stats(df, ages):
    rows = []
    for a in ages:
        for arm in ["OLD", "PX8k", "PX9r"]:
            s = df[(df["age_next"] == a) & (df["arm"] == arm)]["d1_ovr"]
            if len(s) < 20:
                continue
            rows.append({
                "age_dev": a, "arm": arm, "n": len(s),
                "mean": s.mean(), "sd": s.std(),
                "p05": s.quantile(0.05), "p10": s.quantile(0.10), "p50": s.median(), "p90": s.quantile(0.90),
                "kurt": s.kurt(),
                "P(<= -2)": (s <= -2).mean(), "P(<= -4)": (s <= -4).mean(), "P(>= +3)": (s >= 3).mean(),
            })
    return pd.DataFrame(rows).round(3)

print("-- ALL ACTIVE (transitions age -> age+1, labeled by age_dev = age+1) --")
print(age_stats(tr, [20, 22, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44]).to_string(index=False))

print("\n-- ROTATION PLAYERS (mpg_t >= 20) --")
print(age_stats(tr[tr["mpg"] >= 20], [25, 27, 29, 30, 32, 34, 36, 38, 39, 40, 41, 42, 43]).to_string(index=False))

print("\n=== 2. ATTRIBUTE-BY-ATTRIBUTE YEARLY MEAN & SD OF CHANGE (AGES 25-29, 30-34, 35-38, 39-44) ===")
tr["age_band"] = pd.cut(tr["age_next"], [18, 22, 24, 29, 34, 38, 60],
                        labels=["19-22", "23-24", "25-29", "30-34", "35-38", "39+"])
for ab in ["25-29", "30-34", "35-38", "39+"]:
    sub = tr[tr["age_band"] == ab]
    print(f"-- age_dev {ab} --")
    recs = []
    for k in ["ovr"] + [r for r in RATINGS15 if r != "hgt"]:
        col = "d1_ovr" if k == "ovr" else f"d1_{k}"
        row = {"attr": k}
        for arm in ["OLD", "PX8k", "PX9r"]:
            s = sub[sub["arm"] == arm][col]
            row[f"{arm}_mean"] = round(s.mean(), 2)
            row[f"{arm}_sd"] = round(s.std(), 2)
        recs.append(row)
    print(pd.DataFrame(recs).to_string(index=False))

print("\n=== 3. PERSISTENCE & MULTI-YEAR VARIANCE RATIO (UNFILTERED COHORTS FROM AGE t) ===")
# Check lag-1 autocorr of d1_ovr (residualized on age_next & ovr) AND Var(d_k) / (k * Var(d_1))
for ab_name, lo, hi in [("25-29", 25, 29), ("30-33", 30, 33), ("34-37", 34, 37), ("38+", 38, 44)]:
    print(f"-- Cohort start age {ab_name} --")
    for arm in ["OLD", "PX8k", "PX9r"]:
        s1 = pe_m[(pe_m["arm"] == arm) & (pe_m["age_next"].between(lo, hi)) & pe_m["valid_p1"] & pe_m["has_prev"]]
        # residualize d1_ovr and d1_ovr_prev by age_next
        r1 = s1["d1_ovr"] - s1.groupby("age_next")["d1_ovr"].transform("mean")
        r0 = s1["d1_ovr_prev"] - s1.groupby("age_next")["d1_ovr_prev"].transform("mean")
        ac1 = r1.corr(r0)
        # conditional drop given prev drop
        p_drop_given_drop = (s1.loc[s1["d1_ovr_prev"] <= -2, "d1_ovr"] <= -2).mean()
        p_drop_given_nodrop = (s1.loc[s1["d1_ovr_prev"] > -2, "d1_ovr"] <= -2).mean()
        # 3-year & 5-year variance ratio among valid_p3 / valid_p5
        s3 = pe_m[(pe_m["arm"] == arm) & (pe_m["age_next"].between(lo, hi)) & pe_m["valid_p3"]]
        s5 = pe_m[(pe_m["arm"] == arm) & (pe_m["age_next"].between(lo, hi)) & pe_m["valid_p5"]]
        v1 = s1["d1_ovr"].var()
        vr3 = (s3["d3_ovr"].var() / (3 * v1)) if len(s3) > 30 and v1 > 0 else np.nan
        vr5 = (s5["d5_ovr"].var() / (5 * v1)) if len(s5) > 30 and v1 > 0 else np.nan
        print(f"  {arm:4s}: n={len(s1):5d} ac1_resid={ac1:+.3f} P(d<=-2|prev<=-2)={p_drop_given_drop:.3f} vs P(d<=-2|prev>-2)={p_drop_given_nodrop:.3f} | VR3={vr3:.2f} (sd3={s3['d3_ovr'].std():.2f}, mean3={s3['d3_ovr'].mean():.2f}) | VR5={vr5:.2f} (sd5={s5['d5_ovr'].std():.2f}, mean5={s5['d5_ovr'].mean():.2f})")

print("\n=== 3B. NBA PERSISTENCE & VARIANCE RATIO OF BPM & MPG (1995-2025, min>=500 at t) ===")
nba_m = nba[nba["season"].between(1995, 2025)].sort_values(["slug", "season"]).copy()
ng = nba_m.groupby("slug")
for k in [1, 3, 5]:
    nba_m[f"s_p{k}"] = ng["season"].shift(-k)
    nba_m[f"bpm_p{k}"] = ng["bpm"].shift(-k)
    nba_m[f"mpg_p{k}"] = ng["mpg"].shift(-k)
    nba_m[f"valid_p{k}"] = nba_m[f"s_p{k}"] == nba_m["season"] + k
    nba_m[f"d{k}_bpm"] = np.where(nba_m[f"valid_p{k}"], nba_m[f"bpm_p{k}"] - nba_m["bpm"], np.nan)
    nba_m[f"d{k}_mpg"] = np.where(nba_m[f"valid_p{k}"], nba_m[f"mpg_p{k}"] - nba_m["mpg"], np.nan)
nba_m["d1_bpm_prev"] = ng["d1_bpm"].shift(1)
nba_m["has_prev"] = ng["season"].shift(1) == nba_m["season"] - 1
nba_m["age_next"] = nba_m["age"] + 1
for ab_name, lo, hi in [("25-29", 25, 29), ("30-33", 30, 33), ("34-37", 34, 37), ("38+", 38, 44)]:
    s1 = nba_m[(nba_m["min"] >= 500) & (nba_m["age_next"].between(lo, hi)) & nba_m["valid_p1"] & nba_m["has_prev"]]
    s3 = nba_m[(nba_m["min"] >= 500) & (nba_m["age_next"].between(lo, hi)) & nba_m["valid_p3"]]
    v1_bpm = s1["d1_bpm"].var()
    v1_mpg = s1["d1_mpg"].var()
    vr3_bpm = s3["d3_bpm"].var() / (3 * v1_bpm) if len(s3) > 15 and v1_bpm > 0 else np.nan
    vr3_mpg = s3["d3_mpg"].var() / (3 * v1_mpg) if len(s3) > 15 and v1_mpg > 0 else np.nan
    ac1_bpm = s1["d1_bpm"].corr(s1["d1_bpm_prev"])
    ac1_mpg = s1["d1_mpg"].corr(ng["d1_mpg"].shift(1).loc[s1.index])
    print(f"  NBA {ab_name}: n1={len(s1):4d} d1_bpm_sd={s1['d1_bpm'].std():.2f} ac1_bpm={ac1_bpm:+.3f} VR3_bpm={vr3_bpm:.2f} | d1_mpg_sd={s1['d1_mpg'].std():.2f} ac1_mpg={ac1_mpg:+.3f} VR3_mpg={vr3_mpg:.2f}")

print("\n=== 4. 50-59 OVR MARKOV TRANSITIONS & SOJOURN TIME (matched existing, yr 1..end-1) ===")
# Define states: <50, 50-59, 60+, RETIRED
def ovr_state(v):
    return np.where(v < 50, "<50", np.where(v <= 59, "50-59", "60+"))

pe_m["state_t"] = ovr_state(pe_m["ovr"])
pe_m["state_next"] = np.where(pe_m["retire_next"], "RETIRED",
                              np.where(pe_m["valid_p1"], ovr_state(pe_m["ovr_p1"]), "END_SIM"))

tr_st = pe_m[pe_m["state_next"] != "END_SIM"].copy()
print("-- Overall 1-year transition matrix from 50-59 (by arm) --")
p50 = tr_st[tr_st["state_t"] == "50-59"]
print(pd.crosstab(p50["arm"], p50["state_next"], normalize="index").round(4))

print("-- 1-year transition matrix FROM 50-59 BY AGE BAND --")
p50["age_bin"] = pd.cut(p50["age"], [17, 22, 24, 29, 33, 37, 60], labels=["<=22", "23-24", "25-29", "30-33", "34-37", "38+"])
ct_age = p50.groupby(["arm", "age_bin"], observed=False)["state_next"].value_counts(normalize=True).unstack("state_next").fillna(0).round(3)
ct_n = p50.groupby(["arm", "age_bin"], observed=False).size().rename("n")
print(ct_age.join(ct_n).to_string())

print("-- Entry INTO 50-59 (annual counts per league-season, 10y matched yr 1-8) --")
pe_e = tr_st[(tr_st["years"] == 10) & (tr_st["sim_yr"].between(1, 8))].copy()
# New entrants to 50-59 in season t+1: either rookie drafted into 50-59, or from <50, or from 60+
in_flow = pe_e[(pe_e["state_t"] != "50-59") & (pe_e["state_next"] == "50-59")]
n_ls = pe_e.groupby(["arm", "start", "seed", "season"]).ngroups // 3
print("Annual entries INTO 50-59 by origin state (per league-season):")
print((in_flow.groupby(["arm", "state_t"]).size() / n_ls).unstack("state_t").round(2))
out_flow = pe_e[(pe_e["state_t"] == "50-59") & (pe_e["state_next"] != "50-59")]
print("Annual exits OUT OF 50-59 by destination state (per league-season):")
print((out_flow.groupby(["arm", "state_next"]).size() / n_ls).unstack("state_next").round(2))

# Check rookie drafts directly into 50-59
rookies = pe_m[(pe_m["years"] == 10) & (pe_m["sim_yr"].between(1, 9)) & (pe_m["draftYear"] == pe_m["season"] - 1)]
print("Rookies entering at OVR 50-59 (per league-season):")
print((rookies[rookies["ovr"].between(50, 59)].groupby("arm").size() / (14 * 9)).round(2))

# Sojourn time in 50-59 (completed spells in 20y saves, seasons 1..18)
print("-- Sojourn time in 50-59 OVR (20y saves, spells starting at sim_yr >= 1) --")
s20 = pe_m[pe_m["years"] == 20].sort_values(["arm", "start", "seed", "pid", "season"]).copy()
for arm in ["OLD", "PX8k", "PX9r"]:
    sub = s20[s20["arm"] == arm]
    lengths = []
    censored = 0
    for (_, _, _), grp in sub.groupby(["start", "seed", "pid"]):
        ovrs = grp["ovr"].values
        yrs = grp["sim_yr"].values
        i = 0
        while i < len(ovrs):
            if 50 <= ovrs[i] <= 59 and yrs[i] >= 1:
                j = i
                while j + 1 < len(ovrs) and yrs[j + 1] == yrs[j] + 1 and 50 <= ovrs[j + 1] <= 59:
                    j += 1
                if yrs[j] == 19:
                    censored += 1
                else:
                    lengths.append(j - i + 1)
                i = j + 1
            else:
                i += 1
    s_len = pd.Series(lengths)
    print(f"  {arm:4s}: completed spells={len(s_len)} (right-censored={censored}) mean={s_len.mean():.2f} med={s_len.median():.1f} p75={s_len.quantile(0.75):.1f} p90={s_len.quantile(0.90):.1f} P(>=4yr)={(s_len>=4).mean():.3f} P(>=6yr)={(s_len>=6).mean():.3f}")

print("\n=== 5. 25-29 MATURE PLAYER STABILITY BY STARTING OVR BAND ===")
p25 = tr[(tr["age_next"].between(25, 29))].copy()
p25["ovr_band"] = pd.cut(p25["ovr"], [0, 49, 54, 59, 64, 100], labels=["<50", "50-54", "55-59", "60-64", "65+"])
res25 = p25.groupby(["ovr_band", "arm"], observed=False).agg(
    n=("d1_ovr", "count"),
    mean_d=("d1_ovr", "mean"),
    sd_d=("d1_ovr", "std"),
    p_flat=("d1_ovr", lambda x: (x.abs() <= 1).mean()),
    p_drop2=("d1_ovr", lambda x: (x <= -2).mean()),
    p_drop3=("d1_ovr", lambda x: (x <= -3).mean()),
    p_gain2=("d1_ovr", lambda x: (x >= 2).mean()),
    p_gain4=("d1_ovr", lambda x: (x >= 4).mean()),
).round(3)
print(res25.to_string())

print("\n=== 6. 20-SEASON CONFOUNDER CHECK (real vs generated rookies, sim_yr 0..19) ===")
s20["is_real_player"] = s20["real"].astype(bool)
c20 = s20.groupby(["arm", "sim_yr"]).agg(
    n_active=("pid", "count"),
    share_real=("is_real_player", "mean"),
    mean_ovr=("ovr", "mean"),
    n_50_59=("ovr", lambda x: x.between(50, 59).sum() / 4.0),
    n_60p=("ovr", lambda x: (x >= 60).sum() / 4.0),
    n_38p_m15=("age", lambda x: ((x >= 38) & (s20.loc[x.index, "mpg"] >= 15)).sum() / 4.0),
).round(2)
print(c20.loc[("PX9r", slice(None))].to_string())
print("-- Compare OLD vs PX9r at yr 5, 10, 15, 19 --")
print(c20.loc[(slice(None), [0, 5, 10, 15, 19]), :].to_string())
