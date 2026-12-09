"""Growth G8, study 0: the PX family. Separate learning from regression, keep Playground's pace.

One rating per ability, one change per offseason, no hidden value.
Physical ratings (stre spd jmp endu): delta = m(age) + s(age) * z, own small noise, no shared learning shock.
Skills (ins dnk ft fg tp oiq diq drb pss reb): delta = L - R.
  L = max(0, a(age) + sigma(age) * e) is learning, never negative: a weak year means stagnation, not lost skill.
    e = sqrt(1 - lam^2 - gam^2) * u_k + lam * c + gam * g_G(k), where c is the player's yearly general learning shock,
    g_G is a yearly shock of skill group G and u_k is the skill's own shock (all N(0, 1) clipped at +-3).
    Groups: inside (ins dnk reb), shooting (ft fg tp), creation (drb pss), reading (oiq diq).  Group and own shocks
    accumulate into lasting differences in a player's direction; the general shock gives breakouts and busts.
  R = reg(age) >= 0 is regression, deterministic, only from the late 20s.  Coaching scales L by 1 + ce and R by 1 - ce
    (the Playground convention: good coaching helps gains and softens declines).
Rounding is unbiased: floor(x + U).  Pre-draft development keeps the Playground formula (as for every research arm).

Calibration (this script): the yearly mean change of every rating, at every age, equals Playground's (OLD) realized
mean (scripts/bbgm_dev.py, ratings away from the 0/100 bounds), so league pace and ecology are Playground's; a and reg
are solved from sigma and an age-dependent openness a / sigma.  Variants change only the named part.

usage: 800_g8_px.py OUT_DIR NAME [NAME ...]      writes OUT_DIR/NAME.json (spec with selftest)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import brentq
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bbgm_dev  # noqa: E402

KEYS = bbgm_dev.KEYS
PHYS = ["stre", "spd", "jmp", "endu"]
SKILLS = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
GROUP = {"ins": 0, "dnk": 0, "reb": 0, "ft": 1, "fg": 1, "tp": 1, "drb": 2, "pss": 2, "oiq": 3, "diq": 3}
KNOTS = list(range(19, 41))
R8L = json.loads((Path(__file__).resolve().parents[1] / "cloud/pd/R8L.json").read_text())


def old_moments(formula="playground", n=200_000, seed=7):
    """Realized mean and sd of each rating's yearly change at each age (ratings 50, default coaching)."""
    rng = np.random.default_rng(seed)
    mean, sd = {k: [] for k in KEYS}, {k: [] for k in KEYS}
    for age in KNOTS:
        R = {k: np.full(n, 50.0) for k in KEYS}
        out = bbgm_dev.develop_season(R, np.full(n, float(age)), rng, formula)
        for k in KEYS:
            mean[k].append(float((out[k] - 50).mean()))
            sd[k].append(float((out[k] - 50).std()))
    return mean, sd


def censored_mean(a, s):
    """E[max(0, a + s Z)] for Z ~ N(0, 1) (the clip at +-3 changes it by < .2%)."""
    return s * norm.pdf(a / s) + a * norm.cdf(a / s)


def inv_censored(target, s):
    """x with E[max(0, x + s Z)] = target (target > 0)."""
    return brentq(lambda x: censored_mean(x, s) - target, -40 * s - 50, 40 * s + 50)


def solve_skill(target, sigma, openness, tau):
    """Learning location a and regression location rho so that E[L] - E[R] = target.  a = openness * sigma unless the
    target needs more learning than that gives (then there is no regression and a is solved)."""
    a = openness * sigma
    el = censored_mean(a, sigma)
    if el > target + 1e-3:
        need = el - target
        rho = inv_censored(need, tau) if tau > 0 else need
        return a, rho
    return inv_censored(max(target, 1e-3), sigma), (-10 * tau if tau > 0 else 0.0)


def piece(age_vals):
    """Piecewise-linear schedule over KNOTS from {age: value} anchors."""
    ages = sorted(age_vals)
    return [float(np.interp(x, ages, [age_vals[a] for a in ages])) for x in KNOTS]


# regression scale by kind of skill: shooting touch and reading keep best, athletic finishing and boards lose most
TAU_KIND = {"ft": .7, "fg": .7, "tp": .7, "oiq": .6, "diq": .6, "ins": 1.25, "dnk": 1.25, "reb": 1.25, "drb": 1.0, "pss": 1.0}
BASE = {
    "sigma": piece({19: 7, 23: 7, 25: 6, 28: 5, 31: 4, 34: 3, 40: 2.5}),   # learning scale
    "open": piece({19: -0.3, 25: -0.6, 28: -0.9, 32: -1.1, 36: -1.3, 40: -1.3}),  # a / sigma
    "eta": piece({19: 0.5, 25: 0.5, 29: 0.55, 34: 0.4, 40: 0.4}),          # good-year multiplier strength
    "gam": piece({19: 0.45, 40: 0.45}),                                       # group share of a skill's learning shock
    "tau": piece({19: 0, 23: 0, 24: 0.5, 26: 2.0, 28: 2.8, 31: 3.2, 40: 3.0}),  # regression scale (0 while young)
    "mu": piece({19: 0.7, 40: 0.7}),                                          # bad-year share of a skill's regression
    "iq_sigma_scale": 1.3,
}


_CRN = np.random.default_rng(5).standard_normal((2, 60_000))


def capped_mean(a, s, cap, eta, mclip):
    """E[cap tanh(max(0, a + s e) M / cap)] by fixed draws (e, c ~ N(0, 1) clipped; M = exp(eta c - eta^2 / 2))."""
    e, c = np.clip(_CRN[0], -3, 3), np.clip(_CRN[1], -mclip, mclip)
    L = np.maximum(0, a + s * e) * np.exp(eta * c - eta ** 2 / 2)
    return float(np.mean(cap * np.tanh(L / cap)))


def solve_skill_mc(target, sigma, openness, tau, cap, eta, mclip):
    """As solve_skill, with the capped learning: location a = openness sigma when its learning exceeds the target
    (the excess is the mean regression rho), else the location whose learning meets the target (no regression)."""
    a = openness * sigma
    el = capped_mean(a, sigma, cap, eta, mclip)
    if el > target + 1e-3:
        return a, (inv_censored(el - target, tau) if tau > 0 else el - target)
    lo, hi = a, a + 40
    return brentq(lambda x: capped_mean(x, sigma, cap, eta, mclip) - max(target, 1e-3), lo, hi), (-10 * tau if tau > 0 else 0.0)


def build(name, phys="R8L", skill_from_r8l_at=None, **over):
    p = {**BASE, **over}
    om, osd = old_moments()
    if skill_from_r8l_at is not None:  # mature skill means from the evidence-based R8L path, Playground's before
        for k in SKILLS:
            r8 = [float(np.interp(x, R8L["knots"], R8L["mean"][k])) for x in KNOTS]
            om[k] = [o if x < skill_from_r8l_at else r for x, o, r in zip(KNOTS, om[k], r8)]
    spec = {"name": name, "family": "PX", "keys": KEYS, "knots": KNOTS, "skills": SKILLS,
            "group": [GROUP[k] for k in SKILLS], "ngroups": 4, "eta": p["eta"], "gam": p["gam"], "mu": p["mu"],
            "phys": {}, "a": {}, "sigma": {}, "rho": {}, "tau": {},
            # learning shift of the non-reading skills per 10 points of the player's reading (mean of oiq, diq) above
            # `iq_ref`: basketball sense keeps a mature player learning (absent = 0)
            "iq_learn": p.get("iq_learn", [0.0] * len(KNOTS)), "iq_ref": p.get("iq_ref", 55.0)}
    # PX8 bounds (absent = unbounded, PX6/PX7): a year's learning of one skill is lcap tanh(L / lcap) (no one-year
    # leap past lcap); the good-year draw is clipped to +-mclip; the reading term (iq - iq_ref) / 10 to [-iq_lo, iq_hi]
    if "lcap" in p:
        spec["lcap"], spec["mclip"] = p["lcap"], p.get("mclip", 3.0)
        spec["iq_lo"], spec["iq_hi"] = p.get("iq_lo", 9.0), p.get("iq_hi", 9.0)
    if "kappa" in p:  # the player's learning year shared by all skills (additive share of the learning shock)
        spec["kappa"] = p["kappa"]
    if "spec_learn" in p:  # strengths develop: shift per 10 points a non-reading skill stands above the player's own
        spec["spec_learn"], spec["spec_clip"] = p["spec_learn"], p.get("spec_clip", 1.5)  # mean of those 8 skills
    for k in PHYS:
        if phys == "R8L":  # verified physical stability (EVIDENCE R6-R8)
            m = [float(np.interp(x, R8L["knots"], R8L["mean"][k])) for x in KNOTS]
        else:  # Playground's mean physical path, with the stable R8L noise
            m = om[k]
        s = [float(np.interp(x, R8L["knots"], R8L["sd"][k])) for x in KNOTS]
        spec["phys"][k] = {"mean": m, "sd": s}
    for k in SKILLS:
        sc = p["iq_sigma_scale"] if k in ("oiq", "diq") else 1.0
        sig = [s * sc for s in p["sigma"]]
        tau = [t * TAU_KIND[k] for t in p["tau"]]
        if "lcap" in p:
            cap = [c * (p.get("iq_cap_scale", 1.2) if k in ("oiq", "diq") else 1.0) for c in p["lcap"]]
            sol = [solve_skill_mc(t, s, o, u, c, e, p.get("mclip", 3.0)) for t, s, o, u, c, e in
                   zip(om[k], sig, p["open"], tau, cap, p["eta"])]
        else:
            sol = [solve_skill(t, s, o, u) for t, s, o, u in zip(om[k], sig, p["open"], tau)]
        spec["a"][k] = [round(a, 4) for a, _ in sol]
        spec["rho"][k] = [round(r, 4) for _, r in sol]
        spec["sigma"][k] = [round(s, 4) for s in sig]
        spec["tau"][k] = [round(u, 4) for u in tau]
    spec["selftest"] = selftest(spec)
    return spec


def step(spec, R, age, rng, ce=0.0):
    """One offseason for rows of ratings R (n x 14, KEYS order) at ages `age` (n,), mirroring the TypeScript port."""
    n = R.shape[0]
    out = R.copy()
    clip = lambda z: np.clip(z, -3, 3)  # noqa: E731
    it = lambda v: np.interp(age, spec["knots"], v)  # noqa: E731
    for k in PHYS:
        i = KEYS.index(k)
        m = it(spec["phys"][k]["mean"])
        m = m * (1 + np.sign(m) * ce)
        x = R[:, i] + m + it(spec["phys"][k]["sd"]) * clip(rng.standard_normal(n))
        out[:, i] = np.clip(np.floor(x + rng.uniform(0, 1, n)), 0, 100)
    eta, gam, mu = it(spec["eta"]), it(spec["gam"]), it(spec["mu"])
    mc = spec.get("mclip", 3.0)
    M = np.exp(eta * np.clip(rng.standard_normal(n), -mc, mc) - eta ** 2 / 2)  # the player's good / poor learning year
    d = clip(rng.standard_normal(n))                               # the player's declining year (mature ages)
    g = clip(rng.standard_normal((n, spec["ngroups"])))
    kap = it(spec["kappa"]) if "kappa" in spec else 0.0
    cc = clip(rng.standard_normal(n)) if "kappa" in spec else 0.0
    iq = (R[:, KEYS.index("oiq")] + R[:, KEYS.index("diq")]) / 2
    shift = it(spec.get("iq_learn", [0.0] * len(spec["knots"]))) * np.clip(
        (iq - spec.get("iq_ref", 55.0)) / 10, -spec.get("iq_lo", 9.0), spec.get("iq_hi", 9.0))
    NONIQ = [KEYS.index(k) for k in SKILLS if k not in ("oiq", "diq")]
    own = R[:, NONIQ].mean(1)
    lam = it(spec["spec_learn"]) if "spec_learn" in spec else 0.0
    for j, k in enumerate(SKILLS):
        i = KEYS.index(k)
        e = kap * cc + gam * g[:, spec["group"][j]] + np.sqrt(1 - gam ** 2 - kap ** 2) * clip(rng.standard_normal(n))
        sh = 0.0 if k in ("oiq", "diq") else shift + lam * np.clip((R[:, i] - own) / 10, -spec.get("spec_clip", 1.5),
                                                                    spec.get("spec_clip", 1.5))
        L = np.maximum(0, it(spec["a"][k]) + sh + it(spec["sigma"][k]) * e) * M * (1 + ce)
        if "lcap" in spec:
            cap = it(spec["lcap"]) * (spec.get("iq_cap_scale", 1.2) if k in ("oiq", "diq") else 1.0)
            L = cap * np.tanh(L / cap)
        v = mu * d + np.sqrt(1 - mu ** 2) * clip(rng.standard_normal(n))
        Rg = np.maximum(0, it(spec["rho"][k]) + it(spec["tau"][k]) * v) * (1 - ce)
        out[:, i] = np.clip(np.floor(R[:, i] + L - Rg + rng.uniform(0, 1, n)), 0, 100)
    return out


def selftest(spec, n=200_000, age=21):
    rng = np.random.default_rng(21)
    R = np.full((n, 14), 50.0)
    d = step(spec, R, np.full(n, float(age)), rng) - 50
    return {"age": age, "mean": [round(float(v), 3) for v in d.mean(0)], "sd": [round(float(v), 3) for v in d.std(0)]}


VARIANTS = {
    "V3": dict(phys="R8L", sigma=piece({19: 8, 23: 8, 25: 7, 28: 6.5, 31: 5, 34: 3.5, 40: 3}),
               open=piece({19: -0.4, 25: -0.8, 28: -1.2, 32: -1.4, 36: -1.5, 40: -1.5}),
               eta=piece({19: 0.6, 25: 0.65, 29: 0.7, 34: 0.5, 40: 0.5}),
               tau=piece({19: 0, 23: 0, 24: 0.8, 26: 2.8, 28: 3.6, 31: 4.0, 40: 3.6})),
    "V4": dict(phys="R8L", skill_from_r8l_at=24, sigma=piece({19: 8, 23: 8, 25: 7.5, 28: 7, 31: 5, 34: 3.5, 40: 3}),
               open=piece({19: -0.4, 25: -0.9, 28: -1.3, 32: -1.5, 36: -1.6, 40: -1.6}),
               eta=piece({19: 0.6, 24: 0.75, 29: 0.8, 34: 0.55, 40: 0.5}),
               tau=piece({19: 0, 24: 0, 26: 0.8, 28: 2.0, 31: 3.2, 40: 3.4})),
    "V5": dict(phys="R8L", skill_from_r8l_at=24, sigma=piece({19: 8, 23: 8, 25: 8, 28: 8, 31: 5.5, 34: 3.5, 40: 3}),
               open=piece({19: -0.4, 25: -1.0, 28: -1.5, 32: -1.6, 36: -1.7, 40: -1.7}),
               eta=piece({19: 0.6, 24: 0.85, 29: 0.9, 34: 0.6, 40: 0.5}),
               tau=piece({19: 0, 24: 0, 26: 0.8, 28: 2.0, 31: 3.2, 40: 3.4})),
    "V6": dict(phys="R8L", skill_from_r8l_at=24, sigma=piece({19: 8, 23: 8, 25: 8, 28: 8, 31: 5.5, 34: 3.5, 40: 3}),
               open=piece({19: -0.4, 25: -1.0, 28: -1.5, 32: -1.6, 36: -1.7, 40: -1.7}),
               eta=piece({19: 0.7, 24: 1.0, 29: 1.0, 34: 0.7, 40: 0.6}),
               mu=piece({19: 0.95, 40: 0.95}),
               tau=piece({19: 0, 24: 0.5, 26: 2.5, 28: 3.5, 31: 4.0, 40: 4.0})),
    # native candidates (fixed-player readout: EVIDENCE_G8 sec 2): V6, with the verified (R8L) or Playground physical path
    "PX6": dict(phys="R8L", skill_from_r8l_at=24, sigma=piece({19: 8, 23: 8, 25: 8, 28: 8, 31: 5.5, 34: 3.5, 40: 3}),
                open=piece({19: -0.4, 25: -1.0, 28: -1.5, 32: -1.6, 36: -1.7, 40: -1.7}),
                eta=piece({19: 0.7, 24: 1.0, 29: 1.0, 34: 0.7, 40: 0.6}), mu=piece({19: 0.95, 40: 0.95}),
                tau=piece({19: 0, 24: 0.5, 26: 2.5, 28: 3.5, 31: 4.0, 40: 4.0})),
    "V7": dict(phys="R8L", skill_from_r8l_at=24, sigma=piece({19: 8, 23: 8, 25: 8.5, 28: 9, 31: 6, 34: 3.5, 40: 3}),
               open=piece({19: -0.4, 25: -1.1, 28: -1.6, 32: -1.7, 36: -1.8, 40: -1.8}),
               eta=piece({19: 0.7, 24: 1.1, 29: 1.1, 34: 0.7, 40: 0.6}), gam=piece({19: 0.55, 40: 0.55}),
               mu=piece({19: 0.95, 40: 0.95}),
               tau=piece({19: 0, 24: 0.8, 26: 3.0, 28: 4.0, 31: 4.5, 40: 4.5})),
}

VARIANTS["PX7"] = {**VARIANTS["PX6"], "iq_sigma_scale": 0.75,
                   "open": piece({19: -0.4, 25: -0.85, 28: -1.3, 32: -1.5, 36: -1.7, 40: -1.7}),
                   "iq_learn": piece({19: 0, 21: 0, 23: 1.5, 29: 1.5, 33: 0.5, 36: 0, 40: 0})}
VARIANTS["PX7a"] = {**VARIANTS["PX7"], "iq_learn": piece({19: 0, 21: 0, 23: 2.5, 29: 2.5, 33: 0.8, 36: 0, 40: 0})}
VARIANTS["PX7n"] = {**VARIANTS["PX7"], "iq_learn": [0.0] * len(KNOTS)}
VARIANTS["PX7b"] = {**VARIANTS["PX6"], "iq_sigma_scale": 0.55,
                    "open": piece({19: -0.4, 24: -0.5, 27: -0.6, 30: -0.8, 33: -1.2, 36: -1.5, 40: -1.6}),
                    "iq_learn": piece({19: 0, 21: 0, 23: 3, 30: 3, 33: 1, 36: 0, 40: 0}), "iq_ref": 50.0}
VARIANTS["PX7c"] = {**VARIANTS["PX7b"], "sigma": piece({19: 8, 23: 8, 25: 8, 28: 8, 31: 6, 34: 4, 40: 3}),
                    "open": piece({19: -0.4, 24: -0.4, 27: -0.45, 30: -0.6, 33: -1.0, 36: -1.4, 40: -1.6}),
                    "tau": piece({19: 0, 24: 0.8, 26: 3.0, 28: 4.0, 31: 4.5, 40: 4.5})}
VARIANTS["PX7d"] = {**VARIANTS["PX7b"], "tau": piece({19: 0, 24: 0, 26: 0.5, 28: 1.0, 31: 1.5, 40: 1.5})}
VARIANTS["PX7e"] = {**VARIANTS["PX7b"], "tau": piece({19: 0, 24: 0, 26: 0.5, 28: 1.0, 31: 1.5, 40: 1.5}),
                    "open": piece({19: -0.4, 24: -0.6, 27: -0.75, 30: -0.95, 33: -1.25, 36: -1.5, 40: -1.6})}
VARIANTS["PX7f"] = {**VARIANTS["PX7e"], "eta": piece({19: 0.8, 22: 1.2, 26: 1.2, 29: 1.0, 34: 0.7, 40: 0.6})}
VARIANTS["PX7g"] = {**VARIANTS["PX7e"], "eta": piece({19: 0.8, 22: 1.2, 26: 1.2, 29: 1.0, 34: 0.7, 40: 0.6}),
                    "sigma": piece({19: 8, 22: 9.5, 25: 9.5, 28: 8, 31: 5.5, 34: 3.5, 40: 3})}
VARIANTS["PX8"] = {**VARIANTS["PX7e"], "lcap": piece({19: 12, 23: 11, 26: 9, 29: 7, 32: 5.5, 36: 4.5, 40: 4}),
                   "mclip": 2.5, "iq_learn": piece({19: 0, 21: 0, 23: 2, 30: 2, 33: 1, 36: 0.5, 40: 0.5}),
                   "iq_lo": 1.5, "iq_hi": 1.25}
VARIANTS["PX8a"] = {**VARIANTS["PX8"], "lcap": piece({19: 10, 23: 9, 26: 7.5, 29: 6, 32: 5, 36: 4, 40: 3.5})}
VARIANTS["PX8b"] = {**VARIANTS["PX8"], "kappa": piece({19: 0.6, 25: 0.6, 29: 0.55, 34: 0.45, 40: 0.4}),
                    "gam": piece({19: 0.5, 40: 0.5}), "eta": piece({19: 0.35, 40: 0.35}),
                    "sigma": piece({19: 9, 23: 9, 25: 9, 28: 8.5, 31: 6, 34: 4, 40: 3}),
                    "lcap": piece({19: 13, 23: 12, 26: 10, 29: 8, 32: 6, 36: 5, 40: 4})}
VARIANTS["PX8c"] = {**VARIANTS["PX8b"], "kappa": piece({19: 0.7, 25: 0.7, 29: 0.6, 34: 0.5, 40: 0.4}),
                    "gam": piece({19: 0.45, 40: 0.45}),
                    "sigma": piece({19: 10.5, 23: 10.5, 25: 10, 28: 9, 31: 6.5, 34: 4, 40: 3}),
                    "open": piece({19: -0.55, 24: -0.75, 27: -0.9, 30: -1.1, 33: -1.35, 36: -1.55, 40: -1.6})}
VARIANTS["PX8d"] = {**VARIANTS["PX8c"], "kappa": piece({19: 0.75, 25: 0.75, 29: 0.65, 34: 0.5, 40: 0.4}),
                    "gam": piece({19: 0.4, 40: 0.4}),
                    "sigma": piece({19: 13, 23: 13, 25: 12, 28: 10, 31: 7, 34: 4.5, 40: 3}),
                    "open": piece({19: -0.65, 24: -0.8, 27: -0.95, 30: -1.15, 33: -1.35, 36: -1.55, 40: -1.6}),
                    "lcap": piece({19: 18, 23: 16, 26: 13, 29: 10, 32: 7, 36: 5.5, 40: 4.5})}
VARIANTS["PX8e"] = {**VARIANTS["PX8d"], "eta": piece({19: 0.6, 40: 0.5}), "mclip": 2.0}
VARIANTS["PX8f"] = {**VARIANTS["PX8d"], "spec_learn": piece({19: 1.5, 30: 1.5, 34: 0.75, 40: 0.5})}
VARIANTS["PX8g"] = {**VARIANTS["PX8d"], "spec_learn": piece({19: 1.5, 30: 1.5, 34: 0.75, 40: 0.5}),
                    "kappa": piece({19: 0.65, 25: 0.65, 29: 0.6, 34: 0.5, 40: 0.4}), "gam": piece({19: 0.5, 40: 0.5})}
VARIANTS["PX8h"] = {**VARIANTS["PX8g"], "spec_learn": piece({19: 2.5, 30: 2.5, 34: 1.25, 40: 0.75})}
VARIANTS["PX8i"] = {**VARIANTS["PX8h"], "sigma": piece({19: 13, 23: 13, 25: 13, 28: 12, 31: 8, 34: 4.5, 40: 3}),
                    "lcap": piece({19: 18, 23: 16, 26: 14, 29: 12, 32: 8, 36: 5.5, 40: 4.5})}
VARIANTS["PX8j"] = {**VARIANTS["PX8i"], "iq_learn": piece({19: 0, 21: 0, 23: 3, 30: 3, 33: 1.5, 36: 0.5, 40: 0.5})}
VARIANTS["PX8k"] = {**VARIANTS["PX8j"], "kappa": piece({19: 0.65, 25: 0.7, 29: 0.7, 34: 0.5, 40: 0.4}),
                    "gam": piece({19: 0.5, 25: 0.45, 29: 0.45, 34: 0.5, 40: 0.5})}
VARIANTS["PX6B"] = {**VARIANTS["PX6"], "phys": "OLD"}

if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for nm in sys.argv[2:]:
        s = build(nm, **VARIANTS[nm])
        (out / f"{nm}.json").write_text(json.dumps(s, separators=(",", ":")))
        print(nm, "selftest mean", s["selftest"]["mean"])
        print(nm, "selftest sd  ", s["selftest"]["sd"])
