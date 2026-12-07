"""Growth round 6, study 76: where does PD9U's extra young 3PA-volume dispersion come from?
3PA/36 = usage/36 x (3PA per usage).  For same-player 3-year changes (anchor 19-23, regular both ends, z within
world-season): corr(dz_use36, dz_tpar) (shot mix response to usage growth) and the share of Var(dz_tpa36) carried
by the usage term, real vs sim.  If real usage growth comes with a falling 3PA share (drives) but the sim's comes
with a flat or rising share, the extra 3PA volume is GameSim shot selection, not a growth defect.
Output: results/g6/tpa_mapping.csv
"""
import importlib.util, os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("c", os.path.join(ROOT, "scripts/352_g6_paired_components.py"))
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
X = ["use36", "tpar", "tpa36"]
rng = np.random.default_rng(76)


def rates(d):
    d = c.rates(d); d["tpar"] = d.tpa / d.fga.clip(lower=1); return d


def pairs(d, key, H=3):
    a = d[d.reg].set_index([key, "season"])
    b = a[["z_" + x for x in X]].copy()
    b.index = pd.MultiIndex.from_arrays([b.index.get_level_values(0), b.index.get_level_values(1) - H])
    j = a[["age"] + ["z_" + x for x in X]].join(b, rsuffix="_h", how="inner")
    j = j[j.age.between(19, 23)]
    D = pd.DataFrame({x: j[f"z_{x}_h"] - j[f"z_{x}"] for x in X}).dropna()
    D["key"] = j.index.get_level_values(0)[:len(D)] if len(D) == len(j) else D.index
    return D


def stats(D):
    b = np.polyfit(D.use36, D.tpa36, 1)[0]
    return {"corr_use_tpar": D.use36.corr(D.tpar), "corr_use_tpa": D.use36.corr(D.tpa36),
            "slope_tpa_on_use": b, "var_tpa": D.tpa36.var(), "var_use": D.use36.var()}


def main():
    c.CH = sorted(set(c.CH) | set(X))
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1990].copy(); r["gscale"] = (r.team_games / 82).clip(.5, 1).fillna(1)
    W = {"real": pairs(c.zs(rates(r), ["season"]), "slug")}
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet")); s["gscale"] = 1.0; s = rates(s)
    s["key"] = s.arm + s.start.astype(str) + s.seed.astype(str) + "/" + s.pid.astype(str)
    for arm in ["PD8", "PD9", "PD9U"]:
        parts = []
        for (st, sd), x in s[s.arm == arm].groupby(["start", "seed"]):
            parts.append(pairs(c.zs(x.copy(), ["season"]), "key"))
        W[arm] = pd.concat(parts, ignore_index=True)
    rows = []
    for w, D in W.items():
        st = stats(D)
        bs = [stats(D.sample(len(D), replace=True, random_state=i)) for i in range(100)]
        rows.append({"world": w, "n": len(D), **st, **{k + "_se": np.std([b[k] for b in bs]) for k in st}})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/tpa_mapping.csv"), index=False)
    print(T[["world", "n", "corr_use_tpar", "corr_use_tpar_se", "slope_tpa_on_use", "slope_tpa_on_use_se", "var_tpa", "var_use"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
