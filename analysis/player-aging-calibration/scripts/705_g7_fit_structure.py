"""Growth round 7, study 5: the least individual rating churn that keeps real development in the box score.

Uses study 703: the GameSim response J (channel change per rating point), PD9U's yearly rating-change covariance S,
the non-rating permanent part C_other, and the real permanent channel covariance rescaled to sim units (target).
Free parameters for the skill ratings ins dnk fg tp ft oiq drb pss: one yearly sd each and a two-factor
correlation structure R = L L' + diag(1 - rowsum L^2). Other ratings keep PD9U's covariance; their covariance with
the free ratings is rescaled with the free sds. Loss:
  - every offensive channel's permanent variance stays at least 95% of PD9U's (validated in league-relative units,
    study 701) and at most 5% above max(PD9U, target): development dispersion is preserved, not inflated;
  - permanent correlations of the offensive channels move toward the real ones (study 702);
  - churn: mean of sd_k^2 / sd_PD9U,k^2 (parsimony: the least unobservable movement that explains the box score).
Also reports what fixed structures give (PD9U, PD9U with lower sds only, hand-built blocks).
Output: results/g7/fit_structure.json
"""
import json
import os
import importlib.util
import numpy as np
import pandas as pd
from scipy.optimize import minimize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("m703", os.path.join(ROOT, "scripts/703_g7_inverse_rating_covariance.py"))
m3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m3)
RK, CH = m3.RK, m3.CH
FREE = ["ins", "dnk", "fg", "tp", "ft", "oiq", "drb", "pss"]
OFF = ["rim36", "mid36", "three36", "fta36", "ast36", "tov36", "ft_pct"]
fi = [RK.index(k) for k in FREE]
oi = [CH.index(c) for c in OFF]
W_CORR, W_CHURN = 4.0, 1.0


def corr(C):
    s = np.sqrt(np.clip(np.diag(C), 1e-12, None))
    return C / np.outer(s, s)


def build_S(S0, sd, R):
    S = S0.copy()
    sd0 = np.sqrt(np.diag(S0))[fi]
    k = np.ones(len(RK))
    k[fi] = sd / sd0
    S = S * np.outer(k, k)  # rescale covariances of free ratings with everything else
    S[np.ix_(fi, fi)] = np.outer(sd, sd) * R
    return S


def unpack(x):
    sd = np.exp(x[:len(FREE)])
    L = np.tanh(x[len(FREE):]).reshape(len(FREE), 2) * .97
    norm = np.sqrt((L ** 2).sum(1, keepdims=True))
    L = np.where(norm > .97, L / norm * .97, L)
    R = L @ L.T
    np.fill_diagonal(R, 1.0)
    return sd, R, L


def predict(J, S, other):
    return J @ S @ J.T + other


def loss_parts(C, base, target):
    v, vb, vt = np.diag(C)[oi], np.diag(base)[oi], np.diag(target)[oi]
    lo = np.maximum(0, np.log(.95 * vb / v)) ** 2
    hi = np.maximum(0, np.log(v / (1.05 * np.maximum(vb, vt)))) ** 2
    Rc, Rt = corr(C)[np.ix_(oi, oi)], corr(target)[np.ix_(oi, oi)]
    iu = np.triu_indices(len(oi), 1)
    return (lo + hi).sum() * 25, ((Rc - Rt)[iu] ** 2).sum()


def fit(J, S0, other, target):
    base = predict(J, S0, other)
    sd0 = np.sqrt(np.diag(S0))[fi]

    def f(x):
        sd, R, _ = unpack(x)
        C = predict(J, build_S(S0, sd, R), other)
        v, c = loss_parts(C, base, target)
        return v + W_CORR * c + W_CHURN * np.mean(sd ** 2 / sd0 ** 2)

    best = None
    rng = np.random.default_rng(3)
    for start in range(12):
        x0 = np.concatenate([np.log(sd0 * rng.uniform(.6, 1.0, len(FREE))), rng.normal(0, .4, 2 * len(FREE))])
        r = minimize(f, x0, method="L-BFGS-B", options={"maxiter": 3000})
        if best is None or r.fun < best.fun:
            best = r
    return best, base


def report(tag, J, S, other, target, base):
    C = predict(J, S, other)
    sdC = np.sqrt(np.clip(np.diag(C), 0, None))
    print(f"  {tag}: channel sd / PD9U:", dict(zip(OFF, (sdC / np.sqrt(np.diag(base)))[oi].round(2))))
    Rc, Rt = corr(C), corr(target)
    pairs = [("ast36", "tov36"), ("fta36", "tov36"), ("rim36", "fta36"), ("mid36", "three36"), ("ft_pct", "three36"),
             ("ft_pct", "mid36"), ("rim36", "mid36"), ("rim36", "three36"), ("ast36", "fta36")]
    print("    corr (pred / real):", {f"{a}~{b}": (round(Rc[CH.index(a), CH.index(b)], 2), round(Rt[CH.index(a), CH.index(b)], 2)) for a, b in pairs})


def main():
    P = pd.read_pickle(os.path.join(ROOT, "results/g7/inverse_J.pkl"))
    J = P["J"].to_numpy()
    out = {}
    for band, lo, hi in m3.BANDS:
        tag = band.replace("<=", "le").replace("+", "p")
        other = np.load(os.path.join(ROOT, f"results/g7/inverse_other_{tag}.npy"))
        target = np.load(os.path.join(ROOT, f"results/g7/inverse_target_{tag}.npy"))
        S0 = m3.yearly_rating_cov("PD9U", lo, hi).to_numpy()
        best, base = fit(J, S0, other, target)
        sd, R, L = unpack(best.x)
        S = build_S(S0, sd, R)
        print(f"\n[{band}] loss {best.fun:.3f}")
        sd0 = np.sqrt(np.diag(S0))[fi]
        print("  yearly sd PD9U :", dict(zip(FREE, sd0.round(2))))
        print("  yearly sd fit  :", dict(zip(FREE, sd.round(2))))
        print("  factor loadings:", {k: L[i].round(2).tolist() for i, k in enumerate(FREE)})
        print(pd.DataFrame(R, index=FREE, columns=FREE).round(2).to_string())
        report("PD9U", J, S0, other, target, base)
        report("fit ", J, S, other, target, base)
        out[band] = {"sd_pd9u": dict(zip(FREE, sd0.round(3).tolist())), "sd_fit": dict(zip(FREE, sd.round(3).tolist())),
                     "R_fit": pd.DataFrame(R, index=FREE, columns=FREE).round(3).to_dict(), "loss": float(best.fun)}
    json.dump(out, open(os.path.join(ROOT, "results/g7/fit_structure.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
