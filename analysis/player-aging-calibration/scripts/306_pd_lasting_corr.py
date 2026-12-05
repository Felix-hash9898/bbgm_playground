"""PD restart, study 7: correlations of lasting (multi-year-slope) changes between ability measures, by age group.
Same horizon method as studies 1-4: noise-corrected (binomial) variances; cross-covariances of independent samples are
true covariances; lasting = slope in h of the (co)variance of h-year changes, h = 1..6.  NBA 1998-2025, >= 800 min.
Measures: FT%, 3P%, STL%, AST%, TOV% (lower = better), BPM, usage, minutes per game.
Output: results/pd_restart/lasting_corr_<band>.csv, lasting_sd.csv
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results/pd_restart")
S = ["ft", "3p", "stl", "ast", "tov", "bpm", "usg", "mpg"]


def prep():
    d = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    d = d[(d.season >= 1998) & (d["min"] >= 800)].copy()

    def rate(n, den, lo):
        den = den.where(den >= lo)
        p = n / den
        return p, p * (1 - p) / den
    d["ft_p"], d["ft_nv"] = rate(d.ft, d.fta, 60)
    d["3p_p"], d["3p_nv"] = rate(d.tp, d.tpa, 80)
    d["stl_p"], d["stl_nv"] = rate(d.stl, d.stl / (d.stlp / 100), 30)
    d["ast_p"], d["ast_nv"] = rate(d.ast, d.ast / (d.astp / 100), 30)
    d["tov_p"], d["tov_nv"] = rate(d.tov, d.fga + .44 * d.fta + d.tov, 30)
    for k, c in [("bpm", "bpm"), ("usg", "usgp"), ("mpg", "mpg")]:
        d[k + "_p"], d[k + "_nv"] = d[c], 0.0
    return d


def lasting(d, lo, hi):
    a = d.set_index(["slug", "season"])
    cov = {}
    for h in range(1, 7):
        b = d.assign(season=d.season - h).set_index(["slug", "season"])
        j = a.join(b, rsuffix="2", how="inner").reset_index()
        j = j[j.age.between(lo, hi)]
        for i, x in enumerate(S):
            for y in S[i:]:
                m = j[[x + "_p", x + "_p2", y + "_p", y + "_p2"]].notna().all(1)
                dx, dy = (j[x + "_p2"] - j[x + "_p"])[m], (j[y + "_p2"] - j[y + "_p"])[m]
                c = np.cov(dx, dy)[0, 1]
                if x == y:
                    c -= (j[x + "_nv"] + j[x + "_nv2"])[m].mean()
                cov.setdefault((x, y), []).append((h, m.sum(), c))
    sl = {}
    for k, v in cov.items():
        v = np.array(v)
        A = np.c_[np.ones(len(v)), v[:, 0]]
        sl[k] = np.linalg.lstsq(A * np.sqrt(v[:, 1])[:, None], v[:, 2] * np.sqrt(v[:, 1]), rcond=None)[0]
    C = pd.DataFrame(index=S, columns=S, dtype=float)
    for (x, y), (_, b) in sl.items():
        bx, by = sl[(x, x)][1], sl[(y, y)][1]
        C.loc[x, y] = C.loc[y, x] = b / np.sqrt(bx * by) if bx > 0 and by > 0 else np.nan
    sd = {x: np.sqrt(max(sl[(x, x)][1], 0)) for x in S}
    return C, sd


def main():
    d = prep()
    sds = []
    for lo, hi, nm in [(19, 24, "le24"), (25, 29, "25-29"), (30, 40, "30plus")]:
        C, sd = lasting(d, lo, hi)
        C.to_csv(os.path.join(OUT, f"lasting_corr_{nm}.csv"))
        sds.append({"band": nm, **sd})
        sk = ["ft", "3p", "stl", "ast", "tov"]
        sign = pd.Series({"ft": 1, "3p": 1, "stl": 1, "ast": 1, "tov": -1})
        Cs = C.loc[sk, sk].mul(sign, axis=0).mul(sign, axis=1)
        off = Cs.values[np.triu_indices(5, 1)]
        print(f"== {nm}: mean pairwise skill lasting corr (tov sign-flipped) {np.nanmean(off):.3f}; "
              f"skill-bpm {np.nanmean([C.loc[k, 'bpm'] * sign[k] for k in sk]):.3f}")
        print(C.round(2).to_string())
    pd.DataFrame(sds).to_csv(os.path.join(OUT, "lasting_sd.csv"), index=False)


if __name__ == "__main__":
    main()
