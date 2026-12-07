"""Growth round 6, study 55: the same real veterans, real NBA vs native sim, channel by channel (task 2: veteran oiq).

Cohort: real players aged >= 27 in the opening season of a historical league (2011 / 2016 / 2018) with >= 1000 min
in the opening season in the real record.  Annual same-player changes Delta x = x(t+1) - x(t) for consecutive seasons
with >= 800 min in both (scaled by season length), in the same calendar seasons in both worlds (real <= 2025),
grouped by age at t.  Rates, not z: the league environment is stable enough within a world and both worlds are
compared on their own changes.
Channels (each tied to a GameSim term, constants.basketball.ts / GameSim):
  ast36 (passing composite drb/pss/oiq), tovr (tov share of plays: oiq, ins, pss, drb), use36, pts36,
  tpar (3PA share of FGA: tp, oiq via shot selection), tp_pct (tpa >= 100), ft_pct (fta >= 60), ftr (FTA per FGA),
  mid (mid-range share of FGA: shootingMidRange has -oiq), rim (rim share), stl36, blk36, trb36, bpm.
Also the sim's own rating changes by age for the same players (oiq, pss, drb, tp, ft, fg, ins, dnk, spd, jmp).
Output: results/g6/paired_vets.csv
"""
import glob
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARMS = os.environ.get("ARMS", "OLD,PD8").split(",")
MIN1 = float(os.environ.get("MIN1", 800))  # minutes needed in t+1
CH = ["ast36", "tovr", "use36", "pts36", "tpar", "tp_pct", "ft_pct", "ftr", "mid", "rim", "stl36", "blk36", "trb36",
      "bpm"]
RK = ["oiq", "pss", "drb", "tp", "ft", "fg", "ins", "dnk", "spd", "jmp", "diq", "endu"]


def rates(d):
    m = d["min"].clip(lower=1)
    d["ast36"] = d.ast / m * 36
    d["use36"] = (d.fga + .44 * d.fta + d.tov) / m * 36
    d["tovr"] = d.tov / (d.fga + .44 * d.fta + d.tov).clip(lower=1)
    d["pts36"] = d.pts / m * 36
    d["tpar"] = d.tpa / d.fga.clip(lower=1)
    d["tp_pct"] = np.where(d.tpa >= 100, d.tp / d.tpa.clip(lower=1), np.nan)
    d["ft_pct"] = np.where(d.fta >= 60, d.ft / d.fta.clip(lower=1), np.nan)
    d["ftr"] = d.fta / d.fga.clip(lower=1)
    d["stl36"] = d.stl / m * 36
    d["blk36"] = d.blk / m * 36
    d["trb36"] = (d.orb + d.drb) / m * 36
    return d


def real_world():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = rates(r[r.season >= 2009].rename(columns={"slug": "srID"}).copy())
    r["gscale"] = (r.team_games / 82).clip(0.5, 1).fillna(1)
    z = pd.concat([pd.read_parquet(f) for f in glob.glob(os.path.join(ROOT, "data/nba_zone_seasons_*.parquet"))])
    z = z.drop_duplicates(["slug", "season"])
    h = pd.read_parquet(os.path.join(ROOT, "data/nba_shot_zones.parquet"))
    h = h.rename(columns={"fga_mid": "mid", "fga_rim": "rim", "fga_paint": "paint", "fga_three": "three"})
    z = pd.concat([z[["slug", "season", "mid", "rim", "paint", "three"]], h[["slug", "season", "mid", "rim", "paint", "three"]]])
    z = z.groupby(["slug", "season"]).sum().reset_index()
    tot = (z.mid + z.rim + z.paint + z.three).clip(lower=1)
    z["mid_s"], z["rim_s"] = z.mid / tot, (z.rim) / tot
    r = r.merge(z[["slug", "season", "mid_s", "rim_s"]].rename(columns={"slug": "srID"}), on=["srID", "season"], how="left")
    r["mid"], r["rim"] = r.mid_s, r.rim_s
    return r


def sim_world():
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    s = rates(s[s.arm.isin(ARMS)].copy())
    s["gscale"] = 1.0
    s["mid"] = s.fgaMidRange / s.fga.clip(lower=1)
    s["rim"] = s.fgaAtRim / s.fga.clip(lower=1)
    return s


def changes(x, cols):
    x = x.sort_values("season")
    a = x[x["min"] >= 800 * x.gscale].set_index("season")
    nxt = x[x["min"] >= MIN1 * x.gscale].set_index("season")  # next-season threshold (selection sensitivity)
    b = nxt.reindex(a.index + 1)
    b.index = a.index
    ok = b["min"].notna()
    out = (b.loc[ok, cols].to_numpy() - a.loc[ok, cols].to_numpy())
    D = pd.DataFrame(out, columns=cols)
    D["age"], D["season"] = a.loc[ok, "age"].to_numpy(), a.index[ok]
    return D


def ab(a):
    return "29-30" if a <= 30 else "31-32" if a <= 32 else "33-34" if a <= 34 else "35-36" if a <= 36 else "37+"


def demean(d, keys):
    """remove the league-season mean (regulars) so that era trends (3PA boom, mid-range collapse, pace) drop out"""
    reg = d["min"] >= 800 * d.gscale
    for c in CH:
        mu = d[reg].groupby(keys)[c].mean()
        d[c] = d[c] - mu.reindex(pd.MultiIndex.from_frame(d[keys]) if len(keys) > 1 else d[keys[0]]).to_numpy()
    return d


def main():
    R, S = real_world(), sim_world()
    R = demean(R, ["season"])
    S = demean(S, ["run", "arm", "start", "seed", "season"])
    real_by = {k: v for k, v in R.groupby("srID")}
    rows = []
    for (run, arm, start, seed), d in S.groupby(["run", "arm", "start", "seed"]):
        op = d[(d.season == start) & d.real]
        for sr in op.srID.dropna().unique():
            if sr not in real_by:
                continue
            rr = real_by[sr]
            r0 = rr[rr.season == start]
            if r0.empty or r0["min"].iloc[0] < 1000 * r0.gscale.iloc[0] or r0.age.iloc[0] < 27:
                continue
            g = d[d.srID == sr].copy()
            for r in RK:
                g["rk_" + r] = g["r0_" + r]
            ds = changes(g, CH + ["rk_" + r for r in RK])
            dr = changes(rr[(rr.season >= start) & (rr.season <= min(start + 10, 2025))], CH)
            dr = dr[dr.season < min(start + 10, 2025)]
            ds = ds[ds.season < min(start + 10, 2025)]  # same calendar window as the real record
            for w, D in [(arm, ds), ("real", dr)]:
                D = D.assign(world=w, start=start, seed=seed, srID=sr)
                rows.append(D)
    T = pd.concat(rows, ignore_index=True)
    T["band"] = T.age.map(ab)
    T.to_csv(os.path.join(ROOT, f"results/g6/paired_vets_min1_{int(MIN1)}.csv"), index=False)
    pd.set_option("display.width", 250)
    order = ["29-30", "31-32", "33-34", "35-36", "37+"]
    M = T.groupby(["band", "world"])[CH].mean().round(4)
    N = T.groupby(["band", "world"]).size().rename("n")
    print("annual same-player change by age at t, league-season mean removed (>= 800 min both seasons, same calendar window)")
    print(pd.concat([M, N], axis=1).reindex(order, level=0).to_string())
    print("sim rating changes, same players")
    print(T[T.world != "real"].groupby(["band", "world"])[["rk_" + r for r in RK]].mean().round(2).reindex(order, level=0).to_string())
    # ratio of the sim change to the real change, pooled 31+
    P = T[T.age >= 31].groupby("world")[CH].mean()
    print("pooled age 31+: mean annual change"); print(P.round(4).to_string())
    print("SE real (pooled 31+):", (T[(T.age >= 31) & (T.world == "real")][CH].std() /
                                     np.sqrt(T[(T.age >= 31) & (T.world == "real")][CH].count())).round(4).to_dict())


if __name__ == "__main__":
    main()
