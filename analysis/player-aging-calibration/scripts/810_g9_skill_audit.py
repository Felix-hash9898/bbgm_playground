"""Growth G9, study 810: how skills are learned, kept and lost, arm by arm, against the NBA where the NBA can speak.

usage: 810_g9_skill_audit.py OUT_DIR PANEL...      (env G9_ARMS, default OLD,PD9U,PX8k; G9_CELLS=start:seed,... optional)
Writes OUT_DIR/{rating_age,rating_level,rating_pos,box_gaps,steps,box_steps,spec_box,spec_rating,iq_rating,
iq_box,profile}.csv and prints the compact tables.

A  rating_age      pure-Growth yearly change (d_k) of all 15 ratings by age 19-38: mean, sd, P(+3), P(-3), P(+8), n
   rating_level    the same for the 10 skills by age band x level of the rating before the year (<45, 45-60, 60+)
   rating_pos      the same by age band x position group (G / F / C)
B  box_gaps        league-relative yearly change of 20 box channels by age band (both seasons 750+ min per 82 games),
                   arm vs NBA (nba_player_years of the independent audit), z in combined SE
C  steps           every skill path over 6 consecutive growth years inside 21-34 (non-injured years): gradual,
                   stagnant, step, continuous, decline, mixed;  player-level breakout years (4+ skills +5 at once)
   box_steps       the box view of the same question, comparable with the NBA: over 4 consecutive 1000+ minute seasons
                   the concentration max|dx| / sum|dx| of a channel's 3 yearly changes, and the rate of persistent
                   jumps (one-year rise >= 1.5 NBA sd that holds half of it a year later)
D  spec_rating     slope of d_k on (rating - player's mean of the 8 non-reading skills) / 10, by age band
   spec_box        slope of the 2-year change of a channel on its league-relative level (z), by age band: the
                   real-basketball test of "strengths develop" (noise reversion is in both, the difference is not)
   iq_rating       slope of the mean non-reading d on reading ((oiq + diq) / 2 - 50) / 10, by age band
   iq_box          2-year obpm / bpm change on box proxies of basketball sense (ast/tov, stl36, pf36), with obpm
                   and age band controls, arm vs NBA
   profile         within-player sd of the 8 non-reading skills by age (specialisation over a career)
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
AB = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
SK = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
NONIQ = [k for k in SK if k not in ("oiq", "diq")]
ARMS = os.environ.get("G9_ARMS", "OLD,PD9U,PX8k").split(",")
CH = ["bpm", "obpm", "dbpm", "pts36", "ast36", "tov36", "tov100", "drb36", "orb36", "stl36", "blk36", "pf36", "ts",
      "fts100", "tp_pct", "tpar", "ftr", "plays36", "shot36", "rim_share", "mid_share"]
BANDS = [(19, 22), (23, 25), (26, 28), (29, 31), (32, 34), (35, 38)]
BL = [f"{a}-{b}" for a, b in BANDS]


def band(age):
    return pd.cut(age, [18, 22, 25, 28, 31, 34, 38], labels=BL)


def wls(y, X, w):
    """Weighted least squares coefficients and their SEs (heteroskedasticity-robust, HC1)."""
    m = np.isfinite(y) & np.isfinite(X).all(1) & np.isfinite(w)
    y, X, w = y[m], X[m], w[m]
    if len(y) < X.shape[1] + 10:
        return np.full(X.shape[1], np.nan), np.full(X.shape[1], np.nan), len(y)
    sw = np.sqrt(w)
    Xw, yw = X * sw[:, None], y * sw
    b, *_ = np.linalg.lstsq(Xw, yw, rcond=None)
    e = yw - Xw @ b
    XtX = np.linalg.pinv(Xw.T @ Xw)
    S = (Xw * e[:, None]).T @ (Xw * e[:, None])
    V = XtX @ S @ XtX * len(y) / (len(y) - X.shape[1])
    return b, np.sqrt(np.diag(V)), len(y)


def load(paths):
    cols = (["arm", "start", "seed", "pid", "season", "age", "mp82", "min", "prior_damage", "pos_group", "pf",
             "ast", "tov", "team_games", "ft", "fta", "tp", "tpa"] + [f"r_{k}" for k in AB] + [f"pre_{k}" for k in AB] + [f"d_{k}" for k in AB]
            + [c for c in CH if c != "pf36"])
    cells = ({tuple(map(int, c.split(":"))) for c in os.environ["G9_CELLS"].split(",")} if os.environ.get("G9_CELLS")
             else None)
    parts = []
    for p in paths:
        names = set(pq.read_schema(p).names)
        t = pd.read_parquet(p, columns=[c for c in cols if c in names], filters=[("arm", "in", ARMS)])
        if cells is not None:
            t = t[pd.Series(list(zip(t.start, t.seed)), index=t.index).isin(cells)]
        parts.append(t)
    s = pd.concat(parts, ignore_index=True).drop_duplicates(["arm", "start", "seed", "pid", "season"])
    s["pf36"] = 36 * s.pf / s["min"].where(s["min"] > 0)
    s["key"] = s.arm + "_" + s.start.astype(str) + "_" + s.seed.astype(str) + "_" + s.pid.astype(str)
    s["lg"] = s.arm + "_" + s.start.astype(str) + "_" + s.seed.astype(str) + "_" + s.season.astype(str)
    return s


def nba():
    r = pd.read_parquet(ROOT / "results/pd9u_independent/player_paths/tables/nba_player_years.parquet")
    r = r.copy()
    r["pf36"] = 36 * r.pf / r["min"].where(r["min"] > 0)
    r["arm"], r["key"], r["lg"] = "NBA", r.pid.astype(str), "NBA_" + r.season.astype(str)
    if "mp82" not in r:
        r["mp82"] = r["min"] * 82 / r.team_games
    return r


# ------------------------------------------------------------------------------------------------ A: ratings by age
def rating_tables(s, out):
    g = s[(s.prior_damage == 0) | s.prior_damage.isna()] if "prior_damage" in s else s
    rows = []
    for (arm, age), x in g[g.age.between(19, 38)].groupby(["arm", "age"]):
        for k in AB:
            d = x[f"d_{k}"].dropna()
            if len(d) < 30:
                continue
            rows.append(dict(arm=arm, age=int(age), k=k, mean=d.mean(), sd=d.std(), up3=(d >= 3).mean(),
                             dn3=(d <= -3).mean(), up8=(d >= 8).mean(), n=len(d)))
    A = pd.DataFrame(rows)
    A.to_csv(out / "rating_age.csv", index=False)
    g = g.assign(band=band(g.age))
    rows = []
    for k in SK:
        lev = pd.cut(g[f"pre_{k}"], [-1, 44.5, 59.5, 101], labels=["<45", "45-60", "60+"])
        for (arm, b, lv), d in g.groupby(["arm", "band", lev], observed=True)[f"d_{k}"]:
            d = d.dropna()
            if len(d) >= 30:
                rows.append(dict(arm=arm, band=b, level=lv, k=k, mean=d.mean(), up3=(d >= 3).mean(),
                                 dn3=(d <= -3).mean(), n=len(d)))
    pd.DataFrame(rows).to_csv(out / "rating_level.csv", index=False)
    rows = []
    for (arm, b, pg), x in g.groupby(["arm", "band", "pos_group"], observed=True):
        for k in AB:
            d = x[f"d_{k}"].dropna()
            if len(d) >= 30:
                rows.append(dict(arm=arm, band=b, pos=pg, k=k, mean=d.mean(), n=len(d)))
    pd.DataFrame(rows).to_csv(out / "rating_pos.csv", index=False)
    print("\n== A  mean pure-Growth yearly change by age (non-injured years)")
    for arm in A.arm.unique():
        t = A[A.arm == arm].pivot(index="age", columns="k", values="mean")[AB]
        print(f"\n-- {arm}\n" + t.round(2).to_string())
    print("\n== A  P(+3) by age, skills")
    for arm in A.arm.unique():
        t = A[A.arm == arm].pivot(index="age", columns="k", values="up3")[SK]
        print(f"\n-- {arm}\n" + t.round(2).to_string())


# ------------------------------------------------------------------------------------------------ B: box age curves
def league_relative(d, ch, minw=750):
    d = d.copy()
    for c in ch:
        q = d[(d.mp82 >= minw) & d[c].notna()]
        m = q.groupby("lg").apply(lambda g: np.average(g[c], weights=g.mp82), include_groups=False)
        d[c] = d[c] - d.lg.map(m)
    return d


def box_gaps(s, r, out):
    keep = ["arm", "key", "lg", "season", "age", "mp82"] + CH
    d = pd.concat([r[[c for c in keep if c in r]], s[[c for c in keep if c in s]]], ignore_index=True)
    d = league_relative(d, CH)
    n = d[["key", "season", "mp82"] + CH].assign(season=lambda x: x.season - 1)
    a = d.merge(n, on=["key", "season"], suffixes=("", "_n"))
    a = a[(a.mp82 >= 750) & (a.mp82_n >= 750)]
    a["band"] = band(a.age)
    rows = []
    for c in CH:
        g = a.assign(dc=a[c + "_n"] - a[c]).groupby(["band", "arm"], observed=True).dc.agg(["mean", "std", "size"])
        for b in BL:
            if (b, "NBA") not in g.index:
                continue
            nb = g.loc[(b, "NBA")]
            for arm in ARMS:
                if (b, arm) not in g.index:
                    continue
                x = g.loc[(b, arm)]
                se = float(np.sqrt(x["std"] ** 2 / x["size"] + nb["std"] ** 2 / nb["size"]))
                rows.append(dict(arm=arm, band=b, ch=c, nba=nb["mean"], sim=x["mean"], se=se,
                                 z=(x["mean"] - nb["mean"]) / se, n=x["size"], n_nba=nb["size"]))
    t = pd.DataFrame(rows)
    t.to_csv(out / "box_gaps.csv", index=False)
    print("\n== B  league-relative yearly change, arm vs NBA (z)")
    print(t.pivot_table(index=["ch", "band"], columns="arm", values="z", observed=True).round(1).to_string())
    print("\n== B  the same, values (NBA, arms)")
    v = t.pivot_table(index=["ch", "band"], columns="arm", values="sim", observed=True)
    v.insert(0, "NBA", t.groupby(["ch", "band"]).nba.first())
    print(v.round(3).to_string())
    rms = t[t.band.isin(BL[:5])].groupby("arm").z.apply(lambda q: float(np.sqrt((q ** 2).mean())))
    print("RMS z, 21 channels x bands 19-34:", rms.round(2).to_dict())
    return a


# ------------------------------------------------------------------------------------------------ C: step learning
def classify(d):
    pos = d.clip(lower=0)
    ps = pos.sum()
    net = d.sum()
    if net <= -4:
        return "decline"
    if ps < 4:
        return "stagnant"
    if (d >= 3).sum() >= 4:
        return "continuous"
    if d.max() >= 0.6 * ps and ps >= 6:
        return "step"
    if ((d >= 1) & (d <= 5)).sum() >= 3 and d.max() < 0.5 * ps:
        return "gradual"
    return "mixed"


def steps(s, out):
    g = s[s.age.between(21, 34)].sort_values(["key", "season"])
    g = g[(g.prior_damage == 0) | g.prior_damage.isna()]
    rows, brk = [], []
    for key, x in g.groupby("key"):
        x = x[x.d_oiq.notna()]
        if len(x) < 6:
            continue
        seasons = x.season.to_numpy()
        arm = x.arm.iloc[0]
        D = x[[f"d_{k}" for k in SK]].to_numpy()
        ages = x.age.to_numpy()
        big = (D >= 5).sum(1)
        brk.append(dict(arm=arm, years=len(x), breakouts=int((big >= 4).sum()),
                        quiet=int((np.abs(D) <= 1).all(1).sum())))
        # non-overlapping 6-year windows of consecutive seasons
        i = 0
        while i + 6 <= len(x):
            if seasons[i + 5] - seasons[i] != 5:
                i += 1
                continue
            a0 = ages[i]
            for j, k in enumerate(SK):
                rows.append(dict(arm=arm, k=k, a0=a0, cls=classify(pd.Series(D[i:i + 6, j])),
                                 gain=float(D[i:i + 6, j].sum()), maxyr=float(D[i:i + 6, j].max())))
            i += 6
    T = pd.DataFrame(rows)
    T["start_band"] = pd.cut(T.a0, [20, 23, 26, 29, 34], labels=["21-23", "24-26", "27-29", "30+"])
    T.to_csv(out / "steps.csv", index=False)
    B = pd.DataFrame(brk)
    B.to_csv(out / "breakouts.csv", index=False)
    print("\n== C  6-year skill paths (starting age band x class share), all skills pooled")
    print(pd.crosstab([T.arm, T.start_band], T.cls, normalize="index").round(2).to_string())
    print("\n== C  by skill, starts 24-29")
    u = T[T.start_band.isin(["24-26", "27-29"])]
    print(pd.crosstab([u.arm, u.k], u.cls, normalize="index").round(2).to_string())
    print("\n== C  breakout years (4+ skills +5 at once) per player-year, quiet years (all skills within 1) per player-year")
    print(B.groupby("arm").apply(lambda q: pd.Series({"breakout_rate": q.breakouts.sum() / q.years.sum(),
                                                      "quiet_rate": q.quiet.sum() / q.years.sum(),
                                                      "players": len(q)}), include_groups=False).round(3).to_string())


def box_steps(a_unused, s, r, out):
    """Concentration of 3 yearly changes and persistent-jump rate of box channels, 1000+ minute seasons."""
    chs = ["ast36", "tov100", "drb36", "orb36", "stl36", "blk36", "fts100", "tpar", "tp_pct", "plays36", "pts36", "obpm",
           "dbpm"]
    keep = ["arm", "key", "lg", "season", "age", "mp82"] + chs
    d = pd.concat([r[[c for c in keep if c in r]], s[[c for c in keep if c in s]]], ignore_index=True)
    d = league_relative(d, chs, 1000)
    d = d[d.mp82 >= 1000].sort_values(["key", "season"])
    frames = {k: d[["key", "season"] + chs].assign(season=lambda x, k=k: x.season - k) for k in (1, 2, 3)}
    w = d
    for k in (1, 2, 3):
        w = w.merge(frames[k], on=["key", "season"], suffixes=("", f"_{k}"), how="left")
    w["band"] = band(w.age)
    rows = []
    for c in chs:
        x0, x1, x2, x3 = w[c], w[f"{c}_1"], w[f"{c}_2"], w[f"{c}_3"]
        d1, d2, d3 = x1 - x0, x2 - x1, x3 - x2
        nb_sd = d1[w.arm == "NBA"].std()
        jump = (d1 >= 1.5 * nb_sd) & ((x2 - x0) >= 0.75 * nb_sd)
        ok3 = d1.notna() & d2.notna() & d3.notna()
        ab = pd.concat([d1.abs(), d2.abs(), d3.abs()], axis=1)
        conc = ab.max(axis=1) / ab.sum(axis=1).where(ab.sum(axis=1) > 0)
        ok2 = d1.notna() & x2.notna()
        f = pd.DataFrame({"arm": w.arm, "band": w.band, "conc": conc.where(ok3), "jump": jump.where(ok2).astype(float),
                          "ac": np.nan})
        for (arm, b), q in f.groupby(["arm", "band"], observed=True):
            rows.append(dict(ch=c, arm=arm, band=b, conc=q.conc.mean(), n3=q.conc.notna().sum(),
                             jump=q.jump.mean(), n2=q.jump.notna().sum()))
        # lag-1 autocorrelation of yearly changes (all bands)
        for arm in w.arm.unique():
            m = (w.arm == arm) & d1.notna() & d2.notna()
            rows.append(dict(ch=c, arm=arm, band="all", ac1=float(np.corrcoef(d1[m], d2[m])[0, 1]) if m.sum() > 30 else np.nan))
    T = pd.DataFrame(rows)
    T.to_csv(out / "box_steps.csv", index=False)
    print("\n== C  box view: concentration of 3 yearly changes (1/3 = even, 1 = one year) by channel, bands 23-31")
    u = T[T.band.isin(["23-25", "26-28", "29-31"])]
    print(u.pivot_table(index="ch", columns="arm", values="conc").round(3).to_string())
    print("\n== C  persistent jumps per player-year, bands 23-31")
    print(u.pivot_table(index="ch", columns="arm", values="jump").round(3).to_string())
    print("\n== C  lag-1 autocorrelation of yearly changes")
    print(T[T.band == "all"].pivot_table(index="ch", columns="arm", values="ac1").round(2).to_string())


# ------------------------------------------------------------------------------------------------ D: mechanisms
def spec_tables(s, r, out):
    g = s[((s.prior_damage == 0) | s.prior_damage.isna()) & s.age.between(20, 36)].copy()
    g["band"] = band(g.age)
    own = g[[f"pre_{k}" for k in NONIQ]].mean(axis=1)
    iq = (g.pre_oiq + g.pre_diq) / 2
    rows = []
    for (arm, b), x in g.groupby(["arm", "band"], observed=True):
        o, q = own[x.index], iq[x.index]
        for k in NONIQ:
            X = np.column_stack([np.ones(len(x)), (x[f"pre_{k}"] - o) / 10, (x[f"pre_{k}"] - 50) / 10, (q - 50) / 10])
            b_, se, n = wls(x[f"d_{k}"].to_numpy(float), X, np.ones(len(x)))
            rows.append(dict(arm=arm, band=b, k=k, spec=b_[1], spec_se=se[1], level=b_[2], level_se=se[2],
                             iq=b_[3], iq_se=se[3], n=n))
    T = pd.DataFrame(rows)
    T.to_csv(out / "spec_rating.csv", index=False)
    print("\n== D  rating change per 10 points: own-strength (rating - own mean), absolute level, reading; mean over the 8 skills")
    print(T.groupby(["arm", "band"], observed=True)[["spec", "level", "iq"]].mean().round(2).to_string())
    # mean non-reading change on reading, alone
    rows = []
    for (arm, b), x in g.groupby(["arm", "band"], observed=True):
        y = x[[f"d_{k}" for k in NONIQ]].mean(axis=1).to_numpy(float)
        X = np.column_stack([np.ones(len(x)), (iq[x.index] - 50) / 10, (own[x.index] - 50) / 10])
        b_, se, n = wls(y, X, np.ones(len(x)))
        rows.append(dict(arm=arm, band=b, iq=b_[1], iq_se=se[1], own=b_[2], own_se=se[2], n=n))
    I = pd.DataFrame(rows)
    I.to_csv(out / "iq_rating.csv", index=False)
    print("\n== D  mean non-reading change per 10 reading points (controlling the player's own skill mean)")
    print(I.pivot_table(index="band", columns="arm", values="iq", observed=True).round(2).to_string())
    # specialisation over a career
    sd = g[[f"pre_{k}" for k in NONIQ]].std(axis=1)
    P = g.assign(prof=sd).groupby(["arm", "age"]).prof.mean().unstack(0)
    P.to_csv(out / "profile.csv")
    print("\n== D  within-player sd of the 8 non-reading skills, by age")
    print(P.loc[[a for a in (20, 22, 24, 26, 28, 30, 32, 34) if a in P.index]].round(2).to_string())


def spec_box(s, r, out):
    chs = ["ast36", "tov100", "drb36", "orb36", "stl36", "blk36", "fts100", "tpar", "tp_pct", "plays36", "rim_share",
           "mid_share"]
    keep = ["arm", "key", "lg", "season", "age", "mp82"] + chs + ["obpm", "bpm", "ast", "tov", "pf36", "stl36"]
    keep = list(dict.fromkeys(keep))
    d = pd.concat([r[[c for c in keep if c in r]], s[[c for c in keep if c in s]]], ignore_index=True)
    d["ato"] = np.log((d.ast + 1) / (d.tov + 1))
    d = league_relative(d, chs + ["obpm", "bpm", "ato", "pf36"], 1000)
    d = d[d.mp82 >= 1000]
    n2 = d[["key", "season"] + chs + ["obpm", "bpm"]].assign(season=lambda x: x.season - 2)
    a = d.merge(n2, on=["key", "season"], suffixes=("", "_2"))
    a["band"] = band(a.age)
    rows = []
    for c in chs:
        sdc = a.loc[a.arm == "NBA", c].std()
        for (arm, b), x in a.groupby(["arm", "band"], observed=True):
            X = np.column_stack([np.ones(len(x)), x[c] / sdc])
            b_, se, n = wls((x[f"{c}_2"] - x[c]).to_numpy(float) / sdc, X.astype(float), np.ones(len(x)))
            rows.append(dict(ch=c, arm=arm, band=b, slope=b_[1], se=se[1], n=n))
    T = pd.DataFrame(rows)
    T.to_csv(out / "spec_box.csv", index=False)
    print("\n== D  2-year change of a channel on its own level (both in NBA sd units): -1 = full reversion, 0 = kept")
    print(T[T.band.isin(["23-25", "26-28", "29-31"])].pivot_table(index=["ch", "band"], columns="arm", values="slope",
                                                                   observed=True).round(2).to_string())
    rows = []
    for (arm, b), x in a.groupby(["arm", "band"], observed=True):
        Z = lambda v: (v - v.mean()) / v.std()  # noqa: E731
        X = np.column_stack([np.ones(len(x)), Z(x.ato), Z(x.stl36), Z(x.pf36), Z(x.obpm), Z(x.bpm)])
        for y in ("obpm", "bpm"):
            b_, se, n = wls((x[f"{y}_2"] - x[y]).to_numpy(float), X.astype(float), np.ones(len(x)))
            rows.append(dict(arm=arm, band=b, y=y, ato=b_[1], ato_se=se[1], stl=b_[2], stl_se=se[2], pf=b_[3],
                             pf_se=se[3], n=n))
    I = pd.DataFrame(rows)
    I.to_csv(out / "iq_box.csv", index=False)
    print("\n== D  2-year obpm change per sd of a sense proxy (controls: obpm, bpm)")
    print(I[I.y == "obpm"].pivot_table(index="band", columns="arm", values=["ato", "stl", "pf"], observed=True).round(2).to_string())


def found_box(s, r, out):
    """Foundation, the box test: 2-year change of tpar / tp_pct per NBA sd of FT% (controls: own tpar, tp_pct), and
    of drb36 per sd of blk36 (control drb36), by age band, arm vs NBA (1000+ minutes both seasons).  In the NBA FT%
    predicts the growth of the 3PA share until about 29 and not after: shooting touch turns into range."""
    chs = ["tpar", "tp_pct", "fts100", "drb36", "blk36", "ast36", "stl36"]
    keep = ["arm", "key", "lg", "season", "age", "mp82"] + chs
    d = pd.concat([r[[c for c in keep if c in r]], s[[c for c in keep if c in s]]], ignore_index=True)
    d = league_relative(d, chs, 1000)
    d = d[d.mp82 >= 1000]
    a = d.merge(d[["key", "season"] + chs].assign(season=lambda x: x.season - 2), on=["key", "season"], suffixes=("", "_2"))
    a["band"] = pd.cut(a.age, [18, 23, 26, 29, 33, 38], labels=["19-23", "24-26", "27-29", "30-33", "34-38"])
    sd = {c: a.loc[a.arm == "NBA", c].std() for c in chs}
    tests = [("tpar", ["fts100", "tpar", "tp_pct"]), ("tp_pct", ["fts100", "tp_pct", "tpar"]), ("drb36", ["blk36", "drb36"]),
             ("stl36", ["ast36", "stl36"])]
    rows = []
    for y, ctrl in tests:
        for (arm, b), x in a.groupby(["arm", "band"], observed=True):
            X = np.column_stack([np.ones(len(x))] + [x[c].to_numpy(float) / sd[c] for c in ctrl])
            b_, se, n = wls(((x[y + "_2"] - x[y]) / sd[y]).to_numpy(float), X, np.ones(len(x)))
            rows.append(dict(y=y, x=ctrl[0], arm=arm, band=b, slope=b_[1], se=se[1], n=n))
    T = pd.DataFrame(rows)
    T.to_csv(out / "found_box.csv", index=False)
    print("\n== D  foundation: 2-year change of y (NBA sd) per NBA sd of x, own level controlled")
    print(T.pivot_table(index=["y", "x", "band"], columns="arm", values="slope", observed=True).round(3).to_string())


def main(out_dir, paths):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 60)
    pd.set_option("display.max_rows", 2000)
    s = load(paths)
    r = nba()
    print("rows", s.groupby("arm").size().to_dict(), "NBA", len(r), "seasons", r.season.min(), r.season.max())
    only = os.environ.get("G9_PARTS", "A,B,C,D").split(",")
    if "A" in only:
        rating_tables(s, out)
    a = box_gaps(s, r, out) if "B" in only else None
    if "C" in only:
        steps(s, out)
        box_steps(a, s, r, out)
    if "D" in only:
        spec_tables(s, r, out)
        spec_box(s, r, out)
        found_box(s, r, out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
