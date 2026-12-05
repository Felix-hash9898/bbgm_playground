"""PD restart, study 10b: rating-free fixed-cohort benchmarks, real NBA vs simulation arms (data/pd_cohort.parquet).

Real NBA (1998-2025 player seasons; a season counts as 'in league' when the player appeared):
  init-like cohorts: every player who appeared in season s (2000-2014) with age a; share still appearing / with >= 500
  minutes k seasons later, by age group at s.  Simulation: the initial-roster cohort, appearing = min > 0.
  draft cohorts (drafts 1998-2016): share with >= 500 min at k = 0..8 by overall-pick band, and the spread of BPM z
  (league-season z among >= 500-min players) within band among those >= 500 min (breakouts and busts).
Output: results/pd_restart/cohort_real_vs_sim.csv
"""
import glob
import gzip
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = {"OLD": "47479971348", "PD1": "47479971348", "PD1E1": "47562745864", "OLDE1": "47564923145"}
BANDS = ["1-5", "6-14", "15-30", "31-60", "undr"]


def band(rnd, pick):
    ov = np.where(rnd >= 1, (rnd - 1) * 30 + pick, 999)
    return pd.cut(ov, [0, 5, 14, 30, 60, 10_000], labels=BANDS)


def real():
    d = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    d = d[d.season >= 1998]
    reg = d["min"] >= 500
    d["bpm_z"] = (d.bpm - d[reg].groupby("season").bpm.transform("mean").reindex(d.index)) / 1
    st = d[reg].groupby("season").bpm.agg(["mean", "std"])
    d["bpm_z"] = (d.bpm - d.season.map(st["mean"])) / d.season.map(st["std"])
    rows = []
    # init-like
    base = d[d.season.between(2000, 2014)][["slug", "season", "age"]]
    pres = d.set_index(["slug", "season"])["min"]
    for k in [2, 4, 6, 8, 10]:
        b = base.copy()
        b["m"] = pres.reindex(pd.MultiIndex.from_arrays([b.slug, b.season + k])).to_numpy()
        b["ageg"] = pd.cut(b.age, [0, 24, 29, 33, 50], labels=["<=24", "25-29", "30-33", "34+"])
        for g, x in b.groupby("ageg"):
            rows.append({"world": "real", "kind": "init", "group": g, "k": k, "appear": x.m.notna().mean(),
                         "rot": (x.m >= 500).mean()})
    dr = d.drop_duplicates("slug")[["slug", "draftYear", "draftRound", "draftPick"]]
    dr = dr[dr.draftYear.between(1998, 2016)]
    dr["band"] = band(dr.draftRound.fillna(0).to_numpy(), dr.draftPick.fillna(0).to_numpy())
    x = d.merge(dr[["slug", "band"]], on="slug")
    x["k"] = x.season - x.draftYear.astype(float) - 1
    n = dr.groupby("band").size()
    for (b, k), g in x[x.k.between(0, 8)].groupby(["band", "k"]):
        r = g[g["min"] >= 500]
        rows.append({"world": "real", "kind": "draft", "group": b, "k": int(k), "rot": len(r) / n[b],
                     "bpm_sd": r.bpm_z.std(), "bpm_p90": r.bpm_z.quantile(.9), "bpm_mean": r.bpm_z.mean()})
    return rows


def sim():
    C = pd.read_parquet(os.path.join(ROOT, "data/pd_cohort.parquet"))
    rows = []
    I = C[C.cohort == "init"].copy()
    I["ageg"] = pd.cut(I.age0, [0, 24, 29, 33, 50], labels=["<=24", "25-29", "30-33", "34+"])
    for (arm, g, k), x in I[I.k.isin([2, 4, 6, 8, 10])].groupby(["arm", "ageg", "k"]):
        rows.append({"world": arm, "kind": "init", "group": g, "k": k, "appear": (x["min"] > 0).mean(),
                     "rot": x.rot.mean()})
    # BPM z of draft cohorts from the panels
    bp = []
    for arm, run in RUNS.items():
        p = pd.read_parquet(os.path.join(ROOT, f"data/rd_perf_rd{run}.parquet"))
        p = p[p.arm == arm]
        st = p[p["min"] >= 500].groupby(["league", "season"]).bpm.agg(["mean", "std"])
        p = p.join(st, on=["league", "season"])
        p["bpm_z"] = (p.bpm - p["mean"]) / p["std"]
        p["league"] = arm + "/" + p.league.str.split("__").str[1] + "/" + p.league.str.split("__").str[2]
        bp.append(p[["league", "pid", "season", "bpm_z"]])
    bp = pd.concat(bp)
    G = C[C.cohort == "draft"].copy()
    G["band"] = band(G["round"].to_numpy(), G["pick"].to_numpy())
    G = G.merge(bp, on=["league", "pid", "season"], how="left")
    n = G[G.k == 0].groupby(["arm", "band"]).size()
    for (arm, b, k), g in G[G.k.between(0, 8)].groupby(["arm", "band", "k"]):
        r = g[g.rot]
        rows.append({"world": arm, "kind": "draft", "group": b, "k": k, "rot": len(r) / n[(arm, b)],
                     "bpm_sd": r.bpm_z.std(), "bpm_p90": r.bpm_z.quantile(.9), "bpm_mean": r.bpm_z.mean()})
    return rows


def main():
    D = pd.DataFrame(real() + sim())
    D.to_csv(os.path.join(ROOT, "results/pd_restart/cohort_real_vs_sim.csv"), index=False)
    pd.set_option("display.width", 260)
    pd.set_option("display.max_rows", 300)
    W = ["real", "OLD", "OLDE1", "PD1", "PD1E1"]
    I = D[D.kind == "init"]
    print(I.pivot_table(index=["group", "k"], columns="world", values=["appear", "rot"]).reindex(columns=W, level=1).round(2).to_string())
    G = D[(D.kind == "draft") & D.k.isin([0, 2, 4, 6, 8])]
    print(G.pivot_table(index=["group", "k"], columns="world", values=["rot", "bpm_sd", "bpm_mean"]).reindex(columns=W, level=1).round(2).to_string())


if __name__ == "__main__":
    main()
