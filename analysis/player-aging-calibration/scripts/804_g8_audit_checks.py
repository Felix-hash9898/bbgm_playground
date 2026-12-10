"""Growth G8, study 804: the PD9U independent audits' acceptance checks (results/pd9u_independent/AUDIT.md and
player_paths/PLAYER_PATH_AUDIT.md), re-measured on one basis for the native arms OLD, PD9U, R8L and the G8 candidates
on the 18 cells 2011/2016/2018 x seeds 11 29 47 63 71 89, against the real NBA where the audit had a real comparison.

  rate15        mean pure-Growth change (d_*, no permanent damage, not locked) of all 15 ratings at 21-23, 24-27, 32-35
  vol8_<age>    share of pure-Growth events at age a (22-31) with ins, dnk, fg or drb moving 8+ either way (audit P1:
                PD9U 33.5% at 27 -> 6.1% at 28, OLD flat)
  fg8_keep      fg falls 8+ at 24-27; share still down at least half of it two seasons later (PD9U 70.3%)
  fg8_rise_keep fg rises 8+ at 24-27; share keeping at least half two seasons later (PD9U 85.0%)
  pair4_<a>_<b> correlation of a player's 4-year changes from 24-27 (PD9U dnk-ins .54, fg-tp .38, pss-drb .07,
                oiq-diq .06; OLD ~.9)
  vet_ft_<band> share of two-season windows (t, t+1) -> (t+3, t+4), 250+ FTA in each, start age 29-31 / 32-34, whose
                FT% falls 5+ points net of the league change (audit P2: NBA 12.1 / 9.4, OLD 11.0 / 8.9, PD9U 23.4 / 24.9)
  vet_3p        32-34-year-olds with 750+ minutes at t and t+3: mean change of 3PA share, net of the league change of
                regulars (audit: PD9U -4.3..-6.6 points, OLD -1.7..-3.2, NBA 2010s-2020s +4.9 / +5.7)
  young_3p_corr 19-23 with 1000+ minutes at t and t+3: corr of the change in finishing plays per 36 with the change in
                3PA share (audit: NBA -.20, OLD +.48..+.65, PD9U +.12..+.30)
  class5_min    the opening's own draft class (draft year = opening year): mean 82-game minutes over its first five
                seasons, all picks (audit: OLD 4300/3624/3563, PD9U 3294/2560/2417, NBA 3562/3330/3128)
  class5_never  share of that class never reaching 750 minutes in those five seasons (2018: NBA 50%, OLD 49.5%, PD9U 64.6%)
  keep3_<a> / exit3_<a>  1500-minute players at ages a..a+2: share with 1500+ / under 500 minutes three seasons later
  share_<a>_<b> minute share of ages a-b
  young_hold    players <= 23 with 500+ minutes in the opening season: share with 750+ minutes in season 10 (2011,
                2016) or 8 (2018) (audit: NBA 42/52/59%, OLD 56/54/59%, PD9U 81/68/79%)
  u22_share / o35_share  share of league minutes at age <= 22 / >= 35
  pot_exceed29  first POT read at 19-22; share of players seen at 29 whose OVR at 29 exceeds it (audit ~27% both)
usage: 804_g8_audit_checks.py OUT_CSV PANEL...   (G8_ARMS default OLD,PD9U,R8L,PX8d,PX8h)
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ARMS = os.environ.get("G8_ARMS", "OLD,PD9U,R8L,PX8d,PX8h").split(",")
CELLS = {(y, y * 100 + s) for y in (2011, 2016, 2018) for s in (11, 29, 47, 63, 71, 89)}
AB = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
COLS = (["arm", "start", "seed", "pid", "draft_year", "season", "age", "min", "mp82", "fga", "fta", "ft", "tov", "tpa",
         "ovr", "pot", "prior_damage", "locked", "round", "last_team"] + [f"r_{k}" for k in AB] + [f"d_{k}" for k in AB])


def load(paths):
    parts = []
    for p in paths:
        t = pd.read_parquet(p, columns=COLS, filters=[("arm", "in", ARMS)])
        t = t[pd.Series(list(zip(t.start, t.seed)), index=t.index).isin(CELLS)]
        parts.append(t)
    s = pd.concat(parts, ignore_index=True).drop_duplicates(["arm", "start", "seed", "pid", "season"])
    s["cell"] = s.arm + "_" + s.start.astype(str) + "_" + s.seed.astype(str)
    return s


def nba():
    r = pd.read_parquet(ROOT / "data/nba_player_seasons.parquet")
    g = r.groupby(["slug", "season"], as_index=False).agg(
        age=("age", "first"), min=("min", "sum"), fga=("fga", "sum"), fta=("fta", "sum"), ft=("ft", "sum"),
        tov=("tov", "sum"), tpa=("tpa", "sum"), team_games=("team_games", "max"), draft_year=("draftYear", "first"))
    g["mp82"] = g["min"] * 82 / g.groupby("season").team_games.transform("max")
    g["pid"], g["arm"] = g.slug, "NBA"
    return g


def later(d, keys, k, cols):
    """Columns `cols` of the same player k seasons later, aligned to d's rows."""
    f = d[keys + ["pid", "season"] + cols].copy()
    f["season"] -= k
    return d[keys + ["pid", "season"]].merge(f, how="left", on=keys + ["pid", "season"])[cols].set_axis(d.index)


def box_measures(d, keys):
    """Audit box measures for one league (sim cell or NBA era block); d has one row per player-season."""
    out = {}
    d = d.copy()
    d["ftp"] = d.ft / d.fta.where(d.fta > 0)
    d["tpar"] = d.tpa / d.fga.where(d.fga > 0)
    d["plays36"] = (d.fga + .44 * d.fta + d.tov) * 36 / d["min"].where(d["min"] > 0)
    # league reference changes (regulars)
    reg = d[d.mp82 >= 750]
    lg_tpar = reg.groupby(keys + ["season"]).apply(lambda q: q.tpa.sum() / max(q.fga.sum(), 1)).rename("lg_tpar")
    lg_ft = d.groupby(keys + ["season"]).apply(lambda q: q.ft.sum() / max(q.fta.sum(), 1)).rename("lg_ft")
    d = d.join(lg_tpar, on=keys + ["season"]).join(lg_ft, on=keys + ["season"])
    # P2 veteran FT windows
    w = d[keys + ["pid", "season", "ft", "fta", "lg_ft"]].copy()
    n1 = later(d, keys, 1, ["ft", "fta", "lg_ft"])
    w["A_ft"], w["A_fta"], w["A_lg"] = w.ft + n1.ft, w.fta + n1.fta, (w.lg_ft + n1.lg_ft) / 2
    n3, n4 = later(d, keys, 3, ["ft", "fta", "lg_ft"]), later(d, keys, 4, ["ft", "fta", "lg_ft"])
    w["B_ft"], w["B_fta"], w["B_lg"] = n3.ft + n4.ft, n3.fta + n4.fta, (n3.lg_ft + n4.lg_ft) / 2
    ok = (w.A_fta >= 250) & (w.B_fta >= 250)
    chg = (w.B_ft / w.B_fta - w.A_ft / w.A_fta) - (w.B_lg - w.A_lg)
    for lo, hi in ((29, 31), (32, 34)):
        s = ok & d.age.between(lo, hi)
        out[f"vet_ft_{lo}_{hi}"] = (chg[s] <= -.05).mean() if s.sum() >= 5 else np.nan
        out[f"vet_ft_{lo}_{hi}_n"] = int(s.sum())
    # veteran 3P role
    n3b = later(d, keys, 3, ["mp82", "tpar", "lg_tpar"])
    s = d.age.between(32, 34) & (d.mp82 >= 750) & (n3b.mp82 >= 750) & d.tpar.notna() & n3b.tpar.notna()
    out["vet_3p"] = ((n3b.tpar - d.tpar) - (n3b.lg_tpar - d.lg_tpar))[s].mean() * 100 if s.sum() >= 5 else np.nan
    out["vet_3p_n"] = int(s.sum())
    # young finishing vs 3PA share
    n3c = later(d, keys, 3, ["min", "plays36", "tpar"])
    s = d.age.between(19, 23) & (d["min"] >= 1000) & (n3c["min"] >= 1000)
    a, b = (n3c.plays36 - d.plays36)[s], (n3c.tpar - d.tpar)[s]
    out["young_3p_corr"] = a.corr(b) if s.sum() >= 10 else np.nan
    # 3-season retention of 1500-minute players by age (keep3: 1500+ again, exit3: under 500), within observed years
    n3k = later(d, keys, 3, ["mp82"]).mp82.fillna(0)
    last = d.groupby(keys).season.transform("max")
    for lo, hi in ((21, 23), (24, 26), (27, 29), (30, 32), (33, 35)):
        s = (d.mp82 >= 1500) & d.age.between(lo, hi) & (d.season + 3 <= last)
        out[f"keep3_{lo}"] = (n3k[s] >= 1500).mean() if s.sum() >= 5 else np.nan
        out[f"exit3_{lo}"] = (n3k[s] < 500).mean() if s.sum() >= 5 else np.nan
    # age structure
    tot = d.groupby(keys).mp82.sum()
    for lo, hi in ((23, 26), (27, 30), (31, 34)):
        out[f"share_{lo}_{hi}"] = (d[d.age.between(lo, hi)].groupby(keys).mp82.sum() / tot).mean()
    out["u22_share"] = (d[d.age <= 22].groupby(keys).mp82.sum() / tot).mean()
    out["o35_share"] = (d[d.age >= 35].groupby(keys).mp82.sum() / tot).mean()
    return out


def cohort_measures(d, S, horizon):
    out = {}
    cls = d[d.draft_year == S]
    first5 = cls[(cls.season > S) & (cls.season <= S + 5)]
    per = first5.groupby("pid").mp82.agg(["sum", "max"]).reindex(cls.pid.unique()).fillna(0)
    out["class5_min"] = per["sum"].mean()
    out["class5_never"] = (per["max"] < 750).mean()
    y0 = d[(d.season == S) & (d.age <= 23) & (d.mp82 >= 500)].pid.unique()
    end = d[(d.season == S + horizon - 1) & (d.mp82 >= 750)].pid
    out["young_hold"] = np.isin(y0, end).mean() if len(y0) else np.nan
    return out


def rating_measures(s):
    out = {}
    pure = s[(~s.prior_damage.astype(bool)) & (~s.locked.astype(bool)) & s.d_ins.notna()]
    for lo, hi in ((21, 23), (24, 27), (32, 35)):
        q = pure[pure.age.between(lo, hi)]
        for k in AB:
            out[f"rate_{k}_{lo}_{hi}"] = q[f"d_{k}"].mean()
    big = (pure[["d_ins", "d_dnk", "d_fg", "d_drb"]].abs() >= 8).any(axis=1)
    for a in range(22, 32):
        m = pure.age == a
        out[f"vol8_{a}"] = big[m].mean()
    # fg 8+ moves at 24-27 and their state two seasons later
    keys = ["cell"]
    r2 = later(s, keys, 2, ["r_fg"])
    base = s.r_fg - s.d_fg  # rating before the move
    for name, sel, sign in (("fg8_keep", pure.index[(pure.d_fg <= -8) & pure.age.between(24, 27)], -1),
                            ("fg8_rise_keep", pure.index[(pure.d_fg >= 8) & pure.age.between(24, 27)], 1)):
        mv = s.loc[sel, "d_fg"]
        after = r2.loc[sel, "r_fg"] - base.loc[sel]
        ok = after.notna()
        out[name] = ((sign * after[ok]) >= (sign * mv[ok]) / 2).mean() if ok.sum() >= 5 else np.nan
        out[name + "_n"] = int(ok.sum())
    # 4-year change correlations from 24-27
    r4 = later(s, keys, 4, [f"r_{k}" for k in AB])
    sel = s.age.between(24, 27) & r4.r_ins.notna() & s.r_ins.notna()
    ch = {k: (r4[f"r_{k}"] - s[f"r_{k}"])[sel] for k in AB}
    for a, b in (("dnk", "ins"), ("fg", "tp"), ("pss", "drb"), ("oiq", "diq"), ("spd", "jmp"), ("ft", "tp")):
        out[f"pair4_{a}_{b}"] = ch[a].corr(ch[b])
    # rookie-season standing of first-round picks: their own OVR (first row from their rookie season), the OVR of their
    # team's 8th best player that season, and the gap (incumbent strength is what Growth of older players changes)
    rook = s[(s["round"] == 1) & (s.season == s.draft_year + 1) & s.last_team.notna()]
    team = s[(s.mp82 > 0) & s.last_team.notna()]
    eighth = team.sort_values("ovr", ascending=False).groupby(["cell", "season", "last_team"]).ovr.nth(7)
    eighth = team.loc[eighth.index].set_index(["cell", "season", "last_team"]).ovr.rename("o8")
    j = rook.join(eighth, on=["cell", "season", "last_team"])
    out["rook_ovr_1st"] = j.ovr.mean()
    out["team8_ovr"] = eighth.mean()
    out["rook_gap_1st"] = (j.ovr - j.o8).median()
    out["rook_above8_1st"] = (j.ovr >= j.o8).mean()
    # POT
    first = s[s.age.between(19, 22) & s.pot.notna()].sort_values("season").groupby(["cell", "pid"]).pot.first()
    at29 = s[s.age == 29].groupby(["cell", "pid"]).ovr.max()
    j = pd.concat([first.rename("p"), at29.rename("o")], axis=1).dropna()
    out["pot_exceed29"] = (j.o > j.p).mean() if len(j) else np.nan
    return out


def main(out_csv, paths):
    s = load(paths)
    rows = []
    for arm, a in s.groupby("arm"):
        r = {"arm": arm, "cells": a.cell.nunique()}
        r.update(rating_measures(a))
        cells = []
        for cell, c in a.groupby("cell"):
            S = int(c.start.iloc[0])
            m = box_measures(c, ["cell"])
            m.update(cohort_measures(c, S, 10 if S in (2011, 2016) else 8))
            m["start"] = S
            cells.append(m)
        C = pd.DataFrame(cells)
        for col in C.columns.drop("start"):
            r[col] = C[col].mean()
        for S, cs in C.groupby("start"):  # per-opening values the audit reports
            for col in ("class5_min", "class5_never", "young_hold", "vet_3p"):
                r[f"{col}_{S}"] = cs[col].mean()
        rows.append(r)
    # NBA: draft classes and young holders of the three openings; windows starting 2010-2022 for the box measures
    g = nba()
    r = {"arm": "NBA", "cells": 3}
    for S in (2011, 2016, 2018):
        m = cohort_measures(g, S, 10 if S in (2011, 2016) else 8)
        for col, v in m.items():
            r[f"{col}_{S}"] = v
    for col in ("class5_min", "class5_never", "young_hold"):
        r[col] = np.mean([r[f"{col}_{S}"] for S in (2011, 2016, 2018)])
    blk = []
    for S in (2010, 2014, 2018):
        w = g[g.season.between(S, S + 9)].copy()
        w["cell"] = f"NBA_{S}"
        blk.append(box_measures(w, ["cell"]))
    B = pd.DataFrame(blk)
    for col in B.columns:
        r[col] = B[col].mean()
    rows.append(r)
    T = pd.DataFrame(rows).set_index("arm").T
    T.to_csv(out_csv)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 400)
    print(T.round(3).to_string())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
