"""Growth round 7, study 17: do young players rise through the league as fast as real ones? (scale-free)

Same real draftees (real draft year D in [start-1, start+3] of a historical opening; rookie season k = 0 is D+1),
followed in the real NBA and in every sim arm. Percentile of a measure within its league-season among players with
>= FLOOR minutes (82-game scale). Rise = percentile at k = 4 minus percentile at k = 1 (both seasons >= FLOOR).
Measures: BPM, OBPM, DBPM, usage (plays per 36), TS%, assists / 36, rebounds / 36, minutes, and BPM with usage
partialled out within league-season (role-adjusted).
Also, all players: yearly percentile change of BPM by age (consecutive seasons, both >= 1000 minutes), and the
persistent BPM spread (lag-1 covariance) by sim season index.
usage: G7_PANELS=<parquet>[:<parquet>...] 717_g7_rank_growth.py   (default: development + held-out panels)
Output: results/g7/rank_growth.csv
"""
import importlib.util
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("m701", os.path.join(ROOT, "scripts/701_g7_change_persistence.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
ARMS = os.environ.get("G7_ARMS", "OLD,PD9U,R7C").split(",")
PANELS = os.environ.get("G7_PANELS", ":".join(os.path.join(ROOT, f"results/g7/{f}") for f in
                                               ("native_player_years_g7.parquet", "holdout_player_years.parquet"))).split(":")
MEASURES = ["bpm", "obpm", "dbpm", "plays36", "ts", "ast36", "reb36", "mp82", "bpm_role"]


def prep(d):
    d = d.copy()
    d["plays"] = d.fga + .44 * d.fta + d.tov
    mins = d["min"].clip(lower=1)
    d["plays36"] = 36 * d.plays / mins
    d["ast36"] = 36 * d.ast / mins
    d["reb36"] = 36 * (d.orb + d.drb) / mins
    d["ts"] = d.pts / (2 * (d.fga + .44 * d.fta)).clip(lower=1)
    return d


def ranks(d, floor):
    d = d[d.mp82 >= floor].copy()
    for c in MEASURES[:-1]:
        d["p_" + c] = d.groupby("era")[c].rank(pct=True) * 100
    # role-adjusted BPM: residual of BPM on usage within league-season
    res = []
    for _, g in d.groupby("era"):
        b = np.polyfit(g.plays36, g.bpm, 1) if len(g) > 10 else (0.0, g.bpm.mean())
        res.append(g.bpm - np.polyval(b, g.plays36))
    d["bpm_role"] = pd.concat(res)
    d["p_bpm_role"] = d.groupby("era").bpm_role.rank(pct=True) * 100
    return d


def main():
    real = prep(m.real_panel())
    sims = []
    for p in PANELS:
        os.environ["G7_PANEL"] = p
        os.environ["G7_NATIVE"] = "1"
        s = m.sim_panel()
        s["panel"] = os.path.basename(p)
        sims.append(s[s.arm.isin(ARMS)])
    sim = prep(pd.concat(sims, ignore_index=True))
    rows = []
    for floor in (500, 1000):
        R = ranks(real[real.season >= 1997], floor)
        S = ranks(sim, floor)
        S = S[S.real.fillna(False).astype(bool)]
        seen = set()
        for (panel, arm, start, seed), g in S.groupby(["panel", "arm", "start", "seed"]):
            coh = g[g.draft_year.between(start - 1, start + 3)]
            for slug, p in coh.groupby("slug"):
                D = int(p.draft_year.iloc[0])
                rook = D + 1
                if rook + 4 > min(start + 10, 2025):
                    continue
                worlds = [(arm, p)]
                key = (floor, start, seed, slug)
                if arm == "PD9U" and key not in seen:  # real careers once per cohort membership (PD9U cells)
                    seen.add(key)
                    worlds.append(("NBA", R[R.slug == slug]))
                for world, x in worlds:
                    a, b = x[x.season == rook + 1], x[x.season == rook + 4]
                    if len(a) and len(b):
                        rows.append({"floor": floor, "world": world, "panel": panel, "slug": slug,
                                     **{c: float(b["p_" + c].iloc[0] - a["p_" + c].iloc[0]) for c in MEASURES},
                                     **{"p1_" + c: float(a["p_" + c].iloc[0]) for c in ("bpm", "plays36", "mp82")}})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g7/rank_growth.csv"), index=False)
    pd.set_option("display.width", 250)
    for floor in (500, 1000):
        x = T[T.floor == floor]
        mean = x.groupby("world")[MEASURES + ["p1_bpm", "p1_plays36"]].mean()
        se = x.groupby("world")[MEASURES].std() / np.sqrt(x.groupby("world").size().to_numpy()[:, None])
        print(f"\n== same real draftees, percentile rise k=1 -> k=4 (both seasons >= {floor} min); n:",
              x.groupby("world").size().to_dict())
        print(mean.round(1).to_string())
        print("se"); print(se.round(1).to_string())
    # spread by season index (persistent part)
    out = []
    for src, name in ((real[real.season >= 2001], "NBA"), (sim, None)):
        d = src[src.mp82 >= 1000].copy()
        d["b"] = d.bpm - d.groupby("era").bpm.transform("mean")
        nx = d[["key", "season", "b"]].assign(season=lambda z: z.season - 1)
        a = d.merge(nx, on=["key", "season"], suffixes=("", "_n"))
        if name:
            out.append({"grp": "NBA", "idx": "all", "persist_sd": np.sqrt(np.cov(a.b, a.b_n)[0, 1]), "sd": d.b.std()})
            continue
        a["idx"] = a.season - a.start
        for (grp, idx), g in a.groupby(["grp", pd.cut(a.idx, [-1, 2, 5, 9])], observed=True):
            out.append({"grp": grp, "idx": str(idx), "persist_sd": np.sqrt(np.cov(g.b, g.b_n)[0, 1]),
                        "sd": d.loc[(d.grp == grp), "b"].std()})
    O = pd.DataFrame(out)
    ref = O.loc[O.grp == "NBA", "persist_sd"].iloc[0]
    O["persist_ratio"] = O.persist_sd / ref
    print("\n== persistent BPM spread (lag-1 covariance among regulars), ratio to NBA, by sim season index")
    print(O.pivot_table(index="idx", columns="grp", values="persist_ratio").round(3).to_string())


if __name__ == "__main__":
    main()
