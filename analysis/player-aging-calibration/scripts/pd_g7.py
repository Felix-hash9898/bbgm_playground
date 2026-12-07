"""Growth round 7 candidates (arm and spec names R7A = G7A, R7B = G7B: the native self-test strips E<n> / G<n>
from arm names, so "G7B" would read as "B") (results/g7/ACCEPTANCE.md, EVIDENCE_R7.md). Same formula and native code as PD9U
(cloud/pd/developSeason.pd.basketball.ts reads any knot list); only the tables and the correlation matrix change.

Yearly knots 19..40 so that every profile is smooth (PD9U's 27 -> 28 sd step came from multiplying only the first
four coarse knots).

G7A  PD9U plus the fixes with direct evidence:
     a. ins / dnk / fg / drb sd: PD9U's young level through 23, geometric taper to the PD9 level at 31
        (no 28 step; 24-27 development dispersion of usage / BPM is at or above real, study 701); strength sd
        1.8 -> 1.2 spread over 23-26 instead of one step;
     b. veteran ft mean: same real players, all consecutive pairs >= 100 FTA, FT% -.12 / -.32 / -.35 pp/yr at
        29-31 / 32-34 / 35+ vs PD9U -.22 / -.78 / -.59 (study 704) -> roughly 40% of PD9U's decline from 32;
     c. veteran ft sd: permanent FT% change at 28+ is .7x PD9U in league-relative units (study 701) -> 3.4 at 27
        tapering to 2.4 at 32;
     d. veteran tp mean: shooting touch is retained (FT% above, fixed difficulty); real 3P% declines also mix in
        harder / more threes, which GameSim cannot represent apart from tp. Decline set at ~55% of PD9U
        (judgement, tested against C5 and the 3P% channel);
     e. veteran sd of dnk / tp / oiq / drb x .8 from 31 (study 706: veteran box dispersion is kept with .63-.71;
        .8 is the conservative half-way step).
G7B  G7A plus development blocks (study 702, 705-706):
     playmaking drb~pss .5; attacking creator drb~ins .3, drb~dnk .3; decision making oiq~pss .15, oiq~drb .15;
     young sd: dnk x .8, tp x .8, oiq x .85, pss x .9 (ins, fg, drb carry the usage channel and stay).
"""
from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pd_model as M  # noqa: E402

KN = list(range(19, 41))
KEYS = M.KEYS
IDX = M.IDX


def resample(tab):
    return {k: [float(np.interp(a, M.AGEK, v)) for a in KN] for k, v in tab.items()}


def ramp(a, a0, v0, a1, v1):
    """Linear from (a0, v0) to (a1, v1), flat outside."""
    if a <= a0:
        return v0
    if a >= a1:
        return v1
    return v0 + (a - a0) / (a1 - a0) * (v1 - v0)


class G7Model(M.PD1):
    def __init__(self, mean, sd, R, lam, name):
        self.mean, self.sd, self.kappa, self.name = mean, sd, 0.0, name
        self.L = np.linalg.cholesky(R)
        self.lam = lam
        self.knots = KN

    def step(self, R, hgt, age, rng):
        age = np.asarray(age, float)
        n = len(age)
        m = np.stack([np.interp(age, self.knots, self.mean[k]) for k in KEYS], 1)
        s = np.stack([np.interp(age, self.knots, self.sd[k]) for k in KEYS], 1)
        e = np.clip(rng.standard_normal((n, 14)), -3, 3) @ self.L.T
        lam = np.interp(age, self.knots, self.lam)[:, None]
        f = np.clip(rng.standard_normal((n, 1)), -3, 3)
        e = np.sqrt(1 - lam ** 2) * e + lam * f
        new = np.floor(R + m + s * e + rng.uniform(0, 1, (n, 14)))
        return np.clip(new, 0, 100), hgt


def pd9u_tables():
    m, s = M._pd9_tables(True, True, True)
    for k in ["ins", "dnk", "fg", "drb"]:
        s[k] = [x * 1.5 for x in s[k][:4]] + s[k][4:]
    return resample(m), resample(s), [float(np.interp(a, M.AGEK, M.LAM_PD4)) for a in KN]


def g7a_tables(tp_vet=.55, vet_sd=(("dnk", .8), ("tp", .8), ("oiq", .8), ("drb", .8))):
    m, s, lam = pd9u_tables()
    _, s9 = M._pd9_tables(True, True, True)
    s9 = resample(s9)
    for k in ["ins", "dnk", "fg", "drb"]:
        young, old_ = s[k][KN.index(23)], s9[k][KN.index(31)]
        s[k] = [young if a <= 23 else (young * (old_ / young) ** ((a - 23) / 8) if a <= 31 else s9[k][KN.index(a)]) for a in KN]
    # strength: PD9U drops 1.8 -> 1.2 between 23 and 24; spread the same change over 23-26
    s["stre"] = [x if a <= 23 or a >= 26 else ramp(a, 23, s["stre"][KN.index(23)], 26, 1.2) for x, a in zip(s["stre"], KN)]
    # b. veteran ft mean
    ftm = {28: 0.1, 29: 0.05, 30: 0.0, 31: -0.1, 32: -0.3, 33: -0.33, 34: -0.35, 35: -0.38, 36: -0.4, 40: -0.6}
    m["ft"] = [m["ft"][i] if a < 28 else float(np.interp(a, list(ftm), list(ftm.values()))) for i, a in enumerate(KN)]
    # c. veteran ft sd
    s["ft"] = [s["ft"][i] if a <= 27 else ramp(a, 27, s["ft"][KN.index(27)], 32, 2.4) for i, a in enumerate(KN)]
    # d. veteran tp mean (R7A: ~55% of PD9U from 28)
    m["tp"] = [m["tp"][i] if a < 28 else tp_vet * m["tp"][i] for i, a in enumerate(KN)]
    # e. veteran sd cut from 31 (ramped over 29-31); R7A: dnk tp oiq drb x .8
    for k, f in vet_sd:
        s[k] = [x * ramp(a, 29, 1.0, 31, f) for x, a in zip(s[k], KN)]
    return m, s, lam


def g7c_tables():
    """R7C = R7A after the native development run (EVIDENCE_R7 section 6):
    - no veteran sd cut for dnk / oiq / drb: in R7A the league-relative permanent dispersion of BPM fell from .91 to
      .79 of real at 28-31 (OBPM .81 -> .72, TS% .73 -> .59), and these channels were already below real under PD9U;
    - veteran tp mean at 30% of PD9U from 28 (shooting touch at fixed difficulty is kept: FT; R7A's tp path alone
      still cut the three-point branch by 2.1-2.8 points over three years at 32-34, OLD 0.1-0.9, NBA share rises);
    - veteran tp sd x .85 from 31 (3PA share and 3P% permanent dispersion at 32+ above real under PD9U, at or
      below real with x .8)."""
    return g7a_tables(tp_vet=.3, vet_sd=(("tp", .85),))


def g7d_tables():
    """R7D = R7C + offensive-IQ development dispersion x 1.2 at 24-31 (ramped in over 23-24 and out over 31-33): tests
    whether the mid-career OBPM / TS% dispersion shortfall (.72-.87 of real in every PD arm) is closed by oiq, the
    rating that enters every shooting composite but hardly moves usage."""
    m, s, lam = g7c_tables()
    s["oiq"] = [x * (ramp(a, 23, 1.0, 24, 1.2) if a <= 24 else ramp(a, 31, 1.2, 33, 1.0)) for x, a in zip(s["oiq"], KN)]
    return m, s, lam


def block_R(base=None):
    R = M.corr_matrix() if base is None else base.copy()

    def put(a, b, v):
        R[IDX[a], IDX[b]] = R[IDX[b], IDX[a]] = v
    put("drb", "pss", .5)
    put("drb", "ins", .3)
    put("drb", "dnk", .3)
    put("oiq", "pss", .15)
    put("oiq", "drb", .15)
    assert np.linalg.eigvalsh(R).min() > 0.05
    return R


def g7b_tables():
    m, s, lam = g7a_tables()
    for k, f in [("dnk", .8), ("tp", .8), ("oiq", .85), ("pss", .9)]:
        s[k] = [x * ramp(a, 27, f, 30, 1.0) for x, a in zip(s[k], KN)]  # young reduction fades out by 30
    return m, s, lam


def PD9U_y():
    m, s, lam = pd9u_tables()
    return G7Model(m, s, M.corr_matrix(), lam, "PD9Uy")


def G7A():
    m, s, lam = g7a_tables()
    return G7Model(m, s, M.corr_matrix(), lam, "R7A")


def G7B():
    m, s, lam = g7b_tables()
    return G7Model(m, s, block_R(), lam, "R7B")


def R7C():
    m, s, lam = g7c_tables()
    return G7Model(m, s, M.corr_matrix(), lam, "R7C")


def R7D():
    m, s, lam = g7d_tables()
    return G7Model(m, s, M.corr_matrix(), lam, "R7D")


CANDIDATES = {"PD9Uy": PD9U_y, "R7A": G7A, "R7B": G7B, "R7C": R7C, "R7D": R7D}


def spec_of(model):
    L = model.L
    return {"name": model.name, "keys": KEYS, "knots": KN,
            "mean": {k: [round(float(x), 4) for x in model.mean[k]] for k in KEYS},
            "sd": {k: [round(float(x), 4) for x in model.sd[k]] for k in KEYS},
            "L": [[round(float(L[i, j]), 6) for j in range(i + 1)] for i in range(14)],
            "kappa": [0.0] * 14, "ref": [float(x) for x in M.REF], "lam": [round(float(x), 4) for x in model.lam]}
