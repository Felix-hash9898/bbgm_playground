"""Growth round 7, study 19: NBA-experience (adaptation) effect on yearly development, separate from age.

Yearly change of BPM and box-score channels for the same player in consecutive seasons (both >= FLOOR minutes, 82-game
scale), ages 22-26 at the first season, minus the mean change of same-age players with k >= 3 career seasons
(k = season - first NBA season; sim: season - draft year - 1). Reported for k = 0 -> 1 and 1 -> 2, floors 250/500/1000.
Also the full age x career-year table of mean BPM change.
usage: G7_ARMS=R7C[,..] G7_PANELS=<parquet>[:..] 719_g7_experience.py
"""
import importlib.util
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("m701", os.path.join(ROOT, "scripts/701_g7_change_persistence.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
ARMS = os.environ.get("G7_ARMS", "R7C").split(",")
PANELS = os.environ.get("G7_PANELS", ":".join(os.path.join(ROOT, f"results/g7/{f}") for f in
                                               ("native_player_years_g7.parquet", "holdout_player_years.parquet"))).split(":")
CH = ["bpm", "obpm", "dbpm", "usg", "ts_", "ast36", "tov36", "reb36", "stl36", "blk36", "tpar", "ft_pct", "mp82"]


def prep(d):
    mins = d["min"].clip(lower=1)
    d["usg"] = 36 * (d.fga + .44 * d.fta + d.tov) / mins
    d["ts_"] = d.pts / (2 * (d.fga + .44 * d.fta)).clip(lower=1)
    d["reb36"] = 36 * (d.orb + d.drb) / mins
    return d


def pairs(d, floor):
    d = d[d.mp82 >= floor]
    n = d[["key", "season"] + CH].assign(season=lambda x: x.season - 1)
    a = d.merge(n, on=["key", "season"], suffixes=("", "_n"))
    for c in CH:
        a["d_" + c] = a[c + "_n"] - a[c]
    return a[a.k >= 0]


def main():
    full = m.real_panel()
    fs = full.groupby("slug").season.min()
    real = prep(full[full.season >= 1997].copy())
    real["k"] = real.season - real.slug.map(fs)
    worlds = [("NBA", real)]
    os.environ["G7_NATIVE"] = "1"
    for arm in ARMS:
        parts = []
        for p in PANELS:
            os.environ["G7_PANEL"] = p
            s = m.sim_panel()
            parts.append(s[s.arm == arm])
        s = prep(pd.concat(parts))
        s["k"] = s.season - (s.draft_year + 1)
        worlds.append((arm, s))
    pd.set_option("display.width", 250)
    rows = []
    for floor in (250, 500, 1000):
        for name, d in worlds:
            a = pairs(d, floor)
            a = a[(a.age >= 22) & (a.age <= 26)]
            base = a[a.k >= 3].groupby("age")[["d_" + c for c in CH]].mean()
            for kk, g in a[a.k <= 1].groupby("k"):
                adj = g[["d_" + c for c in CH]] - base.reindex(g.age).to_numpy()
                r = adj.mean()
                r["n"], r["who"], r["floor"] = len(g), f"{name} k{kk}->{kk + 1}", floor
                rows.append(r)
    T = pd.DataFrame(rows)
    T.columns = [c.replace("d_", "") for c in T.columns]
    T.to_csv(os.path.join(ROOT, "results/g7/experience_effect.csv"), index=False)
    for floor, t in T.groupby("floor"):
        print(f"\nfloor {floor}: change minus same-age k >= 3 players' change, ages 22-26")
        print(t.drop(columns="floor").set_index("who").round(3).to_string())
    for name, d in worlds:
        a = pairs(d, 500)
        a["kk"] = a.k.clip(upper=3).map({0: "k0->1", 1: "k1->2", 2: "k2->3", 3: "k3+"})
        a["ab"] = pd.cut(a.age, [18, 20, 21, 22, 23, 24, 26, 29])
        t = a.pivot_table(index="ab", columns="kk", values="d_bpm", aggfunc="mean", observed=True).round(2)
        print(f"\n{name}: mean yearly BPM change by age and career year (floor 500)")
        print(t.to_string())


if __name__ == "__main__":
    main()
