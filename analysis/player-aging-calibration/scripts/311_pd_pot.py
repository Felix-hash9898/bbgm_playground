"""PD restart: POT under each development rule, offline. BBGM's POT = 75th percentile over 20 simulated careers of
the max OVR reached before 30 (develop.ts monteCarloPot), so it follows the growth rule. For each starting player:
POT computed as the game does, and the realised max OVR before 30 in an independent replay of the same rule.
Populations as study 6 (OLD-generated rookies; real-start young players). Output: results/pd_restart/pot.csv
"""
import importlib
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pd_model as M  # noqa: E402

cf = importlib.import_module("305_pd_counterfactual")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def maxovr(model, R, h, a, rng):
    best = M.ovr(h, R)
    R, h = R.copy(), h.copy()
    for y in range(1, 12):
        R, h = model.step(R, h, a + y, rng)
        o = M.ovr(h, R)
        best = np.where(a + y < 30, np.maximum(best, o), best)
    return best


def main():
    P = cf.pops()
    rows = []
    for pn, (R0, h0, a0, _) in P.items():
        m = a0 <= 22
        R0, h0, a0 = R0[m], h0[m], a0[m]
        o0 = M.ovr(h0, R0)
        for model in [M.OLD(), M.PD1(), M.PD1b()]:
            rng = np.random.default_rng(29)
            n = len(a0)
            sims = maxovr(model, np.repeat(R0, 20, 0), np.repeat(h0, 20), np.repeat(a0, 20), rng).reshape(n, 20)
            pot = np.sort(sims, 1)[:, 15]
            real = maxovr(model, R0, h0, a0, rng)
            gain = pot - o0
            rows.append({"pop": pn, "model": model.name, "n": n, "ovr0": o0.mean(), "pot_mean": pot.mean(),
                         "pot_sd": pot.std(), "pot_minus_ovr": gain.mean(), "realised_max": real.mean(),
                         "pot_minus_realised": (pot - real).mean(), "sd_realised_given_pot": (real - pot).std(),
                         "corr_pot_realised": np.corrcoef(pot, real)[0, 1],
                         "share_realised_ge_pot": (real >= pot).mean(),
                         "pot_p90": np.percentile(pot, 90), "realised_p90": np.percentile(real, 90)})
    D = pd.DataFrame(rows)
    D.to_csv(os.path.join(ROOT, "results/pd_restart/pot.csv"), index=False)
    print(D.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
