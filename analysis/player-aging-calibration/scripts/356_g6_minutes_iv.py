"""Growth round 6, study 56: does playing time cause skill learning? Opportunity instrument, real NBA vs sim placebo.

Unit: player i on the same single team in seasons t-1 and t, age <= 24 at t.
Instrument: vac_t = share of the team's season t-1 minutes played by team-mates (not i) who are not on the team in t
            (departures create minutes for those who stay; departures are decided by contracts / trades of others).
Treatment: dmin = min_t - min_{t-1} (in 1000s).
Outcomes (skill before vs after the treatment year): dY = Y_{t+1} - Y_{t-1}, i present with >= 300 min in t+1
  (and the attempt thresholds of the rate).  Channels: ft_pct, tp_pct, stl36, blk36, trb36, ast36, tovr, bpm,
  plus z of BPM.  Controls: age, min_{t-1}/1000, Y_{t-1}, bpm_{t-1}.
2SLS (just identified) with player-cluster bootstrap SE; OLS of dY on dmin for comparison (selection / reverse
causation: coaches give minutes to players who are improving).
The sim (growth ignores minutes by construction) is the placebo: its 2SLS must be ~0, any non-zero value is the bias
of the design through the GameSim / rotation (e.g. role effects on box rates).
Output: results/g6/minutes_iv.csv
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CH = ["ft_pct", "tp_pct", "stl36", "blk36", "trb36", "ast36", "tovr", "bpm"]
rng = np.random.default_rng(11)


def rates(d):
    m = d["min"].clip(lower=1)
    d["ft_pct"] = np.where(d.fta >= 50, d.ft / d.fta.clip(lower=1), np.nan)
    d["tp_pct"] = np.where(d.tpa >= 60, d.tp / d.tpa.clip(lower=1), np.nan)
    d["stl36"] = d.stl / m * 36
    d["blk36"] = d.blk / m * 36
    d["trb36"] = (d.orb + d.drb) / m * 36
    d["ast36"] = d.ast / m * 36
    d["tovr"] = d.tov / (d.fga + .44 * d.fta + d.tov).clip(lower=1)
    return d


def build(d, key, team):
    """d: one world, columns key, season, team, min, age, CH"""
    d = d[d[team].notna()]
    roster = {k: set(v[key]) for k, v in d.groupby([team, "season"])}
    tot = d.groupby([team, "season"])["min"].sum()
    by = d.set_index([key, "season"])
    rows = []
    for (tm, s), g in d.groupby([team, "season"]):
        nxt = roster.get((tm, s + 1))
        if nxt is None:
            continue
        T = tot[(tm, s)]
        gone_min = g.loc[~g[key].isin(nxt), "min"].sum()
        for _, p in g[g[key].isin(nxt)].iterrows():
            vac = (gone_min) / max(T, 1)  # p is a stayer, so not in gone
            k = p[key]
            try:
                a1 = by.loc[(k, s + 1)]
            except KeyError:
                continue
            if isinstance(a1, pd.DataFrame) or a1[team] != tm or a1.age > 24:
                continue
            try:
                a2 = by.loc[(k, s + 2)]
            except KeyError:
                continue
            if isinstance(a2, pd.DataFrame) or a2["min"] < 300:
                continue
            row = {"key": k, "season": s + 1, "vac": vac, "dmin": (a1["min"] - p["min"]) / 1000,
                   "min0": p["min"] / 1000, "age": a1.age, "bpm0": p.bpm}
            for c in CH:
                row["y0_" + c], row["d_" + c] = p[c], a2[c] - p[c]
            rows.append(row)
    return pd.DataFrame(rows)


def tsls(D, c):
    x = D.dropna(subset=["d_" + c, "y0_" + c, "bpm0"])
    W = np.column_stack([np.ones(len(x)), x.age, x.min0, x["y0_" + c], x.bpm0])
    def resid(v):
        return v - W @ np.linalg.lstsq(W, v, rcond=None)[0]
    z, t, y = resid(x.vac.to_numpy()), resid(x.dmin.to_numpy()), resid(x["d_" + c].to_numpy())
    fs = (z @ t) / (z @ z)
    iv = (z @ y) / (z @ t)
    ols = (t @ y) / (t @ t)
    return iv, ols, fs, len(x)


def main():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[(r.season >= 1985) & (r.n_teams == 1)].copy()
    r = rates(r)
    W = {"real": build(r, "slug", "first_team")}
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    s = rates(s[s["min"] > 0].copy())
    for arm in sorted(s.arm.unique()):
        x = s[s.arm == arm].copy()
        x["key"] = x.start.astype(str) + "_" + x.seed.astype(str) + "_" + x.pid.astype(str)
        x["tid2"] = x.start.astype(str) + "_" + x.seed.astype(str) + "_" + x.tid.astype("Int64").astype(str)
        W[arm] = build(x, "key", "tid2")
    rows = []
    for w, D in W.items():
        keys = D.key.unique()
        for c in CH:
            iv, ols, fs, n = tsls(D, c)
            bs = []
            for _ in range(100):
                kk = rng.choice(keys, len(keys), replace=True)
                cnt = pd.Series(kk).value_counts()
                B = D[D.key.isin(cnt.index)]
                B = B.loc[B.index.repeat(B.key.map(cnt))]
                bs.append(tsls(B, c)[0])
            rows.append({"world": w, "ch": c, "iv_per_1000min": iv, "iv_se": np.std(bs), "ols": ols,
                         "first_stage": fs, "n": n, "sd_dy": D["d_" + c].std()})
        print(w, "units", len(D), flush=True)
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/minutes_iv.csv"), index=False)
    pd.set_option("display.width", 220)
    print(T.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
