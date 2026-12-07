"""Growth round 7, study 8: linear box-score screen of the G7 candidates (study 703's GameSim response J and
non-rating part; real target in league-relative units). Permanent per-year channel sd vs the real target and vs
PD9U, and the creation-load correlations, for the young (<=27) and veteran (28+) bands.
Output: results/g7/channel_screen.csv
"""
import os
import sys
import importlib.util
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import pd_model as M  # noqa: E402
import pd_g7 as G  # noqa: E402
spec = importlib.util.spec_from_file_location("m706", os.path.join(ROOT, "scripts/706_g7_block_screen.py"))
m6 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m6)
CH = m6.CH


def S_of(model, ages):
    S = np.zeros((15, 15))
    R14 = model.L @ model.L.T
    for a in ages:
        s = np.array([np.interp(a, model.knots, model.sd[k]) for k in M.KEYS])
        lam = float(np.interp(a, model.knots, model.lam))
        R = (1 - lam ** 2) * R14 + lam ** 2
        np.fill_diagonal(R, 1.0)
        S[1:, 1:] += (np.outer(s, s) * R + np.eye(14) / 12) / len(ages)
    return S


def main():
    J = pd.read_pickle(os.path.join(ROOT, "results/g7/inverse_J.pkl"))["J"].to_numpy()
    rows = []
    for band, ages in m6.AGES.items():
        tag = band.replace("<=", "le").replace("+", "p")
        other = np.load(os.path.join(ROOT, f"results/g7/inverse_other_{tag}.npy"))
        target = np.load(os.path.join(ROOT, f"results/g7/inverse_target_{tag}.npy"))
        base = J @ S_of(G.PD9U_y(), ages) @ J.T + other
        for name, mk in G.CANDIDATES.items():
            C, e = m6.evaluate(J, S_of(mk(), ages), other, target, base)
            rows.append({"band": band, "model": name, **{f"t_{k}": v for k, v in e["vs_target"].items()},
                         **{f"c_{k}": v[0] for k, v in e["corr"].items()}})
            if name == "PD9Uy":
                rows.append({"band": band, "model": "REAL", **{f"c_{k}": v[1] for k, v in e["corr"].items()}})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g7/channel_screen.csv"), index=False)
    pd.set_option("display.width", 250)
    print(T.set_index(["band", "model"]).T.round(2).to_string())


if __name__ == "__main__":
    main()
