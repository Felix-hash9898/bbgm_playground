"""Growth G9, study 816: does development differ by player type, in the NBA and in each arm?

Simulated ratings develop the same way for guards, wings and bigs (810 rating_pos).  The NBA box age curves differ
by position (guards lose assists late, bigs lose blocks from 23).  Question: does GameSim already turn the
position-blind rating paths into the NBA's position-specific box changes, or is a type-dependent development
term missing?

For each channel, age band and position group: mean league-relative yearly change (both seasons 750+ minutes
per 82 games), arm and NBA.  The position-specific part is that mean minus the band's all-position mean; the
gap between arm and NBA in that part, in combined SE, is the type-specific miss (the overall age curve, already
studied in 810 B, cancels).
usage: 816_g9_position.py OUT_DIR PANEL...   (env G9_ARMS, G9_CELLS as study 810)
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
_s = importlib.util.spec_from_file_location("s810", HERE / "810_g9_skill_audit.py")
s810 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(s810)
CH = ["ast36", "tov100", "drb36", "orb36", "blk36", "stl36", "tpar", "rim_share", "ftr", "pts36", "obpm", "dbpm"]


def nba_pos(r):
    p0 = r.pos.astype(str).str.split("-").str[0]
    return np.where(p0.isin(["PG", "SG", "G"]), "guard", np.where(p0.isin(["SF", "GF", "F"]), "wing", "big"))


def main(out, paths):
    out.mkdir(parents=True, exist_ok=True)
    s = s810.load(paths)
    r = s810.nba()
    r["pos_group"] = nba_pos(r)
    keep = ["arm", "key", "lg", "season", "age", "mp82", "pos_group"] + CH
    d = pd.concat([r[[c for c in keep if c in r]], s[[c for c in keep if c in s]]], ignore_index=True)
    d = s810.league_relative(d, CH)
    n = d[["key", "season", "mp82"] + CH].assign(season=lambda x: x.season - 1)
    a = d.merge(n, on=["key", "season"], suffixes=("", "_n"))
    a = a[(a.mp82 >= 750) & (a.mp82_n >= 750)].copy()
    a["band"] = s810.band(a.age)
    rows = []
    for c in CH:
        a["dc"] = a[c + "_n"] - a[c]
        g = a.groupby(["arm", "band", "pos_group"], observed=True).dc.agg(["mean", "sem", "size"]).reset_index()
        allpos = a.groupby(["arm", "band"], observed=True).dc.mean().rename("band_mean").reset_index()
        g = g.merge(allpos, on=["arm", "band"])
        g["spec"] = g["mean"] - g.band_mean
        g["ch"] = c
        rows.append(g)
    T = pd.concat(rows, ignore_index=True)
    nb = T[T.arm == "NBA"].set_index(["ch", "band", "pos_group"])
    T = T[T.arm != "NBA"].join(nb[["spec", "sem", "mean"]], on=["ch", "band", "pos_group"], rsuffix="_nba")
    T["z"] = (T.spec - T.spec_nba) / np.sqrt(T["sem"] ** 2 + T.sem_nba ** 2)
    T.to_csv(out / "pos_gaps.csv", index=False)
    pd.set_option("display.width", 250)
    print("== position-specific part of the yearly change (value minus the band's all-position mean): NBA, arms")
    v = pd.concat([nb.spec.rename("NBA"), T.pivot_table(index=["ch", "band", "pos_group"], columns="arm", values="spec")], axis=1)
    print(v.round(3).to_string())
    print("\n== z (arm minus NBA), RMS by channel")
    print(T.groupby(["ch", "arm"]).z.apply(lambda z: np.sqrt((z ** 2).mean())).unstack().round(2).to_string())
    print("\n== RMS z by arm, all channels and bands")
    print(T.groupby("arm").z.apply(lambda z: np.sqrt((z ** 2).mean())).round(2).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:])
