"""
Fast Vectorized Candidate Mechanism Screener for PX9r Growth R&D.
Uses exact random-mode incoming rookies (70/yr from random_rookie_pool.pkl),
exact developPX equations + OVR + shouldRetire + 450-player roster cap,
and tracks:
- 50-59 bloat (total, 25-29, 30+), n_60p, n_38p_55p, n_40p_55p, n_42p_55p
- Delta OVR by age band (19-24, 25-29, 30-33, 34-37, 38+), SD, p_drop3, p_drop4
- Star (24-27 >=66 OVR) survival to 31, 35, 37 (>=55 roster, >=64 star)
- Veteran final played age (reached 28+ >=53 OVR): mean, p90, p_38p, p_40p
- 30-36 3-yr VR3 and corr(d1, d3)
- Archetype differences at 34-37 (High-3PT/IQ vs Low-3PT Athletic)
- 19-24 protection metrics (mean, SD, p_drop3, tp mean gain, high-OVR bust)
"""
import json
import time
import numpy as np
import pandas as pd

SPEC_PATH = "/tmp/bbgm-px9r-cand-20261213/src/worker/core/player/growthPD.basketball.json"
ROOKIE_PATH = "/Users/felixhuang/.gemini/antigravity-cli/brain/8913dca0-2ef4-42b5-8b03-95a543ee752b/scratch/random_rookie_pool.pkl"

with open(SPEC_PATH) as f:
    P = json.load(f)

KEYS15 = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
PHYS_KEYS = ["stre", "spd", "jmp", "endu"]
SKILLS = P["skills"]  # 10 skills in order: ins, dnk, ft, fg, tp, oiq, diq, drb, pss, reb
SKILL_GROUPS = np.array(P["group"], dtype=int)

rk_df = pd.read_pickle(ROOKIE_PATH)
RK_MAT = rk_df[KEYS15].to_numpy(dtype=float)
RK_AGES = rk_df["age"].to_numpy(dtype=int)


def ovr_bbgm(r):
    val = (
        0.159 * (r[:, 0] - 47.5)
        + 0.0777 * (r[:, 1] - 50.2)
        + 0.123 * (r[:, 2] - 50.8)
        + 0.051 * (r[:, 3] - 48.7)
        + 0.0632 * (r[:, 4] - 39.9)
        + 0.0126 * (r[:, 5] - 42.4)
        + 0.0286 * (r[:, 6] - 49.5)
        + 0.0202 * (r[:, 7] - 47.0)
        + 0.010 * (r[:, 8] - 47.0)
        + 0.0726 * (r[:, 9] - 47.1)
        + 0.133 * (r[:, 10] - 46.8)
        + 0.159 * (r[:, 11] - 46.7)
        + 0.059 * (r[:, 12] - 54.8)
        + 0.062 * (r[:, 13] - 51.3)
        + 0.010 * (r[:, 14] - 51.4)
        + 48.5
    )
    fudge = np.where(
        val >= 68,
        8.0,
        np.where(
            val >= 50,
            4.0 + (val - 50.0) * (4.0 / 18.0),
            np.where(
                val >= 42,
                -5.0 + (val - 42.0) * (9.0 / 8.0),
                np.where(val >= 31, -5.0 - (42.0 - val) * (5.0 / 11.0), -10.0),
            ),
        ),
    )
    return np.clip(np.round(val + fudge), 0, 100).astype(int)


# Precompute lookup tables for ages 18..55 (vectorized!)
def build_base_tables():
    knots = np.array(P["knots"], dtype=float)
    ages = np.arange(0, 60, dtype=float)
    def interp_curve(ys):
        return np.interp(ages, knots, np.array(ys, dtype=float))

    t = {
        "phys_mean": np.stack([interp_curve(P["phys"][k]["mean"]) for k in PHYS_KEYS], axis=1),  # [60, 4]
        "phys_sd": np.stack([interp_curve(P["phys"][k]["sd"]) for k in PHYS_KEYS], axis=1),
        "a": np.stack([interp_curve(P["a"][k]) for k in SKILLS], axis=1),  # [60, 10]
        "sigma": np.stack([interp_curve(P["sigma"][k]) for k in SKILLS], axis=1),
        "rho": np.stack([interp_curve(P["rho"][k]) for k in SKILLS], axis=1),
        "tau": np.stack([interp_curve(P["tau"][k]) for k in SKILLS], axis=1),
        "eta": interp_curve(P["eta"]),
        "gam": interp_curve(P["gam"]),
        "mu": interp_curve(P["mu"]),
        "kappa": interp_curve(P["kappa"]),
        "iq_learn": interp_curve(P["iq_learn"]),
        "spec_learn": interp_curve(P["spec_learn"]),
        "lcap": interp_curve(P["lcap"]),
    }
    return t


BASE_T = build_base_tables()


def step_old(R, ages, rng):
    out = R.copy()
    n = len(R)
    for i in range(n):
        a = int(ages[i])
        if a <= 21:
            hr = rng.random()
            if hr > 0.99 and a <= 20 and out[i, 0] <= 99:
                out[i, 0] += 1
            if hr > 0.999 and out[i, 0] <= 99:
                out[i, 0] += 1
        if a <= 21:
            bc = 2
        elif a <= 25:
            bc = 1
        elif a <= 28:
            bc = 0
        elif a <= 31:
            bc = -1
        elif a <= 35:
            bc = -2
        elif a <= 40:
            bc = -3
        elif a <= 43:
            bc = -4
        else:
            bc = -5
        if a <= 23:
            bc += np.clip(rng.normal(0, 5), -4, 20)
        elif a <= 25:
            bc += np.clip(rng.normal(0, 5), -4, 10)
        else:
            bc += np.clip(rng.normal(0, 3), -2, 4)
        sh_m = 0 if a <= 28 else (0.5 if a <= 31 else (1.5 if a <= 35 else 2.0))
        iq_m = 4 if a <= 21 else (3 if a <= 23 else (0 if a <= 28 else (1 if a <= 31 else (2 if a <= 35 else (2.5 if a <= 40 else 2)))))
        stre_m = 1 if a <= 25 else (1.5 if a <= 32 else (0.5 if a <= 36 else 0))
        ath_m = 0 if a <= 27 else (-0.5 if a <= 28 else (-1.5 if a <= 32 else (-2.0 if a <= 35 else (-2.5 if a <= 38 else (-3.5 if a <= 40 else -7.0)))))
        endu_m = rng.uniform(0, 9) if a <= 23 else (0 if a <= 31 else (-1 if a <= 33 else (-2 if a <= 36 else (-4 if a <= 41 else -8))))
        dnk_m = 0 if a <= 28 else 0.5
        mods = [stre_m, ath_m, ath_m, endu_m, sh_m, dnk_m, sh_m, sh_m, sh_m, iq_m, iq_m, sh_m, sh_m, sh_m]
        lims = [
            (-8, 12), (-12, 2), (-12, 2), (-11, 19),
            (-3, 13), (-3, 13), (-3, 13), (-3, 13), (-3, 13),
            (-3, 9 if a >= 24 else 7 + 5 * (24 - a)),
            (-3, 9 if a >= 24 else 7 + 5 * (24 - a)),
            (-2, 5), (-2, 5), (-2, 5),
        ]
        for k in range(14):
            d = np.clip((bc + mods[k]) * rng.uniform(0.4, 1.4), lims[k][0], lims[k][1])
            out[i, k + 1] = np.clip(round(out[i, k + 1] + d), 0, 100)
    return out


def step_px9r_cfg(R, ages, frailty, rng, cfg):
    """
    Parameterized PX9r step (strictly unchanged for ages <= 29 unless cfg explicitly sets C-stage 25-29).
    cfg keys:
      38+ Stage A:
        a_phys_slope: extra phys decay per yr above 37 for spd/jmp/endu (stre gets 0.5x, or custom dict)
        a_phys_cap: cap on (age-37) for phys decay (default 8 -> up to 45+)
        a_phys_sd_mult: multiplier on phys sd at 38+
        a_rho_slope: extra rho per yr above 37 (skills)
        a_rho_unshield_38: add offset to rho at 38+ for negative-rho skills (e.g. pull up tp/ft/reb/diq floor)
        a_tau_mult_38: multiplier on tau at 38+
        a_learn_38_decay: multiplier on L at 38+ (e.g. 0.5 or decay with age)
      30-38 Stage B:
        b_phys_mult: scale or shift phys mean at 30-37 (dict or scalar shift)
        b_phys_sd_mult: scale phys sd at 30-37
        b_phys_corr: correlation of physical draws with common physical shock z_phys (0..1) at age >= b_start
        b_phys_d_corr: correlation between skill decline common factor d and z_phys at age >= b_start
        b_phys_link_c: weight c for avg physical drop -> extra skill decline R += c * max(0, -avg_dp)
        b_rho_shift: additive shift to rho at 30-37 (or per-skill array [10])
        b_rho_floor: minimum floor on rho at age >= 30 (prevents negative-rho total shielding)
        b_tau_mult: multiplier on tau at 30-37
        b_asym_p, b_asym_phys, b_asym_skill: uncompensated bad-aging-year shock at 30+ (prob p, shift on phys & skill)
        b_persist_ar: AR(1) rho for persistent frailty z_i at 30+ (0 = off)
        b_persist_phys: extra phys shift per unit frailty (or max(0, z_i) if asym)
        b_persist_d_corr: weight of frailty in skill decline d
        b_persist_asym: bool, if True only positive frailty hurts (or asymmetric slope: high risk worse, durable mild protection)
        b_start: age threshold for Stage B (default 30)
      25-29 Stage C (only if testing Stage C later):
        c_25_29_phys_sd_mult, c_25_29_sigma_mult, c_25_29_tau_mult, c_25_29_rho_shift
    """
    n = len(R)
    out = R.copy()
    a_idx = np.clip(ages, 0, 59).astype(int)

    # 1. Height
    hr = rng.random(n)
    m21 = ages <= 21
    m20 = ages <= 20
    out[m21 & m20 & (hr > 0.99) & (out[:, 0] <= 99), 0] += 1
    out[m21 & (hr > 0.999) & (out[:, 0] <= 99), 0] += 1

    before_phys = out[:, 1:5].copy()

    # Update persistent frailty for age >= b_start (keep frailty=0 below b_start so <=29 untouched!)
    b_start = cfg.get("b_start", 30)
    ar = cfg.get("b_persist_ar", 0.0)
    new_f = frailty.copy()
    if ar > 0:
        m_b = ages >= b_start
        eps = np.clip(rng.normal(0, 1, n), -3, 3)
        # First year entering 30 (when frailty still untouched / or initialized from 0): stationary draw
        first_30 = (ages == b_start) & (frailty == 0.0)
        new_f[m_b] = ar * frailty[m_b] + np.sqrt(1.0 - ar * ar) * eps[m_b]
        new_f[first_30] = eps[first_30]

    # 2. Physical [n, 4]
    pm = BASE_T["phys_mean"][a_idx].copy()
    ps = BASE_T["phys_sd"][a_idx].copy()

    m30 = ages >= b_start
    m30_37 = (ages >= b_start) & (ages <= 37)
    m38 = ages >= 38
    m25_29 = (ages >= 25) & (ages <= 29)

    if cfg.get("b_phys_shift") is not None:
        pm[m30] += np.array(cfg["b_phys_shift"])
    if cfg.get("b_phys_sd_mult", 1.0) != 1.0:
        ps[m30] *= cfg["b_phys_sd_mult"]

    # Stage A 38+ phys acceleration
    a_ps = cfg.get("a_phys_slope", 0.0)
    if a_ps != 0.0 and m38.any():
        k38 = np.minimum(cfg.get("a_phys_cap", 8), ages[m38] - 37)[:, None]
        if isinstance(a_ps, (list, tuple)):
            pm[m38] -= k38 * np.array(a_ps)[None, :]
        else:
            # stre 0.5x, spd 1.0x, jmp 0.9x, endu 1.0x
            pm[m38] -= k38 * (a_ps * np.array([[0.5, 1.0, 0.9, 1.0]]))
    if cfg.get("a_phys_sd_mult", 1.0) != 1.0 and m38.any():
        ps[m38] *= cfg["a_phys_sd_mult"]

    # Stage C 25-29
    if cfg.get("c_25_29_phys_sd_mult", 1.0) != 1.0 and m25_29.any():
        ps[m25_29] *= cfg["c_25_29_phys_sd_mult"]

    # Physical draws + optional correlation
    z_phys_comm = np.clip(rng.normal(0, 1, n), -3, 3)
    z_phys_ind = np.clip(rng.normal(0, 1, (n, 4)), -3, 3)
    rho_phys = cfg.get("b_phys_corr", 0.0)
    if rho_phys > 0:
        z_phys = z_phys_ind.copy()
        z_phys[m30] = rho_phys * z_phys_comm[m30, None] + np.sqrt(1.0 - rho_phys * rho_phys) * z_phys_ind[m30]
    else:
        z_phys = z_phys_ind

    # Asymmetric shock or frailty on phys
    if ar > 0 and cfg.get("b_persist_phys", 0.0) != 0.0:
        f_eff = np.maximum(0.0, new_f) if cfg.get("b_persist_asym", False) else new_f
        pm[m30] -= cfg["b_persist_phys"] * f_eff[m30, None]

    bad_year = np.zeros(n, dtype=bool)
    if cfg.get("b_asym_p", 0.0) > 0:
        p_by = np.where(m38, cfg.get("a_asym_p", cfg["b_asym_p"]), cfg["b_asym_p"])
        bad_year[m30] = rng.random(m30.sum()) < p_by[m30]
        pm[bad_year] -= cfg.get("b_asym_phys", 0.0)

    x_phys = out[:, 1:5] + pm + ps * z_phys
    out[:, 1:5] = np.clip(np.floor(x_phys + rng.random((n, 4))), 0, 100)

    # 3. Skills [n, 10]
    eta = BASE_T["eta"][a_idx]
    gam = BASE_T["gam"][a_idx]
    mu = BASE_T["mu"][a_idx]
    kap = BASE_T["kappa"][a_idx]
    iq_learn = BASE_T["iq_learn"][a_idx]
    spec_learn = BASE_T["spec_learn"][a_idx]
    lcap = BASE_T["lcap"][a_idx]

    m_clip = P["mclip"]
    M = np.exp(eta * np.clip(rng.normal(0, 1, n), -m_clip, m_clip) - 0.5 * eta * eta)

    d = np.clip(rng.normal(0, 1, n), -3, 3)
    # Note: z_phys_comm is negative when declining, whereas positive d means larger R (decline).
    # So align positive d with NEGATIVE z_phys_comm (bad athletic year -> worse skill decline)!
    c_dp = cfg.get("b_phys_d_corr", 0.0)
    if c_dp > 0:
        d[m30] = -c_dp * z_phys_comm[m30] + np.sqrt(1.0 - c_dp * c_dp) * d[m30]
    c_fd = cfg.get("b_persist_d_corr", 0.0)
    if ar > 0 and c_fd > 0:
        f_eff_d = np.maximum(0.0, new_f) if cfg.get("b_persist_asym", False) else new_f
        d[m30] = c_fd * f_eff_d[m30] + np.sqrt(1.0 - c_fd * c_fd) * d[m30]

    g_draws = np.clip(rng.normal(0, 1, (n, P["ngroups"])), -3, 3)
    cc = np.clip(rng.normal(0, 1, n), -3, 3)

    iq_avg = (out[:, 11] + out[:, 12]) / 2.0
    iq_term = np.clip((iq_avg - P["iq_ref"]) / 10.0, -P["iq_lo"], P["iq_hi"])
    iq_shift = iq_learn * iq_term

    # non-iq skills: indices 0,1,2,3,4,7,8,9 in SKILLS (oiq=5, diq=6)
    non_iq_mask = np.array([k not in ("oiq", "diq") for k in SKILLS])
    own = out[:, 5:15][:, non_iq_mask].mean(axis=1, keepdims=True)
    sh = iq_shift[:, None] + spec_learn[:, None] * np.clip((out[:, 5:15] - own) / 10.0, -P["spec_clip"], P["spec_clip"])
    sh[:, ~non_iq_mask] = 0.0

    ind_e = np.clip(rng.normal(0, 1, (n, 10)), -3, 3)
    rem_var = np.maximum(0.0, 1.0 - gam * gam - kap * kap)
    e = kap[:, None] * cc[:, None] + gam[:, None] * g_draws[:, SKILL_GROUPS] + np.sqrt(rem_var)[:, None] * ind_e

    a_sk = BASE_T["a"][a_idx].copy()
    sig_sk = BASE_T["sigma"][a_idx].copy()
    if cfg.get("c_25_29_sigma_mult", 1.0) != 1.0 and m25_29.any():
        sig_sk[m25_29] *= cfg["c_25_29_sigma_mult"]

    L = np.maximum(0.0, a_sk + sh + sig_sk * e) * M[:, None]
    cap = lcap[:, None] * np.where(non_iq_mask[None, :], 1.0, 1.2)
    L = cap * np.tanh(L / cap)
    if cfg.get("a_learn_38_mult", 1.0) != 1.0 and m38.any():
        L[m38] *= cfg["a_learn_38_mult"]

    ind_v = np.clip(rng.normal(0, 1, (n, 10)), -3, 3)
    v = mu[:, None] * d[:, None] + np.sqrt(np.maximum(0.0, 1.0 - mu * mu))[:, None] * ind_v

    rho_sk = BASE_T["rho"][a_idx].copy()
    tau_sk = BASE_T["tau"][a_idx].copy()

    if cfg.get("b_rho_shift") is not None:
        rho_sk[m30] += np.array(cfg["b_rho_shift"])
    if cfg.get("b_rho_floor") is not None:
        rho_sk[m30] = np.maximum(rho_sk[m30], cfg["b_rho_floor"])
    if cfg.get("b_tau_mult", 1.0) != 1.0:
        tau_sk[m30] *= cfg["b_tau_mult"]

    # Stage A 38+ skill acceleration
    a_rs = cfg.get("a_rho_slope", None)
    if a_rs is not None and m38.any():
        k38 = np.minimum(cfg.get("a_rho_cap", 8), ages[m38] - 37)[:, None]
        rs_arr = np.asarray(a_rs, dtype=float)
        if rs_arr.ndim == 1:
            rs_arr = rs_arr[None, :]
        rho_sk[m38] += rs_arr * k38
    if cfg.get("a_rho_floor_38") is not None and m38.any():
        rho_sk[m38] = np.maximum(rho_sk[m38], cfg["a_rho_floor_38"])
    if cfg.get("a_tau_mult_38", 1.0) != 1.0 and m38.any():
        tau_sk[m38] *= cfg["a_tau_mult_38"]

    # Stage C 25-29
    if cfg.get("c_25_29_rho_shift", 0.0) != 0.0 and m25_29.any():
        rho_sk[m25_29] += cfg["c_25_29_rho_shift"]
    if cfg.get("c_25_29_tau_mult", 1.0) != 1.0 and m25_29.any():
        tau_sk[m25_29] *= cfg["c_25_29_tau_mult"]

    R_val = np.maximum(0.0, rho_sk + tau_sk * v)

    # Physical-skill linkage (avg drop across spd, jmp, endu -> skill penalty)
    pl_c = cfg.get("b_phys_link_c", None)
    if pl_c is not None and m30.any():
        pl_arr = np.asarray(pl_c, dtype=float)
        if np.any(pl_arr > 0):
            # avg drop of spd(1), jmp(2), endu(3) in before_phys vs out[:, 1:5]
            dp_avg = ((out[:, 2:5] - before_phys[:, 1:4]).mean(axis=1))
            drop_pos = np.maximum(0.0, -dp_avg[m30])[:, None]
            if pl_arr.ndim == 0:
                R_val[m30] += pl_arr * drop_pos
            else:
                R_val[m30] += drop_pos * pl_arr[None, :]

    if bad_year.any() and cfg.get("b_asym_skill", 0.0) > 0:
        R_val[bad_year] += cfg["b_asym_skill"]

    out[:, 5:15] = np.clip(np.floor(out[:, 5:15] + L - R_val + rng.random((n, 10))), 0, 100)
    return out, new_f


def eval_cfg(name, cfg, n_years=35, seed=101, mode="PX9r"):
    rng = np.random.default_rng(seed)
    R = np.zeros((0, 15), dtype=float)
    ages = np.zeros(0, dtype=int)
    pids = np.zeros(0, dtype=int)
    max_ovr = np.zeros(0, dtype=int)
    frailty = np.zeros(0, dtype=float)
    fa_years = np.zeros(0, dtype=int)
    next_pid = 1

    # Track full yearly records for yr >= 15 (steady-state 20yr window)
    recs = []
    for yr in range(n_years):
        # Draft 70 rookies matching random_rookie_pool
        idx = rng.integers(0, len(RK_MAT), size=70)
        nR = RK_MAT[idx].copy()
        nA = RK_AGES[idx].copy()
        nP = np.arange(next_pid, next_pid + 70)
        next_pid += 70
        R = np.vstack([R, nR])
        ages = np.concatenate([ages, nA])
        pids = np.concatenate([pids, nP])
        max_ovr = np.concatenate([max_ovr, ovr_bbgm(nR)])
        frailty = np.concatenate([frailty, np.zeros(70)])
        fa_years = np.concatenate([fa_years, np.zeros(70, dtype=int)])

        ovrs = ovr_bbgm(R)
        max_ovr = np.maximum(max_ovr, ovrs)

        # Roster top 450 (weighted slightly by youth potential as in BBGM GM logic)
        score = ovrs + np.maximum(0, 26 - ages) * 0.8
        order = np.argsort(-score)
        rostered = np.zeros(len(R), dtype=bool)
        rostered[order[:450]] = True
        fa_years = np.where(rostered, 0, fa_years + 1)

        if yr >= 15:
            # Record snapshot
            is_3pt = R[:, 9] >= 62  # tp >= 62
            is_low3 = R[:, 9] < 50
            for i in range(len(R)):
                recs.append((yr, int(pids[i]), int(ages[i]), int(ovrs[i]), bool(rostered[i]), bool(is_3pt[i]), bool(is_low3[i]), int(R[i, 0])))

        # Retirement (exact shouldRetire.ts)
        ovr_m = ovrs.mean()
        ovr_s = max(1.0, ovrs.std())
        pot_ret = 1.1 * (((ovrs - ovr_m) / ovr_s) * 10.0 + 47.0)
        retire = np.zeros(len(R), dtype=bool)
        # Fast vectorized retirement where possible
        retire |= (~rostered) & (fa_years >= 2) & (ages >= 26)
        elig = (~retire) & (ages >= 26) & ((ages > 33) | ((pot_ret < 40) & (~rostered)))
        if elig.any():
            est_ws = (1.0 / 85.017) * (np.maximum(pot_ret[elig], 37.0) - 37.0) ** 2
            logit = -1.4134 + (1.0 / 175.19) * (np.maximum(ages[elig], 18) - 18) ** 2 - 0.971 * est_ws
            prob = 1.0 / (1.0 + np.exp(-np.clip(logit, -20, 20)))
            r1 = rng.random(elig.sum()) < prob
            frac = ovrs[elig] / np.maximum(1, max_ovr[elig])
            r2 = (ages[elig] > 33) & (frac < 0.7) & (rng.random(elig.sum()) < (0.2 + 0.7 - frac))
            retire[elig] |= (r1 | r2)

        keep = ~retire
        R = R[keep]
        ages = ages[keep] + 1
        pids = pids[keep]
        max_ovr = max_ovr[keep]
        frailty = frailty[keep]
        fa_years = fa_years[keep]

        if mode == "OLD":
            R = step_old(R, ages, rng)
        else:
            R, frailty = step_px9r_cfg(R, ages, frailty, rng, cfg)

    df = pd.DataFrame(recs, columns=["yr", "pid", "age", "ovr", "rost", "is3pt", "islow3", "hgt"]).sort_values(["pid", "yr"]).reset_index(drop=True)
    g = df.groupby("pid")
    df["has1"] = g["yr"].shift(-1) == df["yr"] + 1
    df["ovr1"] = g["ovr"].shift(-1)
    df["d1"] = np.where(df["has1"], df["ovr1"] - df["ovr"], np.nan)
    df["age_dev"] = df["age"] + 1
    df["has3"] = g["yr"].shift(-3) == df["yr"] + 3
    df["ovr3"] = g["ovr"].shift(-3)
    df["ovr2"] = g["ovr"].shift(-2)

    n_yrs = df["yr"].nunique()
    # Counts per yr
    c50 = df["ovr"].between(50, 59).sum() / n_yrs
    c50_25_29 = (df["ovr"].between(50, 59) & df["age"].between(25, 29)).sum() / n_yrs
    c50_30p = (df["ovr"].between(50, 59) & (df["age"] >= 30)).sum() / n_yrs
    c60p = (df["ovr"] >= 60).sum() / n_yrs
    # Proxy starter counts using OVR >= 57 (20-25+ mpg equiv) & >= 54 (15+ mpg)
    n38_54 = ((df["age"] >= 38) & (df["ovr"] >= 54)).sum() / n_yrs
    n38_58 = ((df["age"] >= 38) & (df["ovr"] >= 58)).sum() / n_yrs
    n40_56 = ((df["age"] >= 40) & (df["ovr"] >= 56)).sum() / n_yrs
    n42_55 = ((df["age"] >= 42) & (df["ovr"] >= 55)).sum() / n_yrs

    t = df[df["has1"]]
    def dstats(lo, hi):
        s = t[t["age_dev"].between(lo, hi)]["d1"]
        return round(float(s.mean()), 2), round(float(s.std()), 2), round(float((s <= -3).mean()), 3)

    m24, s24, p24 = dstats(19, 24)
    m29, s29, p29 = dstats(25, 29)
    m33, s33, p33 = dstats(30, 33)
    m37, s37, p37 = dstats(34, 37)
    m38, s38, p38 = dstats(38, 60)

    # 30-36 3yr VR
    c3 = df[df["has3"] & df["age"].between(29, 36)]
    vr3 = float(np.var(c3["ovr3"] - c3["ovr"]) / (3.0 * np.var(c3["ovr1"] - c3["ovr"]))) if len(c3) else np.nan
    corr_d1_d3 = float(np.corrcoef(c3["ovr1"] - c3["ovr"], c3["ovr3"] - c3["ovr2"])[0, 1]) if len(c3) else np.nan

    # 24-27 Stars (ovr>=66) survival to 31, 35, 37
    stars = df[(df["yr"] <= 22) & df["age"].between(24, 27) & (df["ovr"] >= 66)].groupby("pid").first().reset_index()
    idx_pa = df.set_index(["pid", "age"])["ovr"]
    s_res = {}
    for tgt in [31, 35, 37]:
        ov_t = [idx_pa.get((pid, tgt), 0) for pid in stars["pid"]]
        s_res[f"r{tgt}"] = round(float(np.mean([v >= 55 for v in ov_t])), 3)
        s_res[f"s{tgt}"] = round(float(np.mean([v >= 64 for v in ov_t])), 3)

    # Vet final age (reached >=55 at age >= 28 and exited before end yr)
    vets = df[(df["age"] >= 28) & (df["ovr"] >= 55)]
    vl = vets.groupby("pid")["age"].max()
    # exclude active in final yr
    still_in = set(df[df["yr"] == df["yr"].max()]["pid"])
    vl = vl[~vl.index.isin(still_in)]

    # Archetype diff at 34-37 (ovr>=55 at t -> retain >=54 at t+2)
    df["has2"] = g["yr"].shift(-2) == df["yr"] + 2
    df["ovr_p2"] = np.where(df["has2"], g["ovr"].shift(-2), 0)
    a34 = df[(df["yr"] <= df["yr"].max() - 2) & df["age"].between(34, 37) & (df["ovr"] >= 55)]
    ret2_3pt = float((a34[a34["is3pt"]]["ovr_p2"] >= 53).mean()) if a34["is3pt"].any() else np.nan
    ret2_low = float((a34[a34["islow3"]]["ovr_p2"] >= 53).mean()) if a34["islow3"].any() else np.nan

    return {
        "name": name,
        "act": round(len(df) / n_yrs, 0),
        "50_59": round(c50, 1),
        "50_25": round(c50_25_29, 1),
        "50_30p": round(c50_30p, 1),
        "60p": round(c60p, 1),
        "38_54": round(n38_54, 1),
        "38_58": round(n38_58, 1),
        "40_56": round(n40_56, 1),
        "42_55": round(n42_55, 1),
        "d24": f"{m24:+.2f}/{s24:.2f}",
        "d29": f"{m29:+.2f}/{s29:.2f}",
        "d33": f"{m33:+.2f}/{s33:.2f}({p33:.2f})",
        "d37": f"{m37:+.2f}/{s37:.2f}({p37:.2f})",
        "d38p": f"{m38:+.2f}/{s38:.2f}",
        "vr3": round(vr3, 2),
        "cd13": round(corr_d1_d3, 2),
        "st31": f"{s_res['r31']:.2f}/{s_res['s31']:.2f}",
        "st35": f"{s_res['r35']:.2f}/{s_res['s35']:.2f}",
        "st37": f"{s_res['r37']:.2f}/{s_res['s37']:.2f}",
        "v_ret": round(float(vl.mean()), 2) if len(vl) else np.nan,
        "vp40": round(float((vl >= 40).mean()), 3) if len(vl) else np.nan,
        "arch_3v0": f"{ret2_3pt:.2f}/{ret2_low:.2f}",
    }


if __name__ == "__main__":
    t0 = time.time()
    base_res = [
        eval_cfg("BASE_OLD", {}, mode="OLD", seed=101),
        eval_cfg("BASE_PX9r", {}, mode="PX9r", seed=101),
    ]
    print(pd.DataFrame(base_res).to_string(index=False))
    print(f"Elapsed: {time.time() - t0:.2f}s")
