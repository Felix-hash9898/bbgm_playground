"""Growth round 7, study 6: basketball-plausible development blocks that cut single-rating churn and keep the box score.

Linear screen with study 703's GameSim response J, the non-rating permanent part C_other and the real target
(league-relative units). The yearly rating covariance of a candidate is built analytically: S = D R D with the
young common shock lam folded into R (loading lam on all 14 ratings), plus 1/12 for stochastic rounding.
Family (each element has a basketball reading; nothing GameSim-specific such as tp moving against fg):
  sd multipliers m_k on PD9 (no U) for ins dnk fg tp ft oiq drb pss;
  playmaking block: corr(drb, pss) = a, corr(drb, oiq) = corr(pss, oiq) = b;
  attacking creator: corr(drb, ins) = corr(drb, dnk) = c (a handler who gets to the rim and the line);
  existing blocks unchanged: physical, finishing ins-dnk .5, ins-fg .3, dnk-fg .2, jump-shot trio .35.
Constraints (squared log-ratio penalties outside the bands), versus the real target in league-relative units:
  usage plays36 >= .95; BPM >= PD9U (it is .82 of target young); ast36, tov36 <= 1.05 (or PD9U if already above);
  ft_pct within .9-1.1; other channels not below .95 of PD9U.  Correlations ast~tov, fta~tov, ast~fta toward real.
Minimise the churn of all eight skill ratings: mean of sd_k^2 / sd_PD9U,k^2; multipliers kept within 1/1.6-1.6.
Every channel stays inside the envelope spanned by PD9U and the real target (+-5%).
Output: results/g7/block_screen.json
"""
import json
import os
import importlib.util
import numpy as np
import pandas as pd
from scipy.optimize import minimize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "scripts", file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


import sys
sys.path.insert(0, os.path.join(ROOT, "scripts"))
M = load("pdm", "pd_model.py")
m3 = load("m703", "703_g7_inverse_rating_covariance.py")
RK, CH = m3.RK, m3.CH  # RK starts with hgt
KEYS = M.KEYS
FREE = ["ins", "dnk", "fg", "tp", "ft", "oiq", "drb", "pss"]
AGES = {"<=27": [20, 21, 22, 23, 24, 25, 26, 27], "28+": [28, 29, 30, 31, 32, 33, 34, 35]}


def model_S(sd_tab, R14, lam_tab, ages):
    """Average yearly covariance over ages (hgt first, then KEYS), analytic."""
    S = np.zeros((15, 15))
    for a in ages:
        s = np.array([M.interp(a, M.AGEK, sd_tab[k]) for k in KEYS])
        lam = M.interp(a, M.AGEK, lam_tab) if lam_tab is not None else 0.0
        R = (1 - lam ** 2) * R14 + lam ** 2 * np.ones((14, 14))
        np.fill_diagonal(R, 1.0)
        C = np.outer(s, s) * R + np.eye(14) / 12
        S[1:, 1:] += C / len(ages)
    return S


def corr(C):
    s = np.sqrt(np.clip(np.diag(C), 1e-12, None))
    return C / np.outer(s, s)


def candidate(mult, a, b, c, base_sd):
    sd = {k: list(v) for k, v in base_sd.items()}
    for k, f in mult.items():
        sd[k] = [x * f for x in sd[k]]
    R = M.corr_matrix()
    I = M.IDX
    def s(x, y, v):
        R[I[x], I[y]] = R[I[y], I[x]] = v
    s("drb", "pss", a)
    s("drb", "oiq", b)
    s("pss", "oiq", b)
    s("drb", "ins", c)
    s("drb", "dnk", c)
    R = M.nearest_corr(R) if np.linalg.eigvalsh(R).min() < 1e-6 else R
    return sd, R


def evaluate(J, S, other, target, base):
    C = J @ S @ J.T + other
    v = np.sqrt(np.clip(np.diag(C), 0, None))
    out = {"vs_target": dict(zip(CH, (v / np.sqrt(np.diag(target))).round(3))),
           "vs_pd9u": dict(zip(CH, (v / np.sqrt(np.diag(base))).round(3)))}
    R, Rt = corr(C), corr(target)
    out["corr"] = {f"{x}~{y}": (round(R[CH.index(x), CH.index(y)], 2), round(Rt[CH.index(x), CH.index(y)], 2))
                   for x, y in [("ast36", "tov36"), ("fta36", "tov36"), ("ast36", "fta36"), ("rim36", "fta36"),
                                ("mid36", "three36"), ("ft_pct", "mid36"), ("plays36", "bpm")]}
    return C, out


def main():
    P = pd.read_pickle(os.path.join(ROOT, "results/g7/inverse_J.pkl"))
    J = P["J"].to_numpy()
    base_m, base_sd = M._pd9_tables(True, True, True)  # PD9: A + C + R, no U
    u_sd = {k: list(v) for k, v in base_sd.items()}
    for k in ["ins", "dnk", "fg", "drb"]:
        u_sd[k] = [x * 1.5 for x in u_sd[k][:4]] + u_sd[k][4:]
    results = {}
    for band in ["<=27", "28+"]:
        tag = band.replace("<=", "le").replace("+", "p")
        other = np.load(os.path.join(ROOT, f"results/g7/inverse_other_{tag}.npy"))
        target = np.load(os.path.join(ROOT, f"results/g7/inverse_target_{tag}.npy"))
        S_u = model_S(u_sd, M.corr_matrix(), M.LAM_PD4, AGES[band])
        S_emp = m3.yearly_rating_cov("PD9U", *(0, 27) if band == "<=27" else (28, 50)).to_numpy()
        print(f"\n[{band}] analytic PD9U sd vs measured:",
              dict(zip(RK, np.sqrt(np.diag(S_u)).round(2))), "\n measured:", dict(zip(RK, np.sqrt(np.diag(S_emp)).round(2))))
        base = J @ S_u @ J.T + other
        sd_u = np.sqrt(np.diag(S_u))
        pd9 = model_S(base_sd, M.corr_matrix(), M.LAM_PD4, AGES[band])
        _, e9 = evaluate(J, pd9, other, target, base)
        _, eu = evaluate(J, S_u, other, target, base)
        print(" PD9U vs target:", eu["vs_target"], "\n PD9  vs PD9U  :", e9["vs_pd9u"])
        print(" PD9U corr:", eu["corr"])
        vt = np.sqrt(np.diag(target))
        vb = np.sqrt(np.diag(base))

        def f(x):
            mult = dict(zip(FREE, np.exp(x[:8])))
            a, b, c = np.tanh(x[8:11]) * .8
            sd, R = candidate(mult, a, b, c, base_sd)
            S = model_S(sd, R, M.LAM_PD4, AGES[band])
            C, _ = evaluate(J, S, other, target, base)
            v = np.sqrt(np.clip(np.diag(C), 1e-9, None))
            r = v / vt
            pen = 0.0
            i = CH.index
            pen += max(0, np.log(.95 / r[i("plays36")])) ** 2
            pen += max(0, np.log(vb[i("bpm")] / v[i("bpm")])) ** 2
            for ch in ("ast36", "tov36"):
                cap = max(1.05, vb[i(ch)] / vt[i(ch)])
                pen += max(0, np.log(r[i(ch)] / cap)) ** 2
            pen += max(0, np.log(.9 / r[i("ft_pct")])) ** 2 + max(0, np.log(r[i("ft_pct")] / 1.1)) ** 2
            for ch in CH:  # stay inside the envelope spanned by PD9U and the real target
                lo, hi = .95 * min(vb[i(ch)], vt[i(ch)]), 1.05 * max(vb[i(ch)], vt[i(ch)])
                pen += max(0, np.log(lo / v[i(ch)])) ** 2 + max(0, np.log(v[i(ch)] / hi)) ** 2
            Rc, Rt = corr(C), corr(target)
            cp = sum((Rc[i(x), i(y)] - Rt[i(x), i(y)]) ** 2 for x, y in [("ast36", "tov36"), ("fta36", "tov36"), ("ast36", "fta36")])
            churn = np.mean([(np.sqrt(S[RK.index(k), RK.index(k)]) / sd_u[RK.index(k)]) ** 2 for k in FREE])
            pen += sum(max(0, abs(t) - np.log(1.6)) ** 2 for t in x[:8])
            return 50 * pen + 1.0 * cp + churn

        best = None
        rng = np.random.default_rng(5)
        for _ in range(10):
            x0 = np.concatenate([rng.normal(0, .15, 8), rng.normal(0, .5, 3)])
            r = minimize(f, x0, method="Nelder-Mead", options={"maxiter": 8000, "xatol": 1e-4, "fatol": 1e-6})
            r = minimize(f, r.x, method="L-BFGS-B")
            if best is None or r.fun < best.fun:
                best = r
        mult = dict(zip(FREE, np.exp(best.x[:8]).round(3)))
        a, b, c = (np.tanh(best.x[8:11]) * .8).round(3)
        sd, R = candidate(mult, a, b, c, base_sd)
        S = model_S(sd, R, M.LAM_PD4, AGES[band])
        _, e = evaluate(J, S, other, target, base)
        churn = {k: round(float(np.sqrt(S[RK.index(k), RK.index(k)]) / sd_u[RK.index(k)]), 3) for k in FREE}
        print(f" fit: multipliers on PD9 {mult}; playmaking a={a} b={b}; creator c={c}")
        print(" yearly sd / PD9U:", churn)
        print(" vs target:", e["vs_target"])
        print(" corr:", e["corr"])
        results[band] = {"mult_on_pd9": {k: float(v) for k, v in mult.items()}, "a": float(a), "b": float(b), "c": float(c),
                         "sd_over_pd9u": churn, "vs_target": {k: float(v) for k, v in e["vs_target"].items()}}
    json.dump(results, open(os.path.join(ROOT, "results/g7/block_screen.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
