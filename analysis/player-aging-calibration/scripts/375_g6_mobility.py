"""Growth round 6, study 75: rank mobility (EVIDENCE §31 metric) in the native round-6 leagues.
BPM z (within world-season, >= 1000 min) at age 21-22 (mean of available seasons) vs peak z at 26-28.
corr; share of 21-22 top 10% still top 10% at peak; share of peak top 10% that came from below the 8th decile at
21-22.  Real: 1990-2025 player-seasons with both windows observed.  Sim: players aged 21-22 in season <= start+4
so that 26-28 falls inside the 10-season window.
Output: results/g6/mobility.csv
"""
import importlib.util, os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("c", os.path.join(ROOT, "scripts/352_g6_paired_components.py"))
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)


def mob(d, key):
    d = d[d.reg]
    a = d[d.age.between(21, 22)].groupby(key).z_bpm.mean()
    b = d[d.age.between(26, 28)].groupby(key).z_bpm.max()
    j = pd.concat([a.rename("y"), b.rename("p")], axis=1).dropna()
    if len(j) < 30:
        return None
    ty, tp = j.y >= j.y.quantile(.9), j.p >= j.p.quantile(.9)
    return {"n": len(j), "corr": j.y.corr(j.p), "top_keep": (tp[ty]).mean(), "peak_top_from_low": (j.y[tp] < j.y.quantile(.8)).mean()}


def main():
    c.CH = ["bpm"]
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1990].copy(); r["gscale"] = (r.team_games / 82).clip(.5, 1).fillna(1)
    rows = [{"world": "real", **mob(c.zs(c.rates(r), ["season"]), "slug")}]
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet")); s["gscale"] = 1.0; s = c.rates(s)
    for arm in ["OLD", "PD8", "PD9", "PD9U"]:
        cells = []
        for (st, sd), x in s[s.arm == arm].groupby(["start", "seed"]):
            x = c.zs(x.copy(), ["season"])
            first = x[x.age.between(21, 22)].groupby("pid").season.min()
            keep = first[first <= st + 4].index
            m = mob(x[x.pid.isin(keep)], "pid")
            if m:
                cells.append(m)
        C = pd.DataFrame(cells)
        rows.append({"world": arm, **C.mean().to_dict(), **{k + "_se": C[k].std() / np.sqrt(len(C)) for k in ["corr", "top_keep", "peak_top_from_low"]}, "cells": len(C)})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/mobility.csv"), index=False)
    print(T.round(3).to_string(index=False))
    print("prior §31 (18-season leagues): real .641 / .514 / .286; PD1 .662 / .554 / .265; OLD .560 / .414 / .377")


if __name__ == "__main__":
    main()
