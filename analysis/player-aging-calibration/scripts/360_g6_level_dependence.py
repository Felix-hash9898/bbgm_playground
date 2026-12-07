"""Growth round 6, study 60: does current ability change the speed of development? (level dependence, task 1)

Young (age 19-23 at t): lasting change dz = z_{t+h} - z_t (h = 2, 3) regressed on z_{t-1} (prior season, regular),
so the season-t noise in z_t (which sits in dz with a minus sign) is not correlated with the regressor.
Positive slope = good young players improve faster (skill begets skill); negative = catch-up / regression of true
ability; PD8 has no level dependence (kappa = 0), so its slope is the design's own bias (selection, ceilings).
Channels: bpm, use36, ast36, ts, ft_pct.  Bootstrap over players.
Output: results/g6/level_dependence.csv
"""
import importlib.util, os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("c", os.path.join(ROOT, "scripts/352_g6_paired_components.py"))
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
CH = ["bpm", "use36", "ast36", "ts", "ft_pct"]
rng = np.random.default_rng(4)


def units(d, key, h):
    a = d[d.reg].set_index([key, "season"])[["age"] + ["z_" + x for x in CH]]
    p = a.copy(); p.index = pd.MultiIndex.from_arrays([p.index.get_level_values(0), p.index.get_level_values(1) + 1])
    f = a.copy(); f.index = pd.MultiIndex.from_arrays([f.index.get_level_values(0), f.index.get_level_values(1) - h])
    j = a.join(p, rsuffix="_p", how="inner").join(f, rsuffix="_f", how="inner")
    j = j[j.age.between(19, 23)]
    D = pd.DataFrame({"key": j.index.get_level_values(0), "age": j.age.to_numpy()})
    for x in CH:
        D["dz_" + x] = (j["z_" + x + "_f"] - j["z_" + x]).to_numpy()
        D["zp_" + x] = j["z_" + x + "_p"].to_numpy()
    return D


def slope(D, x):
    q = D.dropna(subset=["dz_" + x, "zp_" + x])
    X = np.column_stack([np.ones(len(q)), q.age, q["zp_" + x]])
    return np.linalg.lstsq(X, q["dz_" + x], rcond=None)[0][2]


def main():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1990].copy(); r["gscale"] = (r.team_games / 82).clip(.5, 1).fillna(1)
    r = c.zs(c.rates(r), ["season"])
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet")); s["gscale"] = 1.0; s = c.rates(s)
    s["key"] = s.start.astype(str) + "_" + s.seed.astype(str) + "_" + s.pid.astype(str)
    W = {"real": (r, "slug")}
    for arm in sorted(s.arm.unique()):
        x = s[s.arm == arm].copy(); x["season"] = x.season + (x.seed % 1000) * 100
        W[arm] = (c.zs(x, ["season"]), "key")
    rows = []
    for h in [2, 3]:
        for w, (d, key) in W.items():
            D = units(d, key, h)
            keys = D.key.unique()
            for x in CH:
                est = slope(D, x)
                bs = [slope(D[D.key.isin(rng.choice(keys, len(keys)))], x) for _ in range(60)]
                rows.append({"h": h, "world": w, "ch": x, "slope": est, "se": np.std(bs), "n": len(D)})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/level_dependence.csv"), index=False)
    T["v"] = T.slope.round(3).astype(str) + "±" + T.se.round(3).astype(str)
    print(T.pivot_table(index=["h", "ch"], columns="world", values="v", aggfunc="first").to_string())


if __name__ == "__main__":
    main()
