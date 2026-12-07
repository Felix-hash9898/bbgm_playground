"""Growth round 6, study 72: PD9U vs PD9 young lasting dispersion, original seeds vs replication seeds and pooled.
Lasting increment s_w2 (study 53 estimator, anchor 19-23, h = 1..8) for bpm, use36, pts36, fta36, tpa36, tpar, ts,
tovr, ast36, trb36, ft_pct, plus BPM net of usage / FTr (study 66).  Player-cluster bootstrap SE.
Output: results/g6/replication.csv
"""
import importlib.util, os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("v", os.path.join(ROOT, "scripts/353_g6_variance_shape.py"))
v = importlib.util.module_from_spec(spec); spec.loader.exec_module(v)
spec = importlib.util.spec_from_file_location("u", os.path.join(ROOT, "scripts/366_g6_bpm_given_usage.py"))
u = importlib.util.module_from_spec(spec); spec.loader.exec_module(u)
c = v.c
CH = ["bpm", "use36", "pts36", "fta36", "tpa36", "tpar", "ts", "tovr", "ast36", "trb36", "ft_pct"]
v.CH = CH
c.CH = sorted(set(c.CH) | set(CH))
_r = c.rates


def rates(d):
    d = _r(d); d["tpar"] = d.tpa / d.fga.clip(lower=1); return d


c.rates = rates
rng = np.random.default_rng(72)
ORIG, REP = {101, 102, 201, 202, 301, 302}, {103, 104, 203, 204, 303, 304}


def main():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1990].copy(); r["gscale"] = (r.team_games / 82).clip(.5, 1).fillna(1)
    W = {"real": v.pairs(c.zs(c.rates(r), ["season"]), "slug")}
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet")); s["gscale"] = 1.0; s = c.rates(s)
    s["key"] = s.arm + s.start.astype(str) + s.seed.astype(str) + "/" + s.pid.astype(str)
    cells = {}
    for (arm, seed), x in s.groupby(["arm", "seed"]):
        x = x.copy(); x["season"] = x.season + (seed % 1000) * 100
        cells[(arm, seed)] = v.pairs(c.zs(x, ["season"]), "key")
    def grp(arm, seeds):
        return pd.concat([p for (a, sd), p in cells.items() if a == arm and sd in seeds])
    W["PD8 orig"] = grp("PD8", ORIG)
    W["PD9 orig"] = grp("PD9", ORIG); W["PD9 rep"] = grp("PD9", REP); W["PD9 all"] = grp("PD9", ORIG | REP)
    W["PD9U orig"] = grp("PD9U", ORIG); W["PD9U rep"] = grp("PD9U", REP); W["PD9U all"] = grp("PD9U", ORIG | REP)
    rows = []
    for w, P in W.items():
        f = v.fit(P).loc["s_w2"]; keys = P.key.unique()
        B = [P[P.key.isin(rng.choice(keys, len(keys), replace=True))] for _ in range(40)]
        bs = pd.concat([v.fit(b).loc["s_w2"] for b in B], axis=1).std(axis=1)
        net = u.resid_fit(P)[1]; nse = np.std([u.resid_fit(b)[1] for b in B[:25]])
        rec = {"world": w, **{k: f[k] for k in CH}, **{k + "_se": bs[k] for k in CH}, "bpm_net": net, "bpm_net_se": nse}
        rows.append(rec)
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/replication.csv"), index=False)
    show = pd.DataFrame({k: T[k].round(3).astype(str) + "±" + T[k + "_se"].round(3).astype(str) for k in CH + ["bpm_net"]})
    show.insert(0, "world", T.world)
    pd.set_option("display.width", 300)
    print(show.to_string(index=False))


if __name__ == "__main__":
    main()
