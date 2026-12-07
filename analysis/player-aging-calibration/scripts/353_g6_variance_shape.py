"""Growth round 6, study 53: shape of the lasting variance of young development in the full real NBA record.

Same-player dz_h = z_{t+h} - z_t (z within season among regulars, >= 1000 min scaled), anchor age 19-23,
seasons 1990-2025, h = 1..8.  Var(dz_h) = 2 tau^2 + s_w^2 h + s_b^2 h^2 (+ survivorship):
  s_w^2 = annual random-walk increments (no memory), s_b^2 = persistent individual rates (a 'talent slope').
Fit by least squares over h with player-cluster bootstrap SE; also the same for the sim arms (same anchor rule,
all players of all cells) - in PD8 the truth is s_b = 0, so the sim fit shows the bias of the method under
survivorship and minutes selection.
Output: results/g6/variance_shape.csv
"""
import os
import numpy as np
import pandas as pd
import importlib.util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("c", os.path.join(ROOT, "scripts/352_g6_paired_components.py"))
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
CH = ["bpm", "use36", "ts", "fta36", "pts36", "blk36", "ft_pct", "tpa36"]
H = range(1, 9)
rng = np.random.default_rng(5)


def pairs(d, key):
    a = d[d.reg].set_index([key, "season"])
    out = []
    for h in H:
        b = a[["z_" + x for x in CH]].copy()
        b.index = pd.MultiIndex.from_arrays([b.index.get_level_values(0), b.index.get_level_values(1) - h])
        j = a[["age"] + ["z_" + x for x in CH]].join(b, rsuffix="_h", how="inner")
        j = j[j.age.between(19, 23)]
        D = pd.DataFrame({x: j[f"z_{x}_h"] - j[f"z_{x}"] for x in CH})
        D["h"], D["key"] = h, j.index.get_level_values(0)
        out.append(D)
    return pd.concat(out)


def fit(P):
    v = P.groupby("h")[CH].var()
    X = np.column_stack([np.ones(len(v)), v.index, np.array(v.index) ** 2])
    co = np.linalg.lstsq(X, v.to_numpy(), rcond=None)[0]
    return pd.DataFrame(co, index=["2tau2", "s_w2", "s_b2"], columns=CH)


def main():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1990].copy(); r["gscale"] = (r.team_games / 82).clip(0.5, 1).fillna(1)
    r = c.zs(c.rates(r), ["season"])
    W = {"real": pairs(r, "slug")}
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    s["gscale"] = 1.0
    s = c.rates(s)
    s["key"] = s.run + s.arm + s.start.astype(str) + s.seed.astype(str) + "/" + s.pid.astype(str)
    s["season2"] = s.season
    for arm in sorted(s.arm.unique()):
        x = s[s.arm == arm].copy()
        x["season"] = x.season + x.start * 0 + (x.seed % 1000) * 100  # separate cells
        x = c.zs(x, ["season"])
        W[arm] = pairs(x, "key")
    rows = []
    for w, P in W.items():
        f = fit(P)
        keys = P.key.unique()
        bs = [fit(P[P.key.isin(rng.choice(keys, len(keys), replace=True))]) for _ in range(60)]
        se = pd.concat(bs).groupby(level=0).std()
        for comp in f.index:
            for ch in CH:
                rows.append({"world": w, "comp": comp, "ch": ch, "est": f.loc[comp, ch], "se": se.loc[comp, ch]})
        print(w, "n pairs h=1..8:", P.groupby("h").size().to_dict())
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/variance_shape.csv"), index=False)
    T["v"] = T.est.round(3).astype(str) + "±" + T.se.round(3).astype(str)
    pd.set_option("display.width", 250)
    print(T.pivot_table(index=["comp", "world"], columns="ch", values="v", aggfunc="first")[CH].to_string())


if __name__ == "__main__":
    main()
