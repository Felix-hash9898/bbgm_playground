"""Growth G9, study 815: whole-player development trajectories and the persistence of development direction.

usage: 815_g9_trajectory.py OUT_DIR PANEL...   (env G9_ARMS, G9_CELLS as study 810)

A  ratings (sims): every player with 8 consecutive non-injured growth years in a window (22-29, 28-35):
   total skill growth per year S_t (sum of the 10 skills' pure-Growth change), its shape over the window
   (growth years, longest run of growth / of quiet years, largest year's share of the positive sum, net),
   same-year synchrony (variance ratio var(S_t) / sum var(d_k): 1 = skills move independently),
   and the persistence of each skill's direction: corr(d_t, d_t+1), corr(d_t, d_t+2) and 3-year blocks
   corr(sum d_t..t+2, sum d_t+3..t+5), all after removing the arm x age mean.
B  box (NBA and sims): the same persistence in game output, free of measurement-noise reversion:
   corr(x_t-1 - x_t-2, x_t+1 - x_t) on disjoint seasons (all four 1000+ minutes), league-relative channels,
   by age band; and multi-year performance shapes: bpm up 3 years running, bpm breakout that holds
   (+1.5 NBA sd in a year, still +1 sd two years later), long plateaus (4 years within +-1 bpm).
C  truncation: share of player-skill-years with no learning at all (d >= 0 years vs d <= 0), by age, and the
   distribution of d in bins, which shows where the yearly mean comes from (many small steps or a few big ones).
"""
import importlib.util
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
_s = importlib.util.spec_from_file_location("a810", HERE / "810_g9_skill_audit.py")
a810 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(a810)
SK = a810.SK
WINDOWS = [(22, 29), (28, 35)]


def series(s):
    g = s[((s.prior_damage == 0) | s.prior_damage.isna()) & s.d_oiq.notna()].copy()
    g = g.sort_values(["key", "age"])
    for k in SK:  # remove the arm x age mean: what is left is the player's own deviation
        g[f"e_{k}"] = g[f"d_{k}"] - g.groupby(["arm", "age"])[f"d_{k}"].transform("mean")
    g["S"] = g[[f"d_{k}" for k in SK]].sum(1)
    return g


def runs(b):
    best = cur = 0
    for v in b:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def part_a(g, out):
    rows = []
    for (lo, hi) in WINDOWS:
        w = g[g.age.between(lo, hi)]
        n = w.groupby("key").age.agg(["size", "min", "max"])
        ok = n[(n["size"] == hi - lo + 1) & (n["min"] == lo)].index
        w = w[w.key.isin(ok)]
        for key, x in w.groupby("key", sort=False):
            S = x.S.to_numpy()
            pos = np.clip(S, 0, None)
            rows.append(dict(arm=x.arm.iat[0], window=f"{lo}-{hi}", net=S.sum(), grow_years=(S >= 3).sum(),
                             big_years=(S >= 15).sum(), quiet_years=(np.abs(S) < 3).sum(),
                             run_grow=runs(S >= 3), run_quiet=runs(S < 3),
                             top_share=pos.max() / pos.sum() if pos.sum() > 0 else np.nan,
                             ovr0=x.r_ovr.iat[0] if "r_ovr" in x else np.nan))
    T = pd.DataFrame(rows)
    T.to_csv(out / "traj_player.csv", index=False)
    def shape(q):
        return pd.Series(dict(n=len(q), net=q.net.mean(), net_sd=q.net.std(), grow_years=q.grow_years.mean(),
                              big_years=q.big_years.mean(), quiet_years=q.quiet_years.mean(),
                              run_grow4=(q.run_grow >= 4).mean(), run_quiet4=(q.run_quiet >= 4).mean(),
                              top_share=q.top_share.mean(), one_year_half=(q.top_share >= 0.5).mean(),
                              steady=((q.grow_years >= 5) & (q.top_share < 0.35)).mean()))
    A = T.groupby(["window", "arm"]).apply(shape, include_groups=False)
    print("\n== A  whole-player skill growth S (sum of 10 skills) over 8 consecutive non-injured years\n"
          "   grow year S>=3, big year S>=15, quiet |S|<3; steady = 5+ growth years and no year above 35% of the gain\n"
          + A.round(3).to_string())
    # synchrony and persistence
    rows = []
    for (arm, b), x in g.assign(band=a810.band(g.age)).groupby(["arm", "band"], observed=True):
        E = x[[f"e_{k}" for k in SK]]
        vr = E.sum(1).var() / E.var().sum()
        rows.append(dict(arm=arm, band=b, sync_vr=vr, n=len(x)))
    sy = pd.DataFrame(rows)
    lag = g[["key", "age"] + [f"e_{k}" for k in SK]]
    m = g[["key", "arm", "age"] + [f"e_{k}" for k in SK]]
    for L in (1, 2, 3):
        m = m.merge(lag.assign(age=lambda q, L=L: q.age - L), on=["key", "age"], how="left", suffixes=("", f"_{L}"))
    for L in (4, 5):
        m = m.merge(lag.assign(age=lambda q, L=L: q.age - L), on=["key", "age"], how="left", suffixes=("", f"_{L}"))
    m["band"] = a810.band(m.age)
    rows = []
    for (arm, b), x in m.groupby(["arm", "band"], observed=True):
        for k in SK:
            e = x[f"e_{k}"]
            r = dict(arm=arm, band=b, k=k)
            for L in (1, 2):
                q = x[[f"e_{k}", f"e_{k}_{L}"]].dropna()
                r[f"ac{L}"] = q.corr().iat[0, 1] if len(q) > 50 else np.nan
            b1 = x[f"e_{k}"] + x[f"e_{k}_1"] + x[f"e_{k}_2"]
            b2 = x[f"e_{k}_3"] + x[f"e_{k}_4"] + x[f"e_{k}_5"]
            q = pd.concat([b1, b2], axis=1).dropna()
            r["block3"] = q.corr().iat[0, 1] if len(q) > 50 else np.nan
            r["n_block"] = len(q)
            rows.append(r)
    P = pd.DataFrame(rows)
    P.to_csv(out / "traj_persist_rating.csv", index=False)
    sy.to_csv(out / "traj_sync.csv", index=False)
    print("\n== A  same-year synchrony of skill changes: var(sum) / sum var (1 = independent)\n"
          + sy.pivot(index="band", columns="arm", values="sync_vr").round(2).to_string())
    for c in ("ac1", "ac2", "block3"):
        print(f"\n== A  direction persistence in ratings, {c} (own deviations from the arm x age mean), mean over skills\n"
              + P.pivot_table(index="band", columns="arm", values=c).round(3).to_string())
    print("\n== A  block3 by skill, bands 23-31\n"
          + P[P.band.isin(["23-25", "26-28", "29-31"])].pivot_table(index="k", columns="arm", values="block3").round(3).to_string())


def part_b(s, r, out):
    chs = ["ast36", "tov100", "drb36", "orb36", "stl36", "blk36", "fts100", "tpar", "tp_pct", "plays36", "pts36", "ts",
           "ftr", "rim_share", "bpm", "obpm", "dbpm"]
    keep = ["arm", "key", "lg", "season", "age", "mp82"] + chs
    d = pd.concat([r[[c for c in keep if c in r]], s[[c for c in keep if c in s]]], ignore_index=True)
    d = a810.league_relative(d, chs, 1000)
    d = d[d.mp82 >= 1000]
    w = d
    for L in (1, 2, 3):
        w = w.merge(d[["key", "season"] + chs].assign(season=lambda q, L=L: q.season - L), on=["key", "season"],
                    how="left", suffixes=("", f"_{L}"))
    w["band"] = pd.cut(w.age + 1.5, [18, 24, 28, 32, 38], labels=["<=24", "25-28", "29-32", "33+"])
    rows = []
    for c in chs:
        u = w[c + "_1"] - w[c]          # change t-2 -> t-1 (seasons 0 -> 1)
        v = w[c + "_3"] - w[c + "_2"]   # change t -> t+1 (seasons 2 -> 3): disjoint seasons
        u2 = w[c + "_2"] - w[c]         # 2-year change 0 -> 2, and the following single year 2 -> 3 share season 2
        for (arm, b), idx in w.groupby(["arm", "band"], observed=True).groups.items():
            q = pd.concat([u.loc[idx], v.loc[idx]], axis=1).dropna()
            rows.append(dict(ch=c, arm=arm, band=b, n=len(q), lag2=q.corr().iat[0, 1] if len(q) > 40 else np.nan))
    B = pd.DataFrame(rows)
    B.to_csv(out / "traj_persist_box.csv", index=False)
    print("\n== B  direction persistence in game output: corr(change 0->1, change 2->3), seasons disjoint, 1000+ min\n"
          "   (the middle age of the four seasons by band)")
    for b in ["<=24", "25-28", "29-32"]:
        print(f"\n-- band {b}\n" + B[B.band == b].pivot(index="ch", columns="arm", values="lag2").round(3).to_string())
    # shape of single-year changes, ages 22-29, both seasons 1500+ minutes: if skills grow in rare big steps the box
    # changes have heavier tails (kurtosis, share beyond 2.5 sd) than if they grow in many small steps; the noise of a
    # season's box line is about normal in both worlds
    big = d[d.mp82 >= 1500]
    v = big.merge(big[["key", "season"] + chs].assign(season=lambda q: q.season - 1), on=["key", "season"], suffixes=("", "_n"))
    v = v[v.age.between(22, 29)]
    rows = []
    for c in chs:
        for arm, q in v.groupby("arm"):
            x = (q[c + "_n"] - q[c]).dropna()
            if len(x) < 200:
                continue
            z = (x - x.mean()) / x.std()
            rows.append(dict(ch=c, arm=arm, n=len(x), kurt=float((z ** 4).mean() - 3), tail25=float((z.abs() > 2.5).mean()),
                             up2=float((z > 2).mean()), dn2=float((z < -2).mean())))
    K = pd.DataFrame(rows)
    K.to_csv(out / "traj_change_shape.csv", index=False)
    print("\n== B  shape of single-year box changes, ages 22-29, 1500+ minutes both seasons: excess kurtosis (0 = normal)\n"
          + K.pivot(index="ch", columns="arm", values="kurt").round(2).to_string())
    print("\n   share beyond 2.5 sd (normal 0.012)\n" + K.pivot(index="ch", columns="arm", values="tail25").round(3).to_string())
    print("\n   share above +2 sd / below -2 sd (normal 0.023 each)\n"
          + K.pivot(index="ch", columns="arm", values="up2").round(3).to_string() + "\n"
          + K.pivot(index="ch", columns="arm", values="dn2").round(3).to_string())
    # multi-year bpm shapes: 4 consecutive 1000+ minute seasons from age a
    # each arm's own 1-year bpm change sd: the shapes are compared free of the bpm scale
    sd = (w.bpm_1 - w.bpm).groupby(w.arm).transform("std")
    up3 = (w.bpm_1 > w.bpm) & (w.bpm_2 > w.bpm_1) & (w.bpm_3 > w.bpm_2)
    brk = ((w.bpm_1 - w.bpm) >= 1.5 * sd) & ((w.bpm_3 - w.bpm) >= 1.0 * sd)
    plat = pd.concat([w.bpm, w.bpm_1, w.bpm_2, w.bpm_3], axis=1)
    flat = (plat.max(1) - plat.min(1)) <= 1.15 * sd
    ok = w.bpm_3.notna() & w.bpm_2.notna() & w.bpm_1.notna()
    f = pd.DataFrame({"arm": w.arm, "band": pd.cut(w.age, [18, 23, 27, 31, 38], labels=["<=23", "24-27", "28-31", "32+"]),
                      "up3": up3, "breakout_holds": brk, "plateau4": flat, "gain3": (plat.iloc[:, 3] - plat.iloc[:, 0]) / sd})[ok]
    C = f.groupby(["band", "arm"], observed=True).agg(n=("up3", "size"), up3=("up3", "mean"),
                                                         breakout_holds=("breakout_holds", "mean"),
                                                         plateau4=("plateau4", "mean"), gain3_sd=("gain3", "std"))
    C.to_csv(out / "traj_bpm_shapes.csv")
    print("\n== B  bpm shapes over 4 consecutive 1000+ minute seasons by start age; breakout, plateau and gain3_sd in each\n"
          "   arm's own 1-year bpm change sd (gain3_sd 1.41 = a random walk, below = changes revert)\n"
          + C.round(3).to_string())


def part_c(g, out):
    rows = []
    bins = [-100, -3, -1, 0, 1, 2, 4, 7, 100]
    lab = ["<=-3", "-2..-1", "0", "1", "2", "3-4", "5-7", "8+"]
    for (arm, b), x in g.assign(band=a810.band(g.age)).groupby(["arm", "band"], observed=True):
        D = x[[f"d_{k}" for k in SK if k not in ("oiq", "diq")]].to_numpy().ravel()
        h = pd.Series(pd.cut(D, [v + 0.5 for v in bins], labels=lab)).value_counts(normalize=True).reindex(lab)
        tot = D.mean()
        pos = D[D >= 5].sum() / len(D)
        rows.append(dict(arm=arm, band=b, mean=tot, from_5plus=pos, **h.to_dict()))
    T = pd.DataFrame(rows)
    T.to_csv(out / "traj_bins.csv", index=False)
    print("\n== C  distribution of yearly change, 8 non-reading skills (share of player-skill-years); from_5plus = the\n"
          "   part of the mean supplied by +5 or more years\n" + T.set_index(["band", "arm"]).sort_index().round(3).to_string())


def part_d(s, r, out):
    """Mechanism tests in game output without shared noise: levels = mean of seasons 0 and 1, outcome = change from
    season 2 to 3 (all four 1000+ minutes).  Measurement noise of the levels only attenuates (alike for all regressors);
    nothing is regression to the mean of the outcome's own noise.
      own   do strong channels keep growing (strength learning) or fall back (reversion)?  slope on own level
      iq    do players with good decisions (ast/tov) improve their offence later?  controls obpm, bpm levels
      found does shooting touch (FT%) turn into range later?  3PA share change on FT%, controls tpar, tp%"""
    chs = ["ast36", "tov100", "drb36", "orb36", "stl36", "blk36", "fts100", "tpar", "tp_pct", "plays36", "rim_share", "ts",
           "obpm", "bpm", "dbpm", "ato"]
    keep = ["arm", "key", "lg", "season", "age", "mp82", "ast", "tov"] + [c for c in chs if c != "ato"]
    d = pd.concat([r[[c for c in keep if c in r]], s[[c for c in keep if c in s]]], ignore_index=True)
    d["ato"] = np.log((d.ast + 1) / (d.tov + 1))
    d = a810.league_relative(d, chs, 1000)
    d = d[d.mp82 >= 1000]
    design = os.environ.get("G9_DESIGN", "4")
    w = d
    for L in ((1, 2, 3) if design == "4" else (1, 2)):
        w = w.merge(d[["key", "season"] + chs].assign(season=lambda q, L=L: q.season - L), on=["key", "season"],
                    suffixes=("", f"_{L}"))
    sd = {c: w.loc[w.arm == "NBA", c].std() for c in chs}
    if design == "4":  # levels: mean of seasons 0 and 1; change 2 -> 3
        w["band"] = pd.cut(w.age + 2, [18, 24, 28, 32, 40], labels=["<=24", "25-28", "29-32", "33+"])
        lev = {c: (w[c] + w[c + "_1"]) / 2 / sd[c] for c in chs}
        dy = {c: (w[c + "_3"] - w[c + "_2"]) / sd[c] for c in chs}
    else:  # levels: season 0; change 1 -> 2 (more players, noisier levels)
        w["band"] = pd.cut(w.age + 1, [18, 24, 28, 32, 40], labels=["<=24", "25-28", "29-32", "33+"])
        lev = {c: w[c] / sd[c] for c in chs}
        dy = {c: (w[c + "_2"] - w[c + "_1"]) / sd[c] for c in chs}
    tests = [(f"own:{c}", c, [c]) for c in ["ast36", "tov100", "drb36", "orb36", "stl36", "blk36", "fts100", "tpar", "tp_pct",
                                              "plays36", "rim_share"]]
    tests += [("iq:ato->obpm", "obpm", ["ato", "obpm", "bpm"]), ("iq:ato->bpm", "bpm", ["ato", "bpm"]),
              ("iq:stl->dbpm", "dbpm", ["stl36", "dbpm"]),
              ("found:fts->tpar", "tpar", ["fts100", "tpar", "tp_pct"]), ("found:fts->tp_pct", "tp_pct", ["fts100", "tp_pct", "tpar"]),
              ("found:ast->tov", "tov100", ["ast36", "tov100"]), ("found:blk->drb", "drb36", ["blk36", "drb36"])]
    rows = []
    for name, y, xs in tests:
        for (arm, b), idx in w.groupby(["arm", "band"], observed=True).groups.items():
            X = np.column_stack([np.ones(len(idx))] + [lev[c].loc[idx].to_numpy(float) for c in xs])
            b_, se, n = a810.wls(dy[y].loc[idx].to_numpy(float), X, np.ones(len(idx)))
            rows.append(dict(test=name, arm=arm, band=b, slope=b_[1], se=se[1], n=n))
    T = pd.DataFrame(rows)
    T.to_csv(out / f"traj_mechanism_box{design}.csv", index=False)
    print(f"\n== D  mechanism tests in game output, disjoint seasons, design {design} (4: levels 0-1, change 2->3; 3: level 0, change 1->2; NBA sd units)")
    print(T.pivot_table(index=["test", "band"], columns="arm", values="slope", observed=True).round(3).to_string())
    print("\n   SE\n" + T.pivot_table(index=["test", "band"], columns="arm", values="se", observed=True).round(3).to_string())


def part_e(s, r, out):
    """The purest skill window: free-throw percentage depends on the ft rating alone in GameSim, and its season
    noise is binomial.  Yearly change of FT% for players with 150+ FTA in both seasons, by age: true-skill change
    variance = var(change) - mean binomial variance; its excess kurtosis from the 4th cumulant (binomial noise adds
    about none at these counts): large = skill moves in rare big steps, 0 = normal, < 0 = even small steps.
    Lag-2 (disjoint seasons) correlation of changes: persistence of a shooter's development direction."""
    T = pd.concat([shot_window(s, r, "ft", "fta"), shot_window(s, r, "tp", "tpa")], ignore_index=True)
    T.to_csv(out / "traj_ft.csv", index=False)
    print("\n== E  FT% and 3P%: yearly change of true shooting (percentage points), 150+ attempts both seasons\n"
          + T.set_index(["stat", "band", "arm"]).sort_index().round(3).to_string())


def shot_window(s, r, made, att):
    keep = ["arm", "key", "season", "age", made, att]
    d = pd.concat([r[[c for c in keep if c in r]], s[[c for c in keep if c in s]]], ignore_index=True)
    d = d.rename(columns={made: "ft", att: "fta"})
    d = d[d.fta >= 150].copy()
    d["p"] = d.ft / d.fta
    n = d[["key", "season", "p", "fta"]]
    w = d.merge(n.assign(season=lambda q: q.season - 1), on=["key", "season"], suffixes=("", "_1"))
    w = w.merge(n.assign(season=lambda q: q.season - 2), on=["key", "season"], how="left", suffixes=("", "_2"))
    w = w.merge(n.assign(season=lambda q: q.season - 3), on=["key", "season"], how="left", suffixes=("", "_3"))
    w["dlt"] = w.p_1 - w.p
    w["nv"] = w.p * (1 - w.p) / w.fta + w.p_1 * (1 - w.p_1) / w.fta_1
    w["band"] = pd.cut(w.age, [18, 23, 27, 31, 40], labels=["<=23", "24-27", "28-31", "32+"])
    rows = []
    for (arm, b), x in w.groupby(["arm", "band"], observed=True):
        if len(x) < 80:
            continue
        dl = x.dlt - x.dlt.mean()
        tv = dl.var() - x.nv.mean()
        k4 = (dl ** 4).mean() - 3 * dl.var() ** 2
        lg = x[["dlt"]].assign(d3=x.p_3 - x.p_2).dropna()
        rows.append(dict(arm=arm, band=b, n=len(x), mean_change=x.dlt.mean() * 100, sd_obs=dl.std() * 100,
                         sd_noise=np.sqrt(x.nv.mean()) * 100, sd_true=np.sqrt(max(tv, 0)) * 100,
                         kurt_true=k4 / tv ** 2 if tv > 0 else np.nan,
                         lag2=lg.corr().iat[0, 1] if len(lg) > 50 else np.nan, n_lag2=len(lg)))
    return pd.DataFrame(rows).assign(stat=made)


def main(out_dir, paths):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 60)
    pd.set_option("display.max_rows", 2000)
    s = a810.load(paths)
    r = a810.nba()
    g = series(s)
    parts = os.environ.get("G9_PARTS", "A,B,C,D,E").split(",")
    if "A" in parts:
        part_a(g, out)
    if "B" in parts:
        part_b(s, r, out)
    if "C" in parts:
        part_c(g, out)
    if "E" in parts:
        part_e(s, r, out)
    if "D" in parts:
        for design in ("4", "3"):
            os.environ["G9_DESIGN"] = design
            part_d(s, r, out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
