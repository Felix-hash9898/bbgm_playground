"""Growth round 6, study 52: where is the missing lasting dispersion of young development? (same players, same horizon)

Same cohort and alignment as study 51.  For each box channel, z within world-season among regulars, and the
same-player change dz_h = z_h - z_0 (regular at both ends).  Lasting variance increment per year
  inc = (Var(dz_h) - Var(dz_1)) / (h - 1), averaged over h = 3..6 (noise 2*tau^2 sits in Var(dz_1) and cancels).
Channels: bpm, obpm, dbpm, pts36, use36 (fga + .44 fta + tov per 36), ts, ast36, tovr (tov share of plays),
          trb36, stl36, blk36, tpa36, ft_pct (fta >= 100), tp_pct (tpa >= 100), fta36, rim share.
Split by rookie age (<= 20, 21-22, 23+).
Output: results/g6/paired_components.csv
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARMS = os.environ.get("ARMS", "OLD,PD8").split(",")
CH = ["bpm", "pts36", "use36", "ts", "ast36", "tovr", "trb36", "stl36", "blk36", "tpa36", "fta36",
      "ft_pct", "tp_pct"]


def rates(d):
    m = d["min"].clip(lower=1)
    d["pts36"] = d.pts / m * 36
    d["use36"] = (d.fga + .44 * d.fta + d.tov) / m * 36
    d["ts"] = d.pts / (2 * (d.fga + .44 * d.fta)).clip(lower=1)
    d["ast36"] = d.ast / m * 36
    d["tovr"] = d.tov / (d.fga + .44 * d.fta + d.tov).clip(lower=1)
    d["trb36"] = (d.orb + d.drb) / m * 36
    d["stl36"] = d.stl / m * 36
    d["blk36"] = d.blk / m * 36
    d["tpa36"] = d.tpa / m * 36
    d["fta36"] = d.fta / m * 36
    d["ft_pct"] = np.where(d.fta >= 100, d.ft / d.fta.clip(lower=1), np.nan)
    d["tp_pct"] = np.where(d.tpa >= 100, d.tp / d.tpa.clip(lower=1), np.nan)
    return d


def zs(d, keys):
    d["reg"] = d["min"] >= 1000 * d.gscale
    idx = pd.MultiIndex.from_frame(d[keys])
    for c in CH:
        g = d[d.reg].groupby(keys)[c].agg(["mean", "std"])
        d["z_" + c] = (d[c] - g["mean"].reindex(idx).to_numpy()) / g["std"].reindex(idx).to_numpy()
    return d


def main():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 2008].rename(columns={"slug": "srID"}).copy()
    r["gscale"] = (r.team_games / 82).clip(0.5, 1).fillna(1)
    r = zs(rates(r), ["season"])
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    s = s[s.arm.isin(ARMS)].copy()
    s["gscale"] = 1.0
    s = rates(s)
    s = zs(s, ["run", "arm", "start", "seed", "season"])
    real_by = {k: v for k, v in r.groupby("srID")}
    rows = []
    for (run, arm, start, seed), d in s.groupby(["run", "arm", "start", "seed"]):
        end = start + 10
        coh = d[d.real & d.draft_year.between(start - 1, start + 3) & (d.age <= 30)]
        for sr, g in coh.groupby("srID"):
            if sr not in real_by:
                continue
            rook = int(g.draft_year.iloc[0]) + 1
            if rook + 6 > min(end, 2025):
                continue
            age0 = rook - int(g.born.iloc[0])
            ab = "<=20" if age0 <= 20 else "21-22" if age0 <= 22 else "23+"
            for w, x in [(arm, g), ("real", real_by[sr])]:
                x = x.assign(k=x.season - rook)
                x0 = x[(x.k == 0) & x.reg]
                if x0.empty:
                    continue
                for h in range(1, 7):
                    xh = x[(x.k == h) & x.reg]
                    if xh.empty:
                        continue
                    row = {"world": w, "start": start, "seed": seed, "srID": sr, "age_band": ab, "h": h}
                    for c in CH:
                        row[c] = xh["z_" + c].iloc[0] - x0["z_" + c].iloc[0]
                    rows.append(row)
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/paired_components.csv"), index=False)
    out = []
    for (w, ab), x in pd.concat([T, T.assign(age_band="all")]).groupby(["world", "age_band"]):
        v = x.groupby("h")[CH].var()
        n = x.groupby("h").size()
        inc = pd.concat([(v.loc[h] - v.loc[1]) / (h - 1) for h in range(3, 7)], axis=1).mean(axis=1)
        out.append(pd.Series({"world": w, "age_band": ab, "n_h1": n.get(1, 0), "n_h6": n.get(6, 0),
                              **{f"inc_{c}": inc[c] for c in CH}, **{f"v1_{c}": v.loc[1, c] for c in CH}}))
    O = pd.DataFrame(out)
    O.to_csv(os.path.join(ROOT, "results/g6/paired_components_summary.csv"), index=False)
    pd.set_option("display.width", 250)
    show = O.set_index(["age_band", "world"])
    print("lasting variance increment per year (z units), same players, h = 3..6 vs h = 1")
    print(show[[f"inc_{c}" for c in CH if c not in ("obpm", "dbpm")] + ["n_h1", "n_h6"]].round(3).to_string())
    print("h = 1 variance (noise + one year)")
    print(show[[f"v1_{c}" for c in CH if c not in ("obpm", "dbpm")]].round(3).to_string())


if __name__ == "__main__":
    main()
