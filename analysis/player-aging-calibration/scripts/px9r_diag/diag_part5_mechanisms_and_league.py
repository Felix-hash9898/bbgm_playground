"""
PX9r Growth Deep Diagnostic - Part 5:
1. Exact numerical anatomy of growthPD.basketball.json (L, R, phys, OVR delta mean/sd/p5 at ages 20..44)
2. League parity, young-player minute squeeze, payroll, and Fantasy Draft (fd) vs Historical (real)
3. Check 2018-2025-v1 draft calibration files if available locally
4. Check individual-player persistence in NBA vs PX9r using rank/percentile & 3-yr cumulative drop
"""
import json, glob
import numpy as np
import pandas as pd

DATA_DIR = "/tmp/claude-501/s/334024525060/scratchpad/data"
SPEC_PATH = "/Users/felixhuang/desktop/bbgm/zengm - playground/src/worker/core/player/growthPD.basketball.json"

with open(SPEC_PATH) as f:
    P = json.load(f)

def interp(age, ys):
    xs = P["knots"]
    if age <= xs[0]:
        return ys[0]
    for i in range(1, len(xs)):
        if age <= xs[i]:
            t = (age - xs[i - 1]) / (xs[i] - xs[i - 1])
            return ys[i - 1] + t * (ys[i] - ys[i - 1])
    return ys[-1]

OVR_W = {
    "hgt": 0.159, "stre": 0.0777, "spd": 0.123, "jmp": 0.051, "endu": 0.0632,
    "ins": 0.0126, "dnk": 0.0286, "ft": 0.0202, "fg": 0.01, "tp": 0.0726,
    "oiq": 0.133, "diq": 0.159, "drb": 0.059, "pss": 0.062, "reb": 0.01,
}

# 1. Monte Carlo exact one-step distribution of developPX on a typical 55-OVR player (all ratings=52) at each age 20..44
rng = np.random.default_rng(42)
def clip3(z):
    return np.clip(z, -3.0, 3.0)

def sim_px9r_step(age, base_r=52.0, n=50000):
    phys_keys = ["stre", "spd", "jmp", "endu"]
    deltas = {}
    for k in phys_keys:
        m = interp(age, P["phys"][k]["mean"])
        s = interp(age, P["phys"][k]["sd"])
        deltas[k] = m + s * clip3(rng.standard_normal(n))
    eta = interp(age, P["eta"])
    gam = interp(age, P["gam"])
    mu = interp(age, P["mu"])
    mc = P.get("mclip", 3.0)
    M = np.exp(eta * np.clip(rng.standard_normal(n), -mc, mc) - 0.5 * eta * eta)
    d = clip3(rng.standard_normal(n))
    g = [clip3(rng.standard_normal(n)) for _ in range(P["ngroups"])]
    kap = interp(age, P["kappa"]) if "kappa" in P else 0.0
    cc = clip3(rng.standard_normal(n)) if "kappa" in P else 0.0
    lcap = interp(age, P["lcap"])
    for j, k in enumerate(P["skills"]):
        e = kap * cc + gam * g[P["group"][j]] + np.sqrt(max(0.0, 1 - gam*gam - kap*kap)) * clip3(rng.standard_normal(n))
        L = np.maximum(0.0, interp(age, P["a"][k]) + interp(age, P["sigma"][k]) * e) * M
        cap = lcap * (P.get("iq_cap_scale", 1.2) if k in ("oiq", "diq") else 1.0)
        L = cap * np.tanh(L / cap)
        v = mu * d + np.sqrt(max(0.0, 1 - mu*mu)) * clip3(rng.standard_normal(n))
        R = np.maximum(0.0, interp(age, P["rho"][k]) + interp(age, P["tau"][k]) * v)
        deltas[k] = L - R
    # weighted OVR raw change (including fudgeFactor ~ 1.22 in 50-68 range!)
    d_raw = sum(OVR_W[k] * deltas[k] for k in deltas)
    d_ovr = d_raw * (1.0 + 4.0 / 18.0)  # slope in [50, 68]
    return deltas, d_ovr

print("=== 1. EXACT ONE-STEP PX9r PARAMETER ANATOMY (base=52, n=50,000, no coaching) ===")
rows = []
for a in [21, 24, 26, 28, 30, 32, 34, 36, 38, 40, 42, 44]:
    ds, dovr = sim_px9r_step(a)
    rows.append({
        "age": a,
        "E[d_ovr]": round(dovr.mean(), 3),
        "sd[d_ovr]": round(dovr.std(), 3),
        "p05": round(np.quantile(dovr, 0.05), 2),
        "p01": round(np.quantile(dovr, 0.01), 2),
        "P(<=-3)": round((dovr <= -3).mean(), 4),
        "E[spd]": round(ds["spd"].mean(), 2),
        "E[endu]": round(ds["endu"].mean(), 2),
        "E[oiq]": round(ds["oiq"].mean(), 2),
        "E[diq]": round(ds["diq"].mean(), 2),
        "E[tp]": round(ds["tp"].mean(), 2),
        "rho_oiq": round(interp(a, P["rho"]["oiq"]), 2),
        "rho_diq": round(interp(a, P["rho"]["diq"]), 2),
        "rho_tp": round(interp(a, P["rho"]["tp"]), 2),
        "a_oiq": round(interp(a, P["a"]["oiq"]), 2),
    })
print(pd.DataFrame(rows).to_string(index=False))

# Also test counterfactual: what if the 4 physical attributes shared a common decline factor (e.g. corr=0.7 with d)?
print("\n=== 1B. QUICK ANALYTIC SENSITIVITY ON SD(d_ovr) AT AGE 36 (why SD is so small) ===")
# Compare independent phys vs shared phys+skill shock (same means!)
ds36, dovr36 = sim_px9r_step(36)
print(f"Current PX9r age 36 (indep phys, current rho/tau): mean={dovr36.mean():.3f}, sd={dovr36.std():.3f}, p05={np.quantile(dovr36, 0.05):.2f}, P(<=-3)={(dovr36<=-3).mean():.4f}")

# ------------------------------------------------------------------
# 2. LEAGUE PARITY, YOUNG MINUTE SQUEEZE, & FANTASY DRAFT CHECK
# ------------------------------------------------------------------
pe = pd.read_pickle(f"{DATA_DIR}/pool_existing.pkl")
pn = pd.read_pickle(f"{DATA_DIR}/pool_new.pkl")
te = pd.read_pickle(f"{DATA_DIR}/teams_existing.pkl")
tn = pd.read_pickle(f"{DATA_DIR}/teams_new.pkl")

cell_arms = pe.groupby(["start", "seed", "years"])["arm"].nunique()
matched_cells = cell_arms[cell_arms == 3].reset_index()[["start", "seed", "years"]]
pe_m = pe.merge(matched_cells, on=["start", "seed", "years"], how="inner")
te_m = te.merge(matched_cells[["start", "seed"]], on=["start", "seed"], how="inner")

pe_m["sim_yr"] = pe_m["season"] - pe_m["start"]
pn["sim_yr"] = pn["season"] - pn["start"]

# Add years to te_m
yr_map = pe_m[["start", "seed", "years"]].drop_duplicates()
te_m = te_m.merge(yr_map, on=["start", "seed"], how="left")
te_m["sim_yr"] = te_m["season"] - te_m["start"]
te_m["wpct"] = te_m["won"] / (te_m["won"] + te_m["lost"])

print("\n=== 2. LEAGUE PARITY BY SIM_YR BIN (20y matched existing) ===")
te20 = te_m[te_m["years"] == 20].copy()
te20["yr_bin"] = pd.cut(te20["sim_yr"], [-1, 0, 4, 9, 14, 19], labels=["yr0", "yr1-4", "yr5-9", "yr10-14", "yr15-19"])
par20 = te20.groupby(["yr_bin", "arm", "start", "seed", "season"], observed=True).agg(
    wpct_sd=("wpct", "std"),
    n60w=("won", lambda x: (x >= 60).sum()),
    n20l=("won", lambda x: (x <= 20).sum()),
    avgAge=("avgAge", "mean"),
).reset_index().groupby(["yr_bin", "arm"], observed=True).mean(numeric_only=True).round(3)
print(par20[["wpct_sd", "n60w", "n20l", "avgAge"]].to_string())

print("\n=== 3. YOUNG MINUTE SQUEEZE & AGE SHARE OF LEAGUE MINUTES (20y matched existing) ===")
pe20 = pe_m[pe_m["years"] == 20].copy()
pe20["yr_bin"] = pd.cut(pe20["sim_yr"], [-1, 0, 4, 9, 14, 19], labels=["yr0", "yr1-4", "yr5-9", "yr10-14", "yr15-19"])
pe20["age_g"] = pd.cut(pe20["age"], [17, 22, 24, 29, 33, 37, 60], labels=["<=22", "23-24", "25-29", "30-33", "34-37", "38+"])
min_tot = pe20.groupby(["yr_bin", "arm"], observed=True)["min"].sum()
min_by_ag = pe20.groupby(["yr_bin", "arm", "age_g"], observed=True)["min"].sum() / min_tot
print("Share of total league minutes by age group (20y matched):")
print(min_by_ag.unstack("age_g").round(4).to_string())

print("\n=== 4. FANTASY DRAFT (fd) vs REAL (real) IN POOL_NEW (yr5-9, matched seeds) ===")
pn59 = pn[pn["sim_yr"].between(5, 9)].copy()
pn59["in_50_59"] = pn59["ovr"].between(50, 59)
pn59["c38_m15"] = (pn59["age"] >= 38) & (pn59["mpg"] >= 15)
pn59["c40_m20"] = (pn59["age"] >= 40) & (pn59["mpg"] >= 20)
pn59["in_50_59_25_29"] = pn59["in_50_59"] & pn59["age"].between(25, 29)
pn59["in_50_59_30p"] = pn59["in_50_59"] & (pn59["age"] >= 30)
print(pn59.groupby(["kind", "arm", "start", "seed", "season"]).agg(
    n_50_59=("in_50_59", "sum"),
    n_50_59_25_29=("in_50_59_25_29", "sum"),
    n_50_59_30p=("in_50_59_30p", "sum"),
    n38_m15=("c38_m15", "sum"),
    n40_m20=("c40_m20", "sum"),
    mean_ovr=("ovr", "mean"),
).reset_index().groupby(["kind", "arm"]).mean(numeric_only=True).round(2).to_string())
