"""Growth round 6, study 66: how much of the young lasting BPM gap (real vs sim) rides on usage / free-throw rate?

BPM credits volume (points, usage) and usage is largely role (study 54).  Same pairs as study 53 (anchor 19-23,
h = 1..8, z within world-season).  Within each world and horizon, residualise dz_bpm on dz_use36 and dz_fta36 (OLS,
world-specific slopes) and fit the lasting increment s_w2 of the residual.  If the real residual increment is close
to the sim's, the remaining BPM gap is carried by the role channels (usage, foul drawing), not by efficiency-side
ability.  Arms with the same young rule are pooled: young-PD8 = PD8, PD9A, PD9R; young-C = PD9, PD9C.
Output: results/g6/bpm_given_usage.csv
"""
import importlib.util, os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("v", os.path.join(ROOT, "scripts/353_g6_variance_shape.py"))
v = importlib.util.module_from_spec(spec); spec.loader.exec_module(v)
c = v.c
rng = np.random.default_rng(66)


def resid_fit(P):
    out = {}
    vv_raw, vv_res = [], []
    for h, x in P.groupby("h"):
        x = x.dropna(subset=["bpm", "use36", "fta36"])
        X = np.column_stack([np.ones(len(x)), x.use36, x.fta36])
        b = np.linalg.lstsq(X, x.bpm.to_numpy(), rcond=None)[0]
        e = x.bpm.to_numpy() - X @ b
        vv_raw.append((h, x.bpm.var())); vv_res.append((h, e.var()))
    def sw(vv):
        hh = np.array([a for a, _ in vv]); yy = np.array([b for _, b in vv])
        X = np.column_stack([np.ones(len(hh)), hh, hh ** 2])
        return np.linalg.lstsq(X, yy, rcond=None)[0][1]
    return sw(vv_raw), sw(vv_res)


def main():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1990].copy(); r["gscale"] = (r.team_games / 82).clip(0.5, 1).fillna(1)
    W = {"real": v.pairs(c.zs(c.rates(r), ["season"]), "slug")}
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet")); s["gscale"] = 1.0; s = c.rates(s)
    s["key"] = s.arm + s.start.astype(str) + s.seed.astype(str) + "/" + s.pid.astype(str)
    groups = {"OLD": ["OLD"], "young-PD8": ["PD8", "PD9A", "PD9R"], "young-C": ["PD9", "PD9C"]}
    for g, arms in groups.items():
        parts = []
        for arm in arms:
            x = s[s.arm == arm].copy(); x["season"] = x.season + (x.seed % 1000) * 100
            parts.append(v.pairs(c.zs(x, ["season"]), "key"))
        W[g] = pd.concat(parts)
    rows = []
    for w, P in W.items():
        raw, res = resid_fit(P)
        keys = P.key.unique()
        bs = np.array([resid_fit(P[P.key.isin(rng.choice(keys, len(keys), replace=True))]) for _ in range(40)])
        rows.append({"world": w, "sw2_bpm": raw, "se_raw": bs[:, 0].std(), "sw2_bpm_resid": res, "se_res": bs[:, 1].std()})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/bpm_given_usage.csv"), index=False)
    print(T.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
