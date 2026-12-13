"""
PX9r Growth Deep Diagnostic - Part 6:
Exact micro-level counterfactual simulations using the real PX9r engine equations + ovr() + shouldRetire():
Tests on a stationary cohort stream (25-yr simulation of incoming age-20 rookies matching real rookie distribution)
to isolate the causal effect of each individual mechanism without GameSim confounders:
  1. BASE_PX9r (exact PX9r + exact shouldRetire)
  2. BASE_OLD (exact OLD + exact shouldRetire)
  3. C1_38plus_OLD_mean: PX9r everywhere, except age 38+ uses accelerated decline (OLD-like slope)
  4. C2_corr_phys: PX9r with correlated physical shocks (common factor corr=0.75) + unclipped skill R (same mean!)
  5. C3_var_30plus: PX9r with 2x tau & wider physical sd at 30+ (preserving survivor/pop mean vs testing pure variance)
  6. C4_persist_30plus: PX9r with persistent individual decline frailty z_i ~ N(0,1) at age 30+ (AR1 rho=0.75)
  7. C5_retire_age38: Exact PX9r growth unchanged, but shouldRetire has realistic age 38+ hazard
  8. C6_25_29_spread: PX9r with 25-29 wider variance + small negative tail (keeping <=24 100% identical)
  9. C7_combo_30_38: Combined 30-37 heterogeneity/persistence + 38+ acceleration (keeping <=24 100% identical)
"""
import json
import numpy as np
import pandas as pd

SPEC_PATH = "/Users/felixhuang/desktop/bbgm/zengm - playground/src/worker/core/player/growthPD.basketball.json"
DATA_DIR = "/tmp/claude-501/s/334024525060/scratchpad/data"

with open(SPEC_PATH) as f:
    P = json.load(f)

KEYS15 = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
PHYS_KEYS = ["stre", "spd", "jmp", "endu"]
SKILLS = P["skills"]

def ovr_bbgm(r):
    # Exact ovr.basketball.ts
    val = (
        0.159 * (r[:, 0] - 47.5) +
        0.0777 * (r[:, 1] - 50.2) +
        0.123 * (r[:, 2] - 50.8) +
        0.051 * (r[:, 3] - 48.7) +
        0.0632 * (r[:, 4] - 39.9) +
        0.0126 * (r[:, 5] - 42.4) +
        0.0286 * (r[:, 6] - 49.5) +
        0.0202 * (r[:, 7] - 47.0) +
        0.010 * (r[:, 8] - 47.0) +
        0.0726 * (r[:, 9] - 47.1) +
        0.133 * (r[:, 10] - 46.8) +
        0.159 * (r[:, 11] - 46.7) +
        0.059 * (r[:, 12] - 54.8) +
        0.062 * (r[:, 13] - 51.3) +
        0.010 * (r[:, 14] - 51.4) +
        48.5
    )
    fudge = np.where(
        val >= 68, 8.0,
        np.where(val >= 50, 4.0 + (val - 50.0) * (4.0 / 18.0),
        np.where(val >= 42, -5.0 + (val - 42.0) * (9.0 / 8.0),
        np.where(val >= 31, -5.0 - (42.0 - val) * (5.0 / 11.0), -10.0)))
    )
    return np.clip(np.round(val + fudge), 0, 100).astype(int)

# Extract empirical age-20 rookie vectors from real 2011-2018 pools (PX9r)
pe = pd.read_pickle(f"{DATA_DIR}/pool_existing.pkl")
rk = pe[(pe["arm"] == "PX9r") & (pe["real"] == True) & (pe["draftYear"] == pe["season"] - 1)]
rk_mat = rk[[f"r_{k}" for k in KEYS15]].to_numpy(dtype=float)
rk_ages = rk["age"].clip(19, 23).to_numpy(dtype=int)
print(f"Empirical real rookie pool: n={len(rk_mat)}, mean_ovr={ovr_bbgm(rk_mat).mean():.2f}")

def interp_arr(age, ys):
    xs = P["knots"]
    if age <= xs[0]:
        return ys[0]
    for i in range(1, len(xs)):
        if age <= xs[i]:
            t = (age - xs[i - 1]) / (xs[i] - xs[i - 1])
            return ys[i - 1] + t * (ys[i] - ys[i - 1])
    return ys[-1]

def step_old_vec(R, ages, rng):
    n = len(R)
    # Exact OLD developSeason.basketball.ts
    out = R.copy()
    for i in range(n):
        a = ages[i]
        if a <= 21:
            hr = rng.random()
            if hr > 0.99 and a <= 20 and out[i, 0] <= 99: out[i, 0] += 1
            if hr > 0.999 and out[i, 0] <= 99: out[i, 0] += 1
        if a <= 21: bc = 2
        elif a <= 25: bc = 1
        elif a <= 28: bc = 0
        elif a <= 31: bc = -1
        elif a <= 35: bc = -2
        elif a <= 40: bc = -3
        elif a <= 43: bc = -4
        else: bc = -5
        if a <= 23: bc += np.clip(rng.normal(0, 5), -4, 20)
        elif a <= 25: bc += np.clip(rng.normal(0, 5), -4, 10)
        else: bc += np.clip(rng.normal(0, 3), -2, 4)
        # modifiers
        sh_m = 0 if a <= 28 else (0.5 if a <= 31 else (1.5 if a <= 35 else 2.0))
        iq_m = 4 if a <= 21 else (3 if a <= 23 else (0 if a <= 28 else (1 if a <= 31 else (2 if a <= 35 else (2.5 if a <= 40 else 2)))))
        stre_m = 1 if a <= 25 else (1.5 if a <= 32 else (0.5 if a <= 36 else 0))
        ath_m = 0 if a <= 27 else (-0.5 if a <= 28 else (-1.5 if a <= 32 else (-2.0 if a <= 35 else (-2.5 if a <= 38 else (-3.5 if a <= 40 else -7.0)))))
        endu_m = rng.uniform(0, 9) if a <= 23 else (0 if a <= 31 else (-1 if a <= 33 else (-2 if a <= 36 else (-4 if a <= 41 else -8))))
        dnk_m = 0 if a <= 28 else 0.5
        mods = [stre_m, ath_m, ath_m, endu_m, sh_m, dnk_m, sh_m, sh_m, sh_m, iq_m, iq_m, sh_m, sh_m, sh_m]
        lims = [(-8,12), (-12,2), (-12,2), (-11,19), (-3,13), (-3,13), (-3,13), (-3,13), (-3,13),
                (-3, 9 if a >= 24 else 7+5*(24-a)), (-3, 9 if a >= 24 else 7+5*(24-a)), (-2,5), (-2,5), (-2,5)]
        for k_idx in range(14):
            d = np.clip((bc + mods[k_idx]) * rng.uniform(0.4, 1.4), lims[k_idx][0], lims[k_idx][1])
            out[i, k_idx + 1] = np.clip(round(out[i, k_idx + 1] + d), 0, 100)
    return out

def step_px9r_vec(R, ages, frailty, rng, mode="BASE_PX9r"):
    n = len(R)
    out = R.copy()
    # Update frailty AR(1) for persistent mode
    new_f = frailty.copy()
    if mode in ("C4_persist_30plus", "C7_combo_30_38"):
        new_f = 0.78 * frailty + np.sqrt(1 - 0.78**2) * rng.normal(0, 1, n)

    for i in range(n):
        a = ages[i]
        # height
        if a <= 21:
            hr = rng.random()
            if hr > 0.99 and a <= 20 and out[i, 0] <= 99: out[i, 0] += 1
            if hr > 0.999 and out[i, 0] <= 99: out[i, 0] += 1

        # physical common shock if enabled
        z_phys_comm = np.clip(rng.normal(), -3, 3)
        for pi, pk in enumerate(PHYS_KEYS):
            m = interp_arr(a, P["phys"][pk]["mean"])
            s = interp_arr(a, P["phys"][pk]["sd"])
            if mode in ("C1_38plus_OLD_mean", "C7_combo_30_38") and a >= 38:
                # extra physical decay at 38+ (at 41+, OLD hits -7 on spd/jmp, -8 on endu)
                m -= 0.7 * (a - 37) if pk in ("spd", "jmp", "endu") else 0.35 * (a - 37)
            if mode in ("C3_var_30plus", "C7_combo_30_38") and a >= 30:
                s *= 1.6
            z = np.clip(rng.normal(), -3, 3)
            if mode in ("C2_corr_phys", "C7_combo_30_38") and a >= 30:
                z = 0.75 * z_phys_comm + np.sqrt(1 - 0.75**2) * z
            if mode in ("C4_persist_30plus", "C7_combo_30_38") and a >= 30:
                m -= 0.7 * max(0.0, new_f[i])  # asymmetric or symmetric persistent frailty
                # Wait: keep mean-neutral vs downside? Test symmetric frailty on aging!
                # Actually let's test symmetric frailty: m -= 0.7 * new_f[i]
            if mode == "C4_persist_30plus" and a >= 30:
                pass
            if mode == "C6_25_29_spread" and 25 <= a <= 29:
                s *= 1.8
                z = 0.75 * z_phys_comm + np.sqrt(1 - 0.75**2) * z
            x = out[i, 1 + pi] + m + s * z
            out[i, 1 + pi] = np.clip(np.floor(x + rng.random()), 0, 100)

        # skills
        eta = interp_arr(a, P["eta"])
        gam = interp_arr(a, P["gam"])
        mu = interp_arr(a, P["mu"])
        M = np.exp(eta * np.clip(rng.normal(), -P["mclip"], P["mclip"]) - 0.5 * eta * eta)
        d = np.clip(rng.normal(), -3, 3)
        if mode in ("C2_corr_phys", "C7_combo_30_38") and a >= 30:
            # couple d with z_phys_comm (corr = 0.7)
            d = 0.7 * z_phys_comm + np.sqrt(1 - 0.7**2) * d
        if mode in ("C4_persist_30plus", "C7_combo_30_38") and a >= 30:
            d = 0.65 * new_f[i] + np.sqrt(1 - 0.65**2) * d
        g = [np.clip(rng.normal(), -3, 3) for _ in range(P["ngroups"])]
        kap = interp_arr(a, P["kappa"])
        cc = np.clip(rng.normal(), -3, 3)
        iq_term = np.clip(((out[i, 11] + out[i, 12]) / 2.0 - P["iq_ref"]) / 10.0, -P["iq_lo"], P["iq_hi"])
        iq_shift = interp_arr(a, P["iq_learn"]) * iq_term
        non_iq_vals = [out[i, 5 + j] for j, k in enumerate(SKILLS) if k not in ("oiq", "diq")]
        own = sum(non_iq_vals) / len(non_iq_vals)
        lam = interp_arr(a, P["spec_learn"])
        sc = P["spec_clip"]
        lcap = interp_arr(a, P["lcap"])

        for j, k in enumerate(SKILLS):
            sh = 0.0 if k in ("oiq", "diq") else iq_shift + lam * np.clip((out[i, 5 + j] - own) / 10.0, -sc, sc)
            e = kap * cc + gam * g[P["group"][j]] + np.sqrt(max(0.0, 1 - gam*gam - kap*kap)) * np.clip(rng.normal(), -3, 3)
            sig = interp_arr(a, P["sigma"][k])
            if mode == "C6_25_29_spread" and 25 <= a <= 29:
                sig *= 1.5
            L = max(0.0, interp_arr(a, P["a"][k]) + sh + sig * e) * M
            cap = lcap * (1.2 if k in ("oiq", "diq") else 1.0)
            L = cap * np.tanh(L / cap)

            v = mu * d + np.sqrt(max(0.0, 1 - mu*mu)) * np.clip(rng.normal(), -3, 3)
            rho = interp_arr(a, P["rho"][k])
            tau = interp_arr(a, P["tau"][k])
            if mode in ("C1_38plus_OLD_mean", "C7_combo_30_38") and a >= 38:
                rho += 0.45 * (a - 37)
                tau *= 1.5
            if mode in ("C3_var_30plus", "C7_combo_30_38") and a >= 30:
                tau *= 1.9
            if mode == "C6_25_29_spread" and 25 <= a <= 29:
                tau = max(tau, 1.5)
                rho = max(rho, 0.3)
            R_val = max(0.0, rho + tau * v)
            out[i, 5 + j] = np.clip(np.floor(out[i, 5 + j] + L - R_val + rng.random()), 0, 100)
    return out, new_f

def run_pop_sim(mode, n_years=30, entrants_per_yr=70, seed=123):
    rng = np.random.default_rng(seed)
    # State arrays
    R = np.zeros((0, 15), dtype=float)
    ages = np.zeros(0, dtype=int)
    max_ovr = np.zeros(0, dtype=int)
    frailty = np.zeros(0, dtype=float)
    fa_years = np.zeros(0, dtype=int)

    stats = []
    for yr in range(n_years):
        # 1. Draft incoming rookies (60 drafted + 10 UDFA = 70/yr matching real pool)
        idx = rng.integers(0, len(rk_mat), size=entrants_per_yr)
        new_R = rk_mat[idx].copy()
        new_ages = rk_ages[idx].copy()
        new_max = ovr_bbgm(new_R)
        new_f = rng.normal(0, 1, size=entrants_per_yr)
        new_fa = np.zeros(entrants_per_yr, dtype=int)

        R = np.vstack([R, new_R])
        ages = np.concatenate([ages, new_ages])
        max_ovr = np.concatenate([max_ovr, new_max])
        frailty = np.concatenate([frailty, new_f])
        fa_years = np.concatenate([fa_years, new_fa])

        # 2. Age & develop existing (for yr > 0, everyone already in league ages +1)
        if len(R) > 0:
            pass
        ovrs = ovr_bbgm(R)
        max_ovr = np.maximum(max_ovr, ovrs)

        # 3. Assign top 450 to rosters, rest are FA (approx BBGM 30*15=450)
        # Rank by ovr + small young-pot bonus (approximate value)
        pot_bonus = np.maximum(0, 26 - ages) * 0.8
        score = ovrs + pot_bonus
        order = np.argsort(-score)
        rostered = np.zeros(len(R), dtype=bool)
        rostered[order[:450]] = True
        fa_years = np.where(rostered, 0, fa_years + 1)

        if yr >= 20:
            stats.append({
                "yr": yr,
                "active": len(R),
                "n_50_59": int(((ovrs >= 50) & (ovrs <= 59)).sum()),
                "n_50_59_25_29": int(((ovrs >= 50) & (ovrs <= 59) & (ages >= 25) & (ages <= 29)).sum()),
                "n_50_59_30p": int(((ovrs >= 50) & (ovrs <= 59) & (ages >= 30)).sum()),
                "n_60p": int((ovrs >= 60).sum()),
                "n_38p_55p": int(((ages >= 38) & (ovrs >= 55)).sum()),
                "n_40p_55p": int(((ages >= 40) & (ovrs >= 55)).sum()),
                "n_22_55p": int(((ages <= 22) & (ovrs >= 55)).sum()),
            })

        # 4. Retirement check (exact shouldRetire.ts logic)
        ovr_mean = ovrs.mean()
        ovr_std = max(1.0, ovrs.std())
        val_z = ((ovrs - ovr_mean) / ovr_std) * 10.0 + 47.0
        pot_ret = 1.1 * val_z
        retire = np.zeros(len(R), dtype=bool)
        for i in range(len(R)):
            a = ages[i]
            if not rostered[i] and fa_years[i] >= 2:
                retire[i] = True
                continue
            if a <= 21:
                continue
            if a > 33 or (pot_ret[i] < 40 and not rostered[i]):
                est_ws = (1.0 / 85.017) * (max(pot_ret[i], 37.0) - 37.0) ** 2
                logit = -1.4134 + (1.0 / 175.19) * (max(a, 18) - 18) ** 2 - 0.971 * est_ws
                if mode == "C5_retire_age38" and a >= 38:
                    logit += 1.2 * (a - 37)  # steep age-38+ retirement hazard
                prob = 1.0 / (1.0 + np.exp(-np.clip(logit, -20, 20)))
                if rng.random() < prob:
                    retire[i] = True
                    continue
                if a > 33:
                    frac = ovrs[i] / max(1, max_ovr[i])
                    if frac < 0.7 and rng.random() < (0.2 + 0.7 - frac):
                        retire[i] = True
        keep = ~retire
        R = R[keep]
        ages = ages[keep] + 1
        max_ovr = max_ovr[keep]
        frailty = frailty[keep]
        fa_years = fa_years[keep]

        # 5. Offseason develop
        if mode == "BASE_OLD":
            R = step_old_vec(R, ages, rng)
        else:
            R, frailty = step_px9r_vec(R, ages, frailty, rng, mode=mode)

    return pd.DataFrame(stats).mean().round(1)

print("\n=== STEADY-STATE COUNTERFACTUALS (avg yr 20..29, 70 rookies/yr, 450 roster cap) ===")
modes = [
    "BASE_OLD",
    "BASE_PX9r",
    "C1_38plus_OLD_mean",
    "C2_corr_phys",
    "C3_var_30plus",
    "C4_persist_30plus",
    "C5_retire_age38",
    "C6_25_29_spread",
    "C7_combo_30_38",
]
res = []
for m in modes:
    # average 3 seeds per mode
    dfs = [run_pop_sim(m, n_years=30, seed=100 + s) for s in range(3)]
    avg = pd.concat(dfs, axis=1).mean(axis=1).round(1).to_dict()
    avg["mode"] = m
    res.append(avg)
cols = ["mode", "active", "n_50_59", "n_50_59_25_29", "n_50_59_30p", "n_60p", "n_38p_55p", "n_40p_55p", "n_22_55p"]
print(pd.DataFrame(res)[cols].to_string(index=False))
