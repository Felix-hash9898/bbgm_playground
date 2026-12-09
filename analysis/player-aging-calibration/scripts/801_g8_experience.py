"""Growth G8, study 1: one player-experience scorecard for every arm (runs in GitHub Actions).

usage: 801_g8_experience.py OUT_CSV PANEL [PANEL ...]
Each PANEL is a native player-season parquet of the shared audit schema (this study's panels and the Codex archives).
Rows are de-duplicated on (arm, start, seed, pid, season); arms are kept as named.  A cell is (arm, start, seed): ten
seasons from `start`.  NBA windows are ten seasons from 1990, 1994, ..., 2014.  Every measure is computed per cell (or
window) and reported as the mean and the standard error across cells.  Seasons count when mp82 >= 1000 ("regular")
unless noted; BPM z is standardized within each league-season over regulars.

Dimensions (the user's eight) and measures; "sim" marks measures that need ratings (no NBA value):
  young   rookie_min_1st      median rookie-season minutes (mp82) of first-round picks
          bust_1st            first-round picks with no 1000-minute season in their first four
          starter_1st         first-round picks with a 2000-minute season in their first four
          star_top5 / star_late   picks 1-5 / 15+ (2nd round included) with a 1000-minute season of z >= 2 in their first six
          ovr4_sd_1st (sim)   sd of a first-rounder's OVR change from rookie season to season 4; ovr4_med_1st median
  identity profile_div (sim)  21-23-year-olds: sd across the 10 skills of their 4-year change net of their mean change
          style_ratio          sd of 4-season change of tpar, ftr, ast36, tpa36, fta36 (regular at both ends, start 22-29)
                               relative to the NBA, averaged over the channels
  reliable skill_drop5 (sim)   player-seasons at 21-30 (500+ minutes the year before) with any skill down 5+ in a year
          skill_loss3y (sim)   players 21-27 with any skill down 8+ over three seasons
          ft_keep              FT >= .80 (100+ FTA) shooters still >= .80 four seasons later
  mature  late_rise            regulars with mean z >= 1 at 24-25 whose best z at 26-29 is 1 higher
          ovr_rise6 (sim)      players 25-27 whose OVR rises 6+ within four seasons
  physical phys_drop4 (sim)    player-seasons at <= 30 with any of stre spd jmp endu down 4+ in a year
          athl_30_33 (sim)     mean yearly spd + jmp change at 30-33
  veteran vet_stay             33-35-year-olds with 1800+ minutes still playing 750+ three seasons later
          vet_bpm_chg          mean yearly BPM change at 32-35 (750+ minutes both seasons)
          min_share_33         share of league minutes played at 33+
  gm      pot_corr (sim)       corr(POT at 20-21, best OVR at 25-27)
          pot_exceed (sim)     share whose best OVR by 27 exceeds that POT
          pick_value           Spearman corr(pick, best 1000-minute z within six seasons; none = last), all drafted players
  league  min_share_23         share of league minutes played at <= 23
          age_min              minute-weighted mean age
          ovr70_early / ovr70_late (sim)  players with OVR >= 70 per season, seasons 1-3 / 8-10; ovr60_late
          team_sd_late (sim)   sd across teams of the mean OVR of their top 8 by minutes, seasons 8-10
          top_z                best z per league-season; bpm_max_late best BPM (1000+ min) per season, seasons 8-10
          ovr80_late / ovr_max_late (sim)  players with OVR >= 80 per season and the best OVR, seasons 8-10
  runaway jump_p99 / jump15 (sim)  99th percentile of a player-season's largest one-year skill gain; share >= 15
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SK = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
PH = ["stre", "spd", "jmp", "endu"]
COLS = ["arm", "start", "seed", "pid", "season", "age", "min", "mp82", "ovr", "pot", "bpm", "draft_year", "pick", "round",
        "last_team", "tpar", "ftr", "ast36", "tpa36", "fta36", "ft_pct", "fta"] + [f"r_{k}" for k in SK + PH]


def load_sim(paths):
    parts = []
    for p in paths:
        parts.append(pd.read_parquet(p, columns=COLS))
    s = pd.concat(parts, ignore_index=True).drop_duplicates(["arm", "start", "seed", "pid", "season"])
    cells = os.environ.get("G8_CELLS")  # optional "start:seed,..." filter, so arms are compared on the same cells
    if cells:
        keep = {tuple(int(v) for v in c.split(":")) for c in cells.split(",")}
        s = s[pd.Series(list(zip(s.start, s.seed)), index=s.index).isin(keep)]
    arms = os.environ.get("G8_ARMS")
    if arms:
        s = s[s.arm.isin(arms.split(","))]
    s["cell"] = s.arm + "_" + s.start.astype(str) + "_" + s.seed.astype(str)
    s["S"] = s.start
    return s


def load_nba():
    r = pd.read_parquet(ROOT / "data/nba_player_seasons.parquet")
    r = r[r.season >= 1988]
    g = r.groupby(["slug", "season"], as_index=False).agg(
        age=("age", "first"), min=("min", "sum"), bpm=("bpm", "mean"), team_games=("team_games", "max"),
        draft_year=("draftYear", "first"), pick=("draftPick", "first"), round=("draftRound", "first"),
        tpa=("tpa", "sum"), fta=("fta", "sum"), ft=("ft", "sum"), fga=("fga", "sum"), ast=("ast", "sum"))
    g["mp82"] = g["min"] * 82 / g.groupby("season").team_games.transform("max")
    m36 = 36 / g["min"].clip(lower=1)
    g["tpa36"], g["fta36"], g["ast36"] = g.tpa * m36, g.fta * m36, g.ast * m36
    g["tpar"] = g.tpa / g.fga.replace(0, np.nan)
    g["ftr"] = g.fta / g.fga.replace(0, np.nan)
    g["ft_pct"] = g.ft / g.fta.replace(0, np.nan)
    g["pid"] = g.slug
    g["arm"] = "NBA"
    rows = []
    for S in range(1990, 2015, 4):
        w = g[g.season.between(S, S + 9)].copy()
        w["cell"], w["S"] = f"NBA_{S}", S
        rows.append(w)
    return pd.concat(rows, ignore_index=True)


def zscore(d):
    reg = d[d.mp82 >= 1000]
    st = reg.groupby(["cell", "season"]).bpm.agg(["mean", "std"])
    d = d.join(st, on=["cell", "season"])
    d["z"] = (d.bpm - d["mean"]) / d["std"]
    return d.drop(columns=["mean", "std"])


def nxt(d, col, k):
    """Value of `col` for the same player k seasons later (NaN if absent)."""
    key = d[["cell", "pid", "season", col]].copy()
    key["season"] -= k
    return d[["cell", "pid", "season"]].merge(key, how="left", on=["cell", "pid", "season"])[col].to_numpy()


def cell_measures(x, sim):
    out = {}
    S = int(x.S.iloc[0])
    reg = x[x.mp82 >= 1000]
    # ---- young: drafted in S..S+5, rookie season draft_year + 1
    dr = x[x.draft_year.between(S, S + 5) & (x["round"] >= 1) & (x.pick >= 1)]
    yrs = dr.season - dr.draft_year
    first = dr[dr["round"] == 1]
    pl = first.groupby("pid")
    rook = first[first.season == first.draft_year + 1]
    out["rookie_min_1st"] = rook.mp82.fillna(0).median() if len(rook) else np.nan
    f4 = first[(first.season - first.draft_year).between(1, 4)].groupby("pid").mp82.max().reindex(pl.size().index).fillna(0)
    out["bust_1st"] = (f4 < 1000).mean()
    out["starter_1st"] = (f4 >= 2000).mean()
    # best z among seasons of 1000+ minutes only: low-minute BPM is noise (sim BPM of a 100-minute season can be +10)
    six = dr[yrs.between(1, 6)].assign(z=lambda q: q.z.where(q.mp82 >= 1000)).groupby("pid").agg(
        z=("z", "max"), pick=("pick", "first"), rnd=("round", "first"))
    allp = dr.groupby("pid").agg(pick=("pick", "first"), rnd=("round", "first"))
    six = six.reindex(allp.index)
    six["pick"], six["rnd"] = allp.pick, allp.rnd
    ov = (six.rnd - 1) * 30 + six.pick
    out["star_top5"] = (six.z[ov <= 5] >= 2).mean()
    out["star_late"] = (six.z[ov >= 15] >= 2).mean()
    # rank correlation of overall pick with best regular-season z; never a regular ranks last
    out["pick_value"] = pd.Series(ov.to_numpy()).corr(pd.Series(six.z.fillna(-99).to_numpy()), method="spearman") if len(six) > 10 else np.nan
    if sim:
        o = first.pivot_table(index="pid", columns=first.season - first.draft_year, values="ovr")
        if 1 in o and 4 in o:
            ch = (o[4] - o[1]).dropna()
            out["ovr4_sd_1st"], out["ovr4_med_1st"] = ch.std(), ch.median()
    # ---- identity
    if sim:
        a = x[x.age.between(21, 23)][["cell", "pid", "season"] + [f"r_{k}" for k in SK]]
        b = a[["cell", "pid", "season"]].copy()
        later = x[["cell", "pid", "season"] + [f"r_{k}" for k in SK]].copy()
        later["season"] -= 4
        m = a.merge(later, on=["cell", "pid", "season"], suffixes=("", "_4")).dropna()
        if len(m):
            ch = np.stack([m[f"r_{k}_4"] - m[f"r_{k}"] for k in SK], 1)
            out["profile_div"] = np.std(ch - ch.mean(1, keepdims=True), axis=1).mean()
        del b
    st = {}
    base = x[(x.mp82 >= 1000) & x.age.between(22, 29)]
    for c in ["tpar", "ftr", "ast36", "tpa36", "fta36"]:
        v4 = nxt(x, c, 4)
        m4 = nxt(x, "mp82", 4)
        sel = (x.mp82 >= 1000).to_numpy() & x.age.between(22, 29).to_numpy() & (m4 >= 1000)
        st[c] = np.nanstd(v4[sel] - x[c].to_numpy()[sel]) if sel.sum() > 20 else np.nan
    del base
    out.update({f"style_sd_{c}": v for c, v in st.items()})
    # ---- reliability
    if sim:
        prevmin = nxt(x, "mp82", -1)
        sel = x.age.between(21, 30).to_numpy() & (prevmin >= 500)
        drop = np.zeros(len(x), bool)
        for k in SK:
            pv = nxt(x, f"r_{k}", -1)
            drop |= (x[f"r_{k}"].to_numpy() - pv) <= -5
        out["skill_drop5"] = drop[sel].mean() if sel.sum() else np.nan
        # runaway learning: largest one-year gain of any skill per player-season (players who played the year before)
        gain = np.full(len(x), -np.inf)
        for k in SK:
            gain = np.fmax(gain, x[f"r_{k}"].to_numpy() - nxt(x, f"r_{k}", -1))
        ok = np.isfinite(gain) & (prevmin > 0)
        out["jump_p99"] = np.quantile(gain[ok], .99) if ok.sum() else np.nan
        out["jump15"] = (gain[ok] >= 15).mean() if ok.sum() else np.nan
        sel3 = x.age.between(21, 27).to_numpy()
        loss = np.zeros(len(x), bool)
        has = np.zeros(len(x), bool)
        for k in SK:
            v3 = nxt(x, f"r_{k}", 3)
            loss |= (v3 - x[f"r_{k}"].to_numpy()) <= -8
            has |= ~np.isnan(v3)
        out["skill_loss3y"] = loss[sel3 & has].mean() if (sel3 & has).sum() else np.nan
    f4 = nxt(x, "ft_pct", 4)
    a4 = nxt(x, "fta", 4)
    sel = (x.fta >= 100).to_numpy() & (x.ft_pct >= .8).to_numpy() & (a4 >= 100)
    out["ft_keep"] = (f4[sel] >= .8).mean() if sel.sum() > 5 else np.nan
    # ---- mature
    b = reg[reg.age.between(24, 25)].groupby("pid").z.mean()
    l = reg[reg.age.between(26, 29)].groupby("pid").z.max()
    c = pd.concat([b.rename("b"), l.rename("l")], axis=1, join="inner")
    c = c[c.b >= 1]
    out["late_rise"] = (c.l >= c.b + 1).mean() if len(c) else np.nan
    if sim:
        o4 = nxt(x, "ovr", 4)
        sel = x.age.between(25, 27).to_numpy() & ~np.isnan(o4) & (x.mp82 >= 500).to_numpy()
        out["ovr_rise6"] = ((o4 - x.ovr.to_numpy())[sel] >= 6).mean()
        # ---- physical
        sel = (x.age <= 30).to_numpy()
        d4 = np.zeros(len(x), bool)
        has = np.zeros(len(x), bool)
        for k in PH:
            pv = nxt(x, f"r_{k}", -1)
            d4 |= (x[f"r_{k}"].to_numpy() - pv) <= -4
            has |= ~np.isnan(pv)
        out["phys_drop4"] = d4[sel & has].mean()
        sp = nxt(x, "r_spd", 1) - x.r_spd.to_numpy() + nxt(x, "r_jmp", 1) - x.r_jmp.to_numpy()
        sel = x.age.between(30, 33).to_numpy() & ~np.isnan(sp)
        out["athl_30_33"] = sp[sel].mean()
    # ---- veterans
    m3 = nxt(x, "mp82", 3)
    sel = x.age.between(33, 35).to_numpy() & (x.mp82 >= 1800).to_numpy() & (x.season <= S + 6).to_numpy()
    out["vet_stay"] = (np.nan_to_num(m3[sel]) >= 750).mean() if sel.sum() > 3 else np.nan
    b1 = nxt(x, "bpm", 1)
    mm = nxt(x, "mp82", 1)
    sel = x.age.between(32, 35).to_numpy() & (x.mp82 >= 750).to_numpy() & (mm >= 750)
    out["vet_bpm_chg"] = np.nanmean(b1[sel] - x.bpm.to_numpy()[sel]) if sel.sum() > 10 else np.nan
    tm = x["min"].clip(lower=0).sum()
    out["min_share_33"] = x.loc[x.age >= 33, "min"].clip(lower=0).sum() / tm
    out["min_share_23"] = x.loc[x.age <= 23, "min"].clip(lower=0).sum() / tm
    out["age_min"] = (x.age * x["min"].clip(lower=0)).sum() / tm
    # ---- GM / POT
    if sim:
        p = x[x.age.between(20, 21)].sort_values("season").groupby("pid").pot.first()
        best = x[x.age.between(25, 27)].groupby("pid").ovr.max()
        b27 = x[x.age <= 27].groupby("pid").ovr.max()
        j = pd.concat([p.rename("p"), best.rename("b"), b27.rename("b27")], axis=1).dropna()
        out["pot_corr"] = j.p.corr(j.b) if len(j) > 10 else np.nan
        out["pot_exceed"] = (j.b27 > j.p).mean() if len(j) > 10 else np.nan
        # ---- league
        per = x[x.mp82 > 0].groupby("season").ovr.apply(lambda v: (v >= 70).sum())
        per60 = x[x.mp82 > 0].groupby("season").ovr.apply(lambda v: (v >= 60).sum())
        out["ovr70_early"] = per[per.index <= S + 2].mean()
        out["ovr70_late"] = per[per.index >= S + 7].mean()
        out["ovr60_late"] = per60[per60.index >= S + 7].mean()
        out["ovr80_late"] = x[(x.mp82 > 0) & (x.season >= S + 7)].groupby("season").ovr.apply(lambda v: (v >= 80).sum()).mean()
        out["ovr_max_late"] = x[(x.mp82 > 0) & (x.season >= S + 7)].groupby("season").ovr.max().mean()
        early = x[(x.season <= S + 2) & x.last_team.notna() & (x.mp82 > 0)]
        top8e = early.sort_values("mp82", ascending=False).groupby(["season", "last_team"]).head(8)
        out["team_sd_early"] = top8e.groupby(["season", "last_team"]).ovr.mean().groupby("season").std().mean()
        late = x[(x.season >= S + 7) & x.last_team.notna() & (x.mp82 > 0)]
        top8 = late.sort_values("mp82", ascending=False).groupby(["season", "last_team"]).head(8)
        out["team_sd_late"] = top8.groupby(["season", "last_team"]).ovr.mean().groupby("season").std().mean()
    out["top_z"] = reg.groupby("season").z.max().mean()
    out["bpm_max_late"] = reg[reg.season >= S + 7].groupby("season").bpm.max().mean()
    return out


def main(out, panels):
    sim = zscore(load_sim(panels))
    nba = zscore(load_nba())
    rows = []
    for d, is_sim in ((sim, True), (nba, False)):
        for cell, x in d.groupby("cell"):
            r = cell_measures(x.sort_values(["pid", "season"]).reset_index(drop=True), is_sim)
            r.update({"arm": x.arm.iloc[0], "cell": cell})
            rows.append(r)
    C = pd.DataFrame(rows)
    nb = C[C.arm == "NBA"]
    sty = [c for c in C.columns if c.startswith("style_sd_")]
    for c in sty:  # per channel ratio to the NBA mean, then the mean over channels
        C[c.replace("style_sd_", "styler_")] = C[c] / nb[c].mean()
    C["style_ratio"] = C[[c.replace("style_sd_", "styler_") for c in sty]].mean(axis=1)
    C.to_csv(out.replace(".csv", "_cells.csv"), index=False)
    meas = [c for c in C.columns if c not in ("arm", "cell")]
    agg = C.groupby("arm")[meas].agg(["mean", "sem", "count"])
    T = pd.DataFrame({(m, s): agg[(m, s)] for m in meas for s in ("mean", "sem", "count")}).T
    T.to_csv(out)
    pd.set_option("display.width", 250)
    print(C.groupby("arm")[meas].mean().T.round(3).to_string())
    print(C.groupby("arm")[meas].sem().T.round(3).to_string())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
