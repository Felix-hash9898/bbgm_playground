"""PD study 33: why does top-player supply fall relative to the Playground (OLD)?  Pure-development decomposition.
Population: OLD's own generated rookies (first season, age <= 22) - the same entry ratings for every rule.
No GameSim / exits / injuries: differences are the development rule only.  10 seasons per player, 3 replays.
Rules: OLD (bbgm port), PD1, PD1k0, PD3m, PD3m-k0, and hybrids that take ONE ingredient of OLD into PD1:
  +OLDmean  PD1 with OLD's measured mean change per rating by age band (run_PDV score_development, OLD)
  +OLDsd    PD1 with OLD's measured sd per rating by age band (PD1 correlations)
  +OLDcorr  PD1 with OLD-like within-player correlation (yearly common shock, lambda .93 -> rating corr ~.87)
  +OLDsd+corr
Readouts: peak OVR over the 10 seasons (p50 / p90 / p99, share >= 65 / >= 70) and OVR at 25-27.
Output: results/pd_restart/star_decomp.csv
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pd_model as M  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def old_tables():
    d = pd.read_csv(os.path.join(ROOT, "results/pd_restart/run_PDV/score_development.csv"))
    d = d[d.arm == "OLD"].set_index("band")
    band_of_knot = {19: "<=23", 23: "<=23", 24: "24-27", 27: "24-27", 28: "28-31", 31: "28-31", 32: "32+", 34: "32+",
                    36: "32+", 40: "32+"}
    mean = {k: [float(d.loc[band_of_knot[a], f"mean_{k}"]) for a in M.AGEK] for k in M.KEYS}
    sd = {k: [float(d.loc[band_of_knot[a], f"sd_{k}"]) for a in M.AGEK] for k in M.KEYS}
    return mean, sd


def pops():
    import importlib.util
    s = importlib.util.spec_from_file_location("cf", os.path.join(ROOT, "scripts/305_pd_counterfactual.py"))
    C = importlib.util.module_from_spec(s)
    s.loader.exec_module(C)
    return C.pops()


def main():
    P = pops()
    R0, h0, a0, _ = P["gen"]
    om, osd = old_tables()
    lam_old = [.93] * 10
    rules = [M.OLD(), M.PD1(), M.PD1(kappa=0, name="PD1k0"), M.PD3m(),
             M.PD1(mean=M.MEAN_PD3, sd=M.SD, name="PD3m-k0", lam=M.LAM_PD2, kappa=0),
             M.PD4(), M.PD1(mean=om, name="+OLDmean"), M.PD1(sd=osd, name="+OLDsd"), M.PD1(lam=lam_old, name="+OLDcorr"),
             M.PD1(sd=osd, lam=lam_old, name="+OLDsd+corr"), M.PD1(mean=om, sd=osd, lam=lam_old, name="+OLDall")]
    rows = []
    for m in rules:
        peaks, mid = [], []
        for rep in range(3):
            path, hp = M.run(m, R0, h0, a0, 10, seed=11 + rep)
            O = np.stack([M.ovr(hp[y], path[y]) for y in range(11)])
            peaks.append(O.max(0))
            ages = a0[None, :] + np.arange(11)[:, None]
            mid.append(O[(ages >= 25) & (ages <= 27)])
        pk = np.concatenate(peaks)
        md = np.concatenate(mid)
        rows.append({"rule": m.name, "peak_p50": np.median(pk), "peak_p90": np.percentile(pk, 90), "peak_p99": np.percentile(pk, 99),
                     "share_peak65": (pk >= 65).mean(), "share_peak70": (pk >= 70).mean(), "ovr25_27_mean": md.mean(),
                     "ovr25_27_sd": md.std(), "ovr25_27_p90": np.percentile(md, 90)})
        print(m.name, flush=True)
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/pd_restart/star_decomp.csv"), index=False)
    pd.set_option("display.width", 200)
    print(f"entry: n={len(a0)}, age mean {a0.mean():.1f}, OVR mean {M.ovr(h0, R0).mean():.1f} p90 {np.percentile(M.ovr(h0, R0), 90):.1f}")
    print(T.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
