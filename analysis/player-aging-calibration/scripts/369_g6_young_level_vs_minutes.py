"""Growth round 6, study 69: are the sim's young players too weak (growth level) or under-played (rotation)?

Same real draftees in both worlds (draft year start-1 .. start+3, real NBA vs sim cell, same calendar seasons <= 2025),
by season since entry k = 0..5: mean minutes (0 when absent / not playing), share with >= 1000 min, and the mean
BPM relative to the league-season regular mean among players with >= 500 min (league-demeaned in each world).
Then BPM at equal minutes: regress minutes on rel. BPM within world; a world in which the same performance earns
fewer minutes for young players has a rotation (not growth) gap.
Output: results/g6/young_level_vs_minutes.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARMS = ["OLD", "PD8", "PD9"]


def rel(d, cell):
    reg = d["min"] >= 1000 * d.gscale
    mu = d[reg].groupby(cell).bpm.mean()
    d["rbpm"] = d.bpm - d[cell].map(mu) if isinstance(cell, str) else np.nan
    return d


def main():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r["gscale"] = (r.team_games / 82).clip(.5, 1).fillna(1)
    r["cell"] = r.season
    r = rel(r, "cell")
    rb = {k: v.set_index("season") for k, v in r.groupby("slug")}
    S = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    S = S[S.arm.isin(ARMS)].copy(); S["gscale"] = 1.0
    S["cell"] = S.arm + S.start.astype(str) + S.seed.astype(str) + "_" + S.season.astype(str)
    S = rel(S, "cell")
    rows = []
    for (arm, start, seed), d in S.groupby(["arm", "start", "seed"]):
        coh = d[d.real & d.draft_year.between(start - 1, start + 3)]
        for sr, g in coh.groupby("srID"):
            if sr not in rb:
                continue
            rook = int(g.draft_year.iloc[0]) + 1
            gs = g.set_index("season")
            for k in range(0, 6):
                s = rook + k
                if s > min(start + 9, 2025):
                    break
                for w, src in [(arm, gs), ("real", rb[sr])]:
                    if s in src.index:
                        x = src.loc[[s]]
                        mn, bp = x["min"].sum(), (x.rbpm * x["min"]).sum() / max(x["min"].sum(), 1)
                    else:
                        mn, bp = 0.0, np.nan
                    rows.append({"world": w, "pair": arm, "k": k, "srID": sr, "min": mn,
                                 "rbpm": bp if mn >= 500 else np.nan})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/young_level_vs_minutes.csv"), index=False)
    pd.set_option("display.width", 200)
    A = T.groupby(["pair", "world", "k"]).agg(min=("min", "mean"), reg=("min", lambda m: (m >= 1000).mean()),
                                               rbpm=("rbpm", "mean"), n_bpm=("rbpm", "count")).round(2)
    print(A.to_string())
    # minutes earned at equal performance (players with >= 500 min, k = 1..5)
    print("minutes ~ rel BPM (k 1..5, >= 500 min): intercept at rbpm = 0, slope")
    for (p, w), x in T[(T.k >= 1) & T.rbpm.notna()].groupby(["pair", "world"]):
        b = np.polyfit(x.rbpm, x["min"], 1)
        print(f"  {p:4s} {w:5s} min at rbpm 0: {b[1]:7.0f}  slope {b[0]:6.0f}  n {len(x)}")


if __name__ == "__main__":
    main()
