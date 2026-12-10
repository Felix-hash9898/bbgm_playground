"""Growth G9, study 812: the PX9 family. One development logic for learning, keeping and losing skills.

PX8k (study 800) is the base: physical path, learning shocks (player year M, common kappa, group gam, own), caps,
regression with a declining-year factor, coaching and rounding are unchanged.  What changes:

1. Mean paths.  PX8k copied Playground's mean change at <= 23 and R8L's at >= 24, which breaks every skill at
   23 -> 24 (reading: +3.5 -> +0.5 a year) and again at 27 -> 28.  PX9 takes smooth mean paths per skill
   (`target`, points a year by age knot), set from the NBA box age curves read through GameSim (study 811) and
   the league's level; a and rho are re-solved on the real rating population at each age so that the realised
   mean equals the target whatever the shifts below do to it.
2. Learning shifts.  PX8k shifted learning by the skill's standing above the player's own mean (strengths develop,
   spec_learn) and by reading (iq_learn).  PX9 can replace either by a foundation term: a skill learns faster
   when it lies below the level its related abilities support, slower when above (found_learn per age knot,
   (F_k - r_k) / 10 clipped to +-found_clip; F_k = weighted mean of the related ratings, `found`).
3. Physical erosion.  Skills whose real expression rests on athleticism that GameSim's composite leaves out
   (rim finishing: shootingAtRim has no jmp or spd) lose with the player's own physical decline that year:
   R_k += phys_link_k * max(0, -(mean change of the linked physical ratings)).
usage: 812_g9_px9.py OUT_DIR PANEL NAME [NAME ...]   (PANEL gives the real pre-growth rating population by age)
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
_s = importlib.util.spec_from_file_location("px", HERE / "800_g8_px.py")
px = importlib.util.module_from_spec(_s)
_s.loader.exec_module(px)
KEYS, SKILLS, KNOTS, PHYS = px.KEYS, px.SKILLS, px.KNOTS, px.PHYS
PX8K = json.loads((HERE.parent / "cloud/pd/PX8k.json").read_text())
ALLK = ["hgt"] + KEYS


def step9(spec, R, hgt, age, rng, ce=0.0):
    """One offseason; R n x 14 (KEYS order), hgt n.  Mirrors developPX in the TypeScript port (same draw order:
    physical, M, d, groups, common, then per skill e and v; no extra draws for the PX9 terms)."""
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
    M = np.exp(eta * np.clip(rng.standard_normal(n), -mc, mc) - eta ** 2 / 2)
    d = clip(rng.standard_normal(n))
    g = clip(rng.standard_normal((n, spec["ngroups"])))
    kap = it(spec["kappa"]) if "kappa" in spec else 0.0
    cc = clip(rng.standard_normal(n)) if "kappa" in spec else 0.0
    iq = (R[:, KEYS.index("oiq")] + R[:, KEYS.index("diq")]) / 2
    shift = it(spec.get("iq_learn", [0.0] * len(spec["knots"]))) * np.clip(
        (iq - spec.get("iq_ref", 55.0)) / 10, -spec.get("iq_lo", 9.0), spec.get("iq_hi", 9.0))
    nonid = [KEYS.index(k) for k in SKILLS if k not in ("oiq", "diq")]
    own = R[:, nonid].mean(1)
    lam = it(spec["spec_learn"]) if "spec_learn" in spec else 0.0
    fl = it(spec["found_learn"]) if "found_learn" in spec else 0.0
    full = {"hgt": hgt, **{k: R[:, KEYS.index(k)] for k in KEYS}}
    dphys = {k: out[:, KEYS.index(k)] - R[:, KEYS.index(k)] for k in PHYS}
    for j, k in enumerate(SKILLS):
        i = KEYS.index(k)
        e = kap * cc + gam * g[:, spec["group"][j]] + np.sqrt(1 - gam ** 2 - kap ** 2) * clip(rng.standard_normal(n))
        sh = 0.0 if k in ("oiq", "diq") else shift + lam * np.clip((R[:, i] - own) / 10, -spec.get("spec_clip", 1.5),
                                                                    spec.get("spec_clip", 1.5))
        shF = 0.0
        steady = spec.get("found_steady", False)
        if "found" in spec and k in spec["found"]:
            rel, w = spec["found"][k]["keys"], spec["found"][k]["w"]
            F = sum(wi * full[r] for r, wi in zip(rel, w)) / sum(w) + spec["found"][k].get("off", 0.0)
            fc = spec.get("found_clip", 2.0)
            shF = fl * np.clip((F - R[:, i]) / 10, 0.0 if (steady or spec.get("found_one_sided")) else -fc, fc)
        L = np.maximum(0, it(spec["a"][k]) + sh + (0.0 if steady else shF) + it(spec["sigma"][k]) * e) * M * (1 + ce)
        if steady or "practice" in spec:
            L = L + np.maximum(0, (it(spec["practice"]) if "practice" in spec else 0.0) + (shF if steady else 0.0)) * (1 + ce)
        if "lcap" in spec:
            cap = it(spec["lcap"]) * (spec.get("iq_cap_scale", 1.2) if k in ("oiq", "diq") else 1.0)
            L = cap * np.tanh(L / cap)
        v = mu * d + np.sqrt(1 - mu ** 2) * clip(rng.standard_normal(n))
        Rg = np.maximum(0, it(spec["rho"][k]) + it(spec["tau"][k]) * v) * (1 - ce)
        if "phys_link" in spec and k in spec["phys_link"]:
            pl = spec["phys_link"][k]
            dp = sum(dphys[p] for p in pl["keys"]) / len(pl["keys"])
            Rg = Rg + pl["c"] * np.maximum(0, -dp)
        out[:, i] = np.clip(np.floor(R[:, i] + L - Rg + rng.uniform(0, 1, n)), 0, 100)
    return out


def population(panel):
    """Real pre-growth rating rows (non-injured) by age 19-40, from the baseline arm of a panel."""
    cols = ["arm", "age", "prior_damage"] + [f"pre_{k}" for k in ALLK]
    p = pd.read_parquet(panel, columns=cols, filters=[("arm", "in", ["OLD"])])
    p = p[((p.prior_damage == 0) | p.prior_damage.isna()) & p.age.between(19, 40)].dropna()
    return {a: p[p.age == a][[f"pre_{k}" for k in ALLK]].to_numpy(float) for a in KNOTS if (p.age == a).sum() >= 50}


def realised_mean(spec, pop, age, reps=3, seed=11):
    X = pop[age]
    tot = np.zeros(14)
    for r in range(reps):
        rng = np.random.default_rng(seed + r)
        out = step9(spec, X[:, 1:], X[:, 0], np.full(len(X), float(age)), rng)
        tot += (out - X[:, 1:]).mean(0)
    return tot / reps


def calibrate(spec, pop, target, iters=10):
    """Re-solve rho (and a when rho would have to go below 0) per skill and knot so that the realised mean change
    on the real population equals target[k][knot].  Knots without a population (old ages) keep the shift found
    at the nearest knot that has one."""
    for it_ in range(iters):
        worst, where = 0.0, None
        for xi, age in enumerate(KNOTS):
            a = age if age in pop else min(pop, key=lambda x: abs(x - age))
            m = realised_mean(spec, pop, a)
            for k in SKILLS:
                gap = m[KEYS.index(k)] - target[k][xi]
                if abs(gap) > worst:
                    worst, where = abs(gap), (age, k, round(gap, 2))
                if age <= spec.get("calib_a_until", 0):  # move the learning location, keep the regression
                    spec["a"][k][xi] = round(spec["a"][k][xi] - gap * 2.0, 4)
                    continue
                rho = spec["rho"][k][xi] + gap
                floor = -1.0 * spec["tau"][k][xi]  # below this the regression is almost never active
                if rho < floor:
                    spec["a"][k][xi] = round(spec["a"][k][xi] + (floor - rho) * 2.0, 4)  # learning supplies the rest
                    rho = floor
                spec["rho"][k][xi] = round(rho, 4)
        print(f"  calibrate pass {it_}: worst gap {worst:.3f} at {where}", flush=True)
        if worst < 0.05:
            break
    return spec


def selftest9(spec, n=200_000, age=21):
    """As study 800's selftest (all 15 ratings 50, age 21), through step9."""
    rng = np.random.default_rng(21)
    R = np.full((n, 14), 50.0)
    d = step9(spec, R, np.full(n, 50.0), np.full(n, float(age)), rng) - 50
    return {"age": age, "mean": [round(float(v), 3) for v in d.mean(0)], "sd": [round(float(v), 3) for v in d.std(0)]}


def piece(d):
    return px.piece(d)


def build9(name, pop, target, base=PX8K, **over):
    spec = json.loads(json.dumps(base))
    spec["name"] = name
    for k, v in over.items():
        spec[k] = v
    spec = calibrate(spec, pop, target)
    for k in SKILLS:  # knot 19 has no population of its own: it takes knot 20's solution
        spec["a"][k][0], spec["rho"][k][0] = spec["a"][k][1], spec["rho"][k][1]
    spec.pop("calib_a_until", None)
    return spec


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    pop = population(sys.argv[2])
    _v = importlib.util.spec_from_file_location("g9v", HERE / "g9_variants.py")  # targets and variants
    V = importlib.util.module_from_spec(_v)
    _v.loader.exec_module(V)
    for nm in sys.argv[3:]:
        tgt, over = V.VARIANTS[nm]
        s = build9(nm, pop, tgt, **over)
        s["selftest"] = selftest9(s)
        (out / f"{nm}.json").write_text(json.dumps(s, separators=(",", ":")))
        print(nm, "written")
