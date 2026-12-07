"""PD restart: offline single-rating development models (vectorised) for single-player counterfactuals and multi-year
trajectory checks.  Every rating is one integer value; one call = one offseason.

OLD   the Playground / fb38275a0 system (scripts/bbgm_dev.py playground formula, validated port).
PD1   candidate (results/pd_restart/DESIGN.md): per rating
        delta_k = m_k(age) + s_k(age) * e_k,   e ~ N(0, R) truncated at +-3,
        r_k <- clip(stochastic_round(r_k + delta_k), 0, 100)
      minus kappa * (r_k - c_k): mild reversion toward a fixed reference (cross-sectional mean of NBA regulars in BBGM
      real-start ratings, results/pd_restart/rating_scale.csv), kappa = .02 / year (EVIDENCE sec. 7: true spread of
      every skill rate is nearly constant with age while lasting changes accumulate; 3-year catch-up ~ -.1).
      m, s from EVIDENCE.md (real noise-corrected NBA measurements, physiology); R = identity except the blocks with
      evidence (physical, jump shooting, finishing). Stochastic rounding keeps the integer rating unbiased without any
      hidden value: floor(r + delta + U), U ~ U(0, 1) fresh each time.
"""
from __future__ import annotations

import numpy as np

import bbgm_dev

KEYS = bbgm_dev.KEYS  # stre spd jmp endu ins dnk ft fg tp oiq diq drb pss reb
IDX = {k: i for i, k in enumerate(KEYS)}
WV = np.array([.0777, .123, .051, .0632, .0126, .0286, .0202, .01, .0726, .133, .159, .059, .062, .01])
CENT = np.array([50.2, 50.8, 48.7, 39.9, 42.4, 49.5, 47.0, 47.0, 47.1, 46.8, 46.7, 54.8, 51.3, 51.4])


def ovr(hgt, R):
    r = .159 * (hgt - 47.5) + (R - CENT) @ WV + 48.5
    fudge = np.select([r >= 68, r >= 50, r >= 42, r >= 31],
                      [8, 4 + (r - 50) * (4 / 18), -5 + (r - 42) * (9 / 8), -5 - (42 - r) * (5 / 11)], -10)
    return np.clip(np.round(r + fudge), 0, 100)


def interp(age, knots, vals):
    return np.interp(age, knots, vals)


# ---- PD1 parameters (rating points per year). Knots are develop ages; linear between, flat outside.
AGEK = [19, 23, 24, 27, 28, 31, 32, 34, 36, 40]
MEAN = {
    # physical: physiology (PHYSDEV sec. 3/7): maturation to mid-20s, linear decline from ~30
    # (sprint ~.58%/yr ~ 1.7 spd pts, jump ~.75%/yr ~ 1.0 jmp pt, VO2max ~.75%/yr ~ 1.2 endu pts)
    "stre": [2.5, 2.5, 1.0, 1.0, 0.3, 0.0, 0.0, -0.5, -0.8, -1.2],
    "spd":  [1.5, 1.5, 0.8, 0.3, 0.0, -1.2, -1.5, -1.7, -1.8, -2.0],
    "jmp":  [1.5, 1.5, 0.8, 0.2, 0.0, -0.8, -1.0, -1.0, -1.2, -1.5],
    "endu": [3.0, 3.0, 1.0, 0.5, 0.0, -0.8, -1.0, -1.2, -1.5, -2.0],
    # skills: real noise-corrected NBA production means (EVIDENCE sec. 1-2) in rating units
    "ins":  [1.8, 1.8, 0.8, 0.8, 0.0, 0.0, 0.0, -0.6, -0.8, -1.0],
    "dnk":  [1.5, 1.5, 0.6, 0.4, 0.0, -0.4, -0.6, -0.8, -1.0, -1.2],
    # ft / tp after 27: per-age real FT% / 3P% change, same-player pairs, >= 300 and >= 800 min agree (study 8 note)
    "ft":   [1.8, 1.8, 1.0, 1.0, 0.1, 0.1, -0.3, -0.35, -0.8, -1.0],
    "fg":   [2.0, 2.0, 0.8, 0.8, 0.0, 0.0, 0.0, -0.6, -0.8, -1.0],
    "tp":   [2.8, 2.8, 0.6, 0.6, -0.3, -0.5, -0.9, -1.0, -1.2, -1.5],
    "oiq":  [1.4, 1.4, 0.5, 0.5, 0.0, -0.2, -0.3, -0.6, -0.9, -1.2],
    "diq":  [1.0, 1.0, 0.3, 0.3, 0.0, 0.0, -0.2, -0.4, -0.6, -0.9],
    "drb":  [1.4, 1.4, 0.6, 0.6, 0.0, -0.1, -0.3, -0.7, -1.1, -1.4],
    "pss":  [1.4, 1.4, 0.5, 0.5, 0.0, -0.3, -0.4, -0.6, -0.8, -1.0],
    "reb":  [0.7, 0.7, 0.1, 0.1, 0.0, -0.1, -0.2, -0.4, -0.5, -0.7],
}
SD = {
    # physical lasting change (PHYSDEV sec. 7 permanent part; no seasonal part in the rating)
    "stre": [3.0, 1.8, 1.2, 1.2, 1.2, 1.2, 1.3, 1.4, 1.4, 1.4],
    "spd":  [1.2, 0.9, 0.8, 0.8, 0.8, 1.0, 1.2, 1.5, 1.5, 1.5],
    "jmp":  [1.8, 1.2, 1.0, 1.0, 1.0, 1.1, 1.3, 1.5, 1.5, 1.5],
    "endu": [2.6, 1.8, 1.5, 1.5, 1.5, 1.6, 1.7, 1.8, 1.8, 1.8],
    # skills: lasting sd from FT / 3P / mid / rim / rates (EVIDENCE); ~.9x after 32
    "ins":  [3.3, 3.3, 3.3, 3.3, 3.3, 3.3, 3.0, 3.0, 3.0, 3.0],
    "dnk":  [3.0, 3.0, 3.0, 3.0, 3.0, 3.0, 2.7, 2.7, 2.7, 2.7],
    "ft":   [3.8, 3.8, 3.8, 3.8, 3.8, 3.8, 3.4, 3.4, 3.4, 3.4],
    "fg":   [3.5, 3.5, 3.5, 3.5, 3.5, 3.5, 3.2, 3.2, 3.2, 3.2],
    "tp":   [3.0, 3.0, 3.0, 3.0, 3.0, 3.0, 2.7, 2.7, 2.7, 2.7],
    "oiq":  [2.1, 2.1, 2.1, 2.1, 2.1, 2.1, 1.9, 1.9, 1.9, 1.9],   # .2 x between-player sd (rates: .2-.3, upper bound)
    "diq":  [1.8, 1.8, 1.8, 1.8, 1.8, 1.8, 1.6, 1.6, 1.6, 1.6],
    "drb":  [2.4, 2.4, 2.4, 2.4, 2.4, 2.4, 2.2, 2.2, 2.2, 2.2],
    "pss":  [2.3, 2.3, 2.3, 2.3, 2.3, 2.3, 2.1, 2.1, 2.1, 2.1],
    "reb":  [2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 1.8, 1.8, 1.8, 1.8],
}


def corr_matrix():
    R = np.eye(14)

    def s(a, b, v):
        R[IDX[a], IDX[b]] = R[IDX[b], IDX[a]] = v
    s("spd", "jmp", .5)                     # within-player sprint / jump change ~.5 (Laas 2025)
    for k in ("spd", "jmp"):
        s("stre", k, .4)                    # strength-power changes correlated, weaker than sprint-jump
    for k in ("stre", "spd", "jmp"):
        s("endu", k, .25)                   # aerobic capacity: separate mechanism
    for a, b in (("ft", "fg"), ("ft", "tp"), ("fg", "tp")):
        s(a, b, .35)                        # lasting jump-shooting changes .3-.5 (studies 2-3)
    s("ins", "dnk", .5)                     # finishing skills
    s("ins", "fg", .3)                      # rim-mid lasting ~.47 (shot-mix confounded) -> .3
    s("dnk", "fg", .2)
    return R


# reversion only for the technical ratings: physical differences are innate and persistent (physiology), and the
# reversion evidence comes from skill / production rates; with kappa on the tiny physical sds the physical spread would
# collapse toward the reference (stationary spd sd .8 / sqrt(.04) = 4 vs real 10.8).
KAPPA_MASK = np.array([0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1], float)
REF = np.array([50.96, 55.90, 55.45, 49.22, 49.17, 59.48, 51.39, 58.46, 50.65, 55.31, 46.45, 51.16, 49.10, 58.20])


class PD1:
    name = "PD1"

    def __init__(self, mean=None, sd=None, R=None, kappa=.02, name="PD1", lam=None):
        self.mean, self.sd, self.kappa, self.name = mean or MEAN, sd or SD, kappa, name
        self.L = np.linalg.cholesky(R if R is not None else corr_matrix())
        self.lam = lam            # per-age-knot loading of a yearly common development shock (None = 0)

    def step(self, R, hgt, age, rng):
        age = np.asarray(age, float)
        n = len(age)
        m = np.stack([interp(age, AGEK, self.mean[k]) for k in KEYS], 1)
        s = np.stack([interp(age, AGEK, self.sd[k]) for k in KEYS], 1)
        e = np.clip(rng.standard_normal((n, 14)), -3, 3) @ self.L.T
        if self.lam is not None:
            lam = interp(age, AGEK, self.lam)[:, None]
            f = np.clip(rng.standard_normal((n, 1)), -3, 3)
            e = np.sqrt(1 - lam ** 2) * e + lam * f
        new = R + m - self.kappa * KAPPA_MASK * (R - REF) + s * e
        new = np.floor(new + rng.uniform(0, 1, (n, 14)))
        return np.clip(new, 0, 100), hgt


class OLD:
    name = "OLD"

    def step(self, R, hgt, age, rng):
        D = {k: R[:, i] for i, k in enumerate(KEYS)}
        D["hgt"] = hgt
        out = bbgm_dev.develop_season(D, np.asarray(age, float), rng, "playground")
        return np.stack([out[k] for k in KEYS], 1), out["hgt"]


def run(model, R0, hgt0, age0, years, seed=0):
    rng = np.random.default_rng(seed)
    R, h = R0.astype(float).copy(), hgt0.astype(float).copy()
    path, hpath = [R.copy()], [h.copy()]
    for y in range(1, years + 1):
        R, h = model.step(R, h, age0 + y, rng)
        path.append(R.copy())
        hpath.append(h.copy())
    return np.stack(path), np.stack(hpath)


# ---- PD2 (REJECTED 2026-12-04, kept for the record): PD1 + a general skill-development component. Its basis was a
# misreading: with the turnover sign handled, the mean pairwise lasting correlation of clean skill measures is ~0 at
# every age (study 7); skill-BPM correlations are mechanical (BPM is built from those stats). Original note: lasting changes of the
# technical ratings share a common factor with loading lam (real: lasting FT, 3P, STL, fewer TOV each correlate ~.3
# with lasting BPM; pairwise skill correlations .1-.5 -> lam ~ .35). Physical ratings are not loaded (steal rate,
# the physical-heavy measure, is unrelated to shooting changes; physiology is a separate mechanism).
# oiq / diq lasting sd raised to the .2 between-player scale of the other measured rates (2.1 / 1.8).
SKILL_KEYS = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]


def nearest_corr(R, eps=1e-6):
    """Closest valid correlation matrix by eigenvalue clipping and rescaling (standalone: the old growth_rd helpers
    read Growth K's JSON from src, which fb38275a0 removed)."""
    w, V = np.linalg.eigh((R + R.T) / 2)
    C = V @ np.diag(np.clip(w, eps, None)) @ V.T
    d = np.sqrt(np.diag(C))
    return C / np.outer(d, d)


def corr_matrix_pd2(lam=.35):
    R = corr_matrix()
    for a in SKILL_KEYS:
        for b in SKILL_KEYS:
            if a != b:
                i, j = IDX[a], IDX[b]
                R[i, j] = max(R[i, j], lam * lam) if R[i, j] > 0 else lam * lam
    return nearest_corr(R)


SD_PD2 = {k: list(v) for k, v in SD.items()}
SD_PD2["oiq"] = [2.1] * 6 + [1.9] * 4
SD_PD2["diq"] = [1.8] * 6 + [1.6] * 4


def PD2(lam=.35):
    return PD1(sd=SD_PD2, R=corr_matrix_pd2(lam), name=f"PD2")


# ---- PD1b (2026-12-05): PD1 + faster young offensive-IQ (decision / shot-selection) learning at develop ages <= 23.
# Evidence: over-identification test (scripts/313_pd_overid.py, EVIDENCE sec. 11): the young gaps of TS%, AST, FTA,
# STL, BLK and BPM each imply ~+3 to +5 oiq/yr extra under the GameSim's own sensitivities (no fitted ratings); none at
# 24-27; diq / pss / spd are rejected (inconsistent signs). Mechanism: game decision-making and shot selection are the
# experience-driven abilities of young players (perceptual-cognitive expertise); in BBGM oiq carries them.
MEAN_PD1B = {k: list(v) for k, v in MEAN.items()}
MEAN_PD1B["oiq"] = [5.0, 4.5, 0.8, 0.5, 0.0, -0.2, -0.3, -0.6, -0.9, -1.2]


def PD1b():
    return PD1(mean=MEAN_PD1B, name="PD1b")


# ---------------------------------------------------------------- PD2: PD1 + yearly common development shock (study 23)
# Calibrated real lasting skill-change correlation on the rating scale: young .12, prime .11 (PD1 realised ~.05),
# veterans none -> loading .28 through 28, tapering to 0 by 31.  Means, sds, kappa unchanged: only within-player
# co-movement of a season's changes (training year, health, role-independent maturation), no persistent hidden value.
LAM_PD2 = [0.28, 0.28, 0.28, 0.28, 0.28, 0.0, 0.0, 0.0, 0.0, 0.0]


def PD2():
    return PD1(name="PD2", lam=LAM_PD2)


# ---------------------------------------------------------------- PD3: PD2 + channel-identified corrections (study 25)
# Each change comes from a rating whose causal GameSim channel is clean (study 20 Jacobian) and agrees with independent
# physiology; magnitudes are conservative (about half to two-thirds of the implied values).
#   young spd / jmp means -1.0 at 19-23 (steals imply -1.8, blocks -1.0; sprint and jump largely mature by ~20)
#   young jmp sd x1.8, reb sd x1.4 tapering to x1 by 27 (block / rebound lasting variance; maturation-timing spread)
#   veterans: ft -0.5 at 32-34, tp -0.5 and reb -1.0 at 32+ per year more decline (FT% / 3P% / TRB are each one rating's clean channel)
def _pd3_tables():
    mean = {k: list(v) for k, v in MEAN.items()}
    sd = {k: list(v) for k, v in SD.items()}
    for k in ("spd", "jmp"):
        mean[k][0] -= 1.0
        mean[k][1] -= 1.0
        mean[k][2] -= 0.5
    for k, f in (("jmp", 1.8), ("reb", 1.4)):
        g = [f, f, 1 + (f - 1) * .6, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
        sd[k] = [a * b for a, b in zip(sd[k], g)]
    for k, d, top in (("ft", -0.5, 34), ("tp", -0.5, 99), ("reb", -1.0, 99)):   # ft: 35+ channel says +0.3, so 32-34 only
        for i, age in enumerate(AGEK):
            if 32 <= age <= top:
                mean[k][i] += d
            elif age == 31:
                mean[k][i] += d / 2
    return mean, sd


MEAN_PD3, SD_PD3 = _pd3_tables()


def PD3():
    return PD1(mean=MEAN_PD3, sd=SD_PD3, name="PD3", lam=LAM_PD2)


# PD3m (study 27): PD3's mean corrections only. The young jmp/reb sd increases were dropped: out of sample they did not
# move block / rebound lasting variance and lowered TS lasting variance (GameSim maps jmp negatively to TS).
def PD3m():
    return PD1(mean=MEAN_PD3, sd=SD, name="PD3m", lam=LAM_PD2)


# ---------------------------------------------------------------- PD4 (study 35): PD3m means, PD1 sds, kappa = 0,
# young yearly common shock raised to the box-calibrated young reading (rating-level rho ~ .18 -> lambda .375 at 19-23),
# prime .28 kept (not identifiable, physiological rationale only), none for veterans (box reading negative, FT compensation 0).
LAM_PD4 = [.375, .375, .28, .28, .28, 0, 0, 0, 0, 0]


def PD4():
    return PD1(mean=MEAN_PD3, sd=SD, name="PD4", lam=LAM_PD4, kappa=0.0)


# ---------------------------------------------------------------- PD5 (study 39): PD4 + faster veteran oiq decline.
# Role-stable veteran turnover rate (usage change ~0, assist share held) worsens +.04-.06 z/yr at 32-34 and +.12-.15 at 35+
# in the real NBA vs +.01-.03 in PD4; turnovers' clean rating in GameSim is oiq (-.035 z per point), implied extra decline
# -1.2 / -3; taken at ~60-70%: -0.35 at 31, -0.75 at 32-34, -1.5 at 36+.
def _pd5_mean():
    m = {k: list(v) for k, v in MEAN_PD3.items()}
    add = {31: -0.35, 32: -0.75, 34: -0.75, 36: -1.5, 40: -1.5}
    m["oiq"] = [v + add.get(a, 0.0) for v, a in zip(m["oiq"], AGEK)]
    return m


MEAN_PD5 = _pd5_mean()


def PD5():
    return PD1(mean=MEAN_PD5, sd=SD, name="PD5", lam=LAM_PD4, kappa=0.0)


# ---------------------------------------------------------------- PD6 (study 41): PD5 with kappa's population-average
# contribution folded back into the means.  PD1's technical means reproduced the measured age curves WITH kappa .02, whose
# average term kappa*(REF - r) adds +0.1..+0.4/yr to young technical ratings (players are below REF); kappa = 0 removed that
# too, slowing young learning below the measured curves (young FT%, role-stable TOV).  PD6 keeps kappa = 0 (no level
# dependence) and restores the mean age curve (results/pd_restart/kappa_mean_contrib.csv, PD3m world).
def _pd6_mean():
    import os as _os
    import pandas as _pd
    c = _pd.read_csv(_os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),
                                   "results/pd_restart/kappa_mean_contrib.csv"), index_col=0)
    return {k: [round(v + float(c.loc[a, k]), 3) for v, a in zip(MEAN_PD5[k], AGEK)] for k in KEYS}


MEAN_PD6 = _pd6_mean()


def PD6():
    return PD1(mean=MEAN_PD6, sd=SD, name="PD6", lam=LAM_PD4, kappa=0.0)


# ---------------------------------------------------------------- PD7 (study 43): empirical test of the sec. 42 bound.
# PD5 plus every veteran decline that still has evidence room, each at its upper bound:
#   spd  -0.4 (31+)  steals channel gap;  diq -0.2 (31+) steals gap;  oiq -0.5 more (32+, -0.25 at 31) role-stable TOV gap;
#   endu -1.0 (31+)  VO2max -0.6..-1.5 %/yr in trained men (rating sd 15.3 ~ 10 % VO2max -> 0.65 %/pt);
#   stre -0.5 (32+)  trained-lifter strength -0.2..-1 %/yr at 35-40 (rating sd 13.1 ~ 17 % -> 1.3 %/pt).
# About -0.25 raw OVR/yr extra.  If league age and retention still stay near PD5, the bound is confirmed by simulation.
def _pd7_mean():
    m = {k: list(v) for k, v in MEAN_PD5.items()}
    add = {"spd": {31: -.4, 32: -.4, 34: -.4, 36: -.4, 40: -.4}, "diq": {31: -.2, 32: -.2, 34: -.2, 36: -.2, 40: -.2},
           "oiq": {31: -.25, 32: -.5, 34: -.5, 36: -.5, 40: -.5}, "endu": {31: -1., 32: -1., 34: -1., 36: -1., 40: -1.},
           "stre": {32: -.5, 34: -.5, 36: -.5, 40: -.5}}
    for k, d in add.items():
        m[k] = [round(v + d.get(a, 0.0), 3) for v, a in zip(m[k], AGEK)]
    return m


MEAN_PD7 = _pd7_mean()


def PD7():
    return PD1(mean=MEAN_PD7, sd=SD, name="PD7", lam=LAM_PD4, kappa=0.0)


# ---------------------------------------------------------------- PD7x (study 44): dose-response ORACLE, not a candidate.
# PD7 + endurance -6/yr extra at 31+ (raw OVR about -0.38/yr).  endu has no box channel in the causal GameSim Jacobian, so
# this isolates "veteran OVR decline -> frozen rotation/retirement -> league age".  Violates physiology (about +4 %/yr VO2max).
def _pd7x_mean():
    m = {k: list(v) for k, v in MEAN_PD7.items()}
    m["endu"] = [round(v + (-6.0 if a >= 31 else 0.0), 3) for v, a in zip(m["endu"], AGEK)]
    return m


MEAN_PD7X = _pd7x_mean()


def PD7x():
    return PD1(mean=MEAN_PD7X, sd=SD, name="PD7x", lam=LAM_PD4, kappa=0.0)


# ---------------------------------------------------------------- PD8 (study 46): final growth after the PD7 audit.
# PD7 audit: stre extra (-1.0..-1.7/yr at 34-40) exceeded the stated physiology range (-0.15..-0.8) -> reverted to PD5;
# spd -0.4 / diq -0.2 rested on a steals gap with opposite sign at 32-34 and 35+ (pooled ~0) -> reverted to PD5.
# Kept: veteran oiq of PD7 (over-identified: role-stable TOV, FTA, BPM agree; AST slightly over; a drb source would
# overshoot AST 3x) and endu -1 extra at 31-34 (clean channel: role-stable starters' minutes per game at fixed BPM,
# real 28+ -.67 +- .10, PD7 -.64), capped at -2.3/yr at 36+ (VO2max upper bound with reduced training).
def _pd8_mean():
    m = {k: list(v) for k, v in MEAN_PD5.items()}
    m["oiq"] = list(MEAN_PD7["oiq"])
    m["endu"] = [3.0, 3.0, 1.0, 0.5, 0.0, -1.8, -2.0, -2.2, -2.3, -2.3]
    return m


MEAN_PD8 = _pd8_mean()


def PD8():
    return PD1(mean=MEAN_PD8, sd=SD, name="PD8", lam=LAM_PD4, kappa=0.0)


# ---------------------------------------------------------------- PD9 family (growth round 6, studies 50-60; EVIDENCE sec. 50+)
# Components, each with its own evidence and each ablated separately in the native engine:
#  A  veteran oiq mean: the decision-making channel (shot selection: mid-range share, same real veterans, era removed,
#     study 55) supports ~ -0.75 +- 0.35 / yr at 31+, not PD8's -1.55..-3.2; the remaining veteran turnover rise has
#     no physical channel in GameSim (turnover attribution reads ins / pss / -oiq only) and is not compensated.
#  C  young oiq sd: young BPM lasting variance increment real .134 vs PD8 .081 / yr (19-22) and .083 vs .060 (23-25),
#     not from clean single channels (matched or over), not from co-movement (lasting corr real .008 = PD8 .008),
#     not persistent (concave), not level-dependent; oiq is the main BPM lever without a clean channel and the
#     turnover / assist channels bound its lasting sd at ~3.8-5.8 at 19-22.
#  R  veteran recalibration: ft sd 25+ 3.35 (de-noised FT%: real 4.0 +- .5 vs PD8 5.1 +- .4 x 1e-4 pct^2 / yr);
#     veteran pss / drb sd x .8 and reb sd x .85 (veteran lasting variance of AST / TRB real ~ .65-.73 of PD8,
#     robust to the minutes threshold); veteran reb mean -0.3..-0.9 (same real veterans: TRB/36 -.07 / yr vs PD8 -.19).
def _pd9_tables(A=True, C=True, Rv=True):
    m = {k: list(v) for k, v in MEAN_PD8.items()}
    s = {k: list(v) for k, v in SD.items()}
    if A:
        m["oiq"] = m["oiq"][:5] + [-0.6, -0.8, -0.9, -1.1, -1.3]
    if C:
        s["oiq"] = [4.6, 4.4, 3.6, 3.0, 2.6, 2.1, 1.9, 1.9, 1.9, 1.9]
    if Rv:
        s["ft"] = [3.8, 3.8, 3.5, 3.4, 3.35, 3.35, 3.35, 3.35, 3.35, 3.35]
        for k, f in [("pss", .8), ("drb", .8), ("reb", .85)]:
            s[k] = s[k][:4] + [s[k][4] * (1 + f) / 2] + [x * f for x in s[k][5:]]
        m["reb"] = m["reb"][:5] + [-0.3, -0.4, -0.5, -0.7, -0.9]
    return m, s


def PD9(A=True, C=True, Rv=True, name="PD9"):
    m, s = _pd9_tables(A, C, Rv)
    return PD1(mean=m, sd=s, name=name, lam=LAM_PD4, kappa=0.0)


def PD9A():
    return PD9(True, False, False, "PD9A")


def PD9C():
    return PD9(False, True, False, "PD9C")


def PD9R():
    return PD9(False, False, True, "PD9R")


def PD9U():
    """Falsification arm (round 6, EVIDENCE §71): PD9 + young lasting sd x1.5 (ages 19-27 knots) on the creation
    ratings without a clean box channel (ins, dnk, fg, drb).  Tests whether the missing young usage / scoring
    dispersion can be produced by growth without breaking the efficiency channels (TS, BPM net of usage)."""
    m, s = _pd9_tables(True, True, True)
    for k in ["ins", "dnk", "fg", "drb"]:
        s[k] = [x * 1.5 for x in s[k][:4]] + s[k][4:]
    return PD1(mean=m, sd=s, name="PD9U", lam=LAM_PD4, kappa=0.0)
