"""Growth round 6, study 71: does a young player's skill profile set the direction of his development?

Pairs as study 53 (anchor age 19-23, regular at both ends, z within world-season), horizon h = 3.  For each outcome
channel c, regress dz_c (3-year lasting change) on the anchor-season profile z (all channels at t) jointly.
 own slope: regression to the mean (negative, partly noise) or specialisation (less negative / positive);
 cross slopes: profile-driven direction (e.g. passers becoming scorers, shooters adding volume).
Real vs sim with the same estimator (noise enters both through tau; the sim's growth has no profile term, so its
cross slopes show what GameSim and the shared noise produce on their own).  Player-cluster bootstrap SE.
Output: results/g6/profile_direction.csv
"""
import importlib.util, os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("c", os.path.join(ROOT, "scripts/352_g6_paired_components.py"))
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
X = ["pts36", "ast36", "trb36", "tpa36", "fta36", "stl36", "blk36", "ts", "tovr"]
H = 3
rng = np.random.default_rng(71)


def pairs(d, key):
    a = d[d.reg].set_index([key, "season"])
    b = a[["z_" + x for x in X]].copy()
    b.index = pd.MultiIndex.from_arrays([b.index.get_level_values(0), b.index.get_level_values(1) - H])
    j = a[["age"] + ["z_" + x for x in X]].join(b, rsuffix="_h", how="inner")
    j = j[j.age.between(19, 23)].dropna()
    j["key"] = j.index.get_level_values(0)
    return j.reset_index(drop=True)


def fit(j):
    Z = np.column_stack([np.ones(len(j))] + [j["z_" + x] for x in X])
    out = {}
    for y in X:
        dy = (j[f"z_{y}_h"] - j[f"z_{y}"]).to_numpy()
        b = np.linalg.lstsq(Z, dy, rcond=None)[0][1:]
        for x, v in zip(X, b):
            out[(y, x)] = v
    return pd.Series(out)


def main():
    old = c.CH
    c.CH = sorted(set(old) | set(X))
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1990].copy(); r["gscale"] = (r.team_games / 82).clip(.5, 1).fillna(1)
    W = {"real": pairs(c.zs(c.rates(r), ["season"]), "slug")}
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet")); s["gscale"] = 1.0; s = c.rates(s)
    s["key"] = s.arm + s.start.astype(str) + s.seed.astype(str) + "/" + s.pid.astype(str)
    for g, arms in {"OLD": ["OLD"], "PD8": ["PD8", "PD9A", "PD9R"], "PD9": ["PD9", "PD9C"]}.items():
        parts = []
        for arm in arms:
            x = s[s.arm == arm].copy(); x["season"] = x.season + (x.seed % 1000) * 100
            parts.append(pairs(c.zs(x, ["season"]), "key"))
        W[g] = pd.concat(parts, ignore_index=True)
    rows = []
    for w, j in W.items():
        est = fit(j)
        keys = j.key.unique()
        bs = []
        for _ in range(60):
            kk = rng.choice(keys, len(keys), replace=True)
            cnt = pd.Series(kk).value_counts()
            B = j[j.key.isin(cnt.index)]
            bs.append(fit(B.loc[B.index.repeat(B.key.map(cnt))]))
        se = pd.concat(bs, axis=1).std(axis=1)
        for (y, x), v in est.items():
            rows.append({"world": w, "outcome": y, "profile": x, "b": v, "se": se[(y, x)], "n": len(j)})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/profile_direction.csv"), index=False)
    pd.set_option("display.width", 250)
    own = T[T.outcome == T.profile].pivot(index="outcome", columns="world", values="b").round(3)
    print("own slope (dz_c on z_c, joint model)"); print(own.to_string())
    cr = T[(T.outcome != T.profile)]
    R = cr[cr.world == "real"].set_index(["outcome", "profile"])
    big = R[(R.b.abs() > 2.5 * R.se) & (R.b.abs() > .05)].index
    print("real cross slopes > 2.5 SE and > .05, with sims")
    print(cr.set_index(["outcome", "profile"]).loc[big].reset_index().pivot_table(index=["outcome", "profile"], columns="world", values="b").round(3).to_string())
    # summary distance of cross-slope matrix to real
    for w in ["OLD", "PD8", "PD9"]:
        a = cr[cr.world == w].set_index(["outcome", "profile"]).b
        b = cr[cr.world == "real"].set_index(["outcome", "profile"]).b
        print(w, "RMS cross-slope diff vs real", round(float(np.sqrt(((a - b) ** 2).mean())), 4),
              "| RMS real", round(float(np.sqrt((b ** 2).mean())), 4))


if __name__ == "__main__":
    main()
