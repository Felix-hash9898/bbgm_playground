"""Growth round 8, study 36: the audit-replay acceptance items pooled exactly over 42 cells from two replay runs.

usage: 736_g7_pool_replay.py OUT_CSV REPLAY_DIR [REPLAY_DIR ...] -- ARM [ARM ...]
Each REPLAY_DIR holds study 714's per-arm folders for a disjoint set of cells (here the original and the held-out 21).
The 16 GB runner cannot replay 42 cells at once, but every replay table carries per-cell rows or sample sizes, so the
pooled estimate is exact: sums of counts (A4'), per-cell means (B3, as 716 averages cells), n-weighted means and the
pooled within + between variance (C2, C4, C5, D1, E1).  NBA reference rows are identical in every run and taken once.
Lines and estimators are those of 716.  Standard errors: binomial / Poisson / across cells, as noted per row.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

a = sys.argv[1:]
out, dirs, arms = a[0], [Path(x) for x in a[1:a.index("--")]], a[a.index("--") + 1:]
rows = []


def put(item, measure, arm, value, se=np.nan, line="", n=np.nan):
    rows.append({"item": item, "measure": measure, "arm": arm, "value": value, "se": se, "line": line, "n": n})


def load(name):
    parts = []
    for i, d in enumerate(dirs):
        for x in arms:
            f = d / x / name
            if not f.exists():
                continue
            t = pd.read_csv(f, low_memory=False)
            keep = [x] + (["OLD"] if x == "PD9U" else []) + (["NBA"] if x == "PD9U" and i == 0 else [])
            t = t[t.arm.isin(keep)].copy()
            t["run"] = i
            parts.append(t)
    return pd.concat(parts, ignore_index=True)


def pool(t, by, mean, sd=None, n="n"):
    """n-weighted mean and (optionally) the pooled within + between sd over the runs' rows."""
    res = []
    for k, g in t.groupby(by):
        N = g[n].sum()
        m = (g[n] * g[mean]).sum() / N
        r = dict(zip(by, k if isinstance(k, tuple) else (k,)))
        r.update({"mean": m, "N": N})
        if sd:
            r["sd"] = np.sqrt((((g[n] - 1) * g[sd] ** 2).sum() + (g[n] * (g[mean] - m) ** 2).sum()) / (N - 1))
        res.append(r)
    return pd.DataFrame(res)


allarms = ["NBA", "OLD"] + arms
# A4' strict reversal: counts summed, worst rating
hr = load("healthy_same_team_reversal_counts.csv")
key = ["skill"]
s = hr.groupby(["arm"] + key)[["reversals", "n"]].sum().reset_index()
s["rate"] = s.reversals / s.n
for arm, g in s.groupby("arm"):
    w = g.loc[g.rate.idxmax()]
    put("A4'", "strict reversal rate, worst rating (" + ", ".join(str(w[k]) for k in key) + ")", arm, w.rate, np.sqrt(max(w.reversals, 1)) / w.n, "<= .005", w.n)
# B3 rank mobility: mean over the 42 cells, se across cells
rm = load("rank_mobility.csv").drop_duplicates(["arm", "league"])
for c in ["r_given_survival", "young_top_decile_kept", "peak_top_from_below_80pct"]:
    for arm, g in rm.groupby("arm"):
        put("B3", c, arm, g[c].mean(), g[c].std() / np.sqrt(len(g)) if len(g) > 1 else np.nan, "gap to NBA <= .05", len(g))
# C2 veteran FT fall, 250 FTA blocks
fp = load("native_veteran_free_throw_path.csv")
fp = fp[(fp.attempts_each == 250) & (fp["sample"] == "all")]
c2 = pool(fp, ["arm", "age_band"], "at_least_5pp_fall")
for r in c2.itertuples():
    if r.age_band in ("(28, 31]", "(31, 34]"):
        put("C2", f"FT blocks falling >= 5pp, ages {r.age_band}", r.arm, r.mean, np.sqrt(r.mean * (1 - r.mean) / r.N), "ratio to NBA <= 1.4", r.N)
# C4 / D1 box yearly changes, 750+ both
bx = load("box_age_changes.csv")
bx = bx[bx.mp82_min == 750]
pb = pool(bx, ["arm", "metric", "age_band"], "mean_change", "sd_change", "paired_n")
for metric, band in [("bpm", "32–34"), ("bpm", "35–37"), ("mpg", "35–37")]:
    for r in pb[(pb.metric == metric) & (pb.age_band == band)].itertuples():
        put("C4", f"{metric} yearly change {band}", r.arm, r.mean, r.sd / np.sqrt(r.N), "gap to NBA <= .15 (mpg .6)", r.N)
for metric in ["bpm", "plays36", "tpar", "ft_pct", "ast36", "blk36", "mpg"]:
    x = pb[pb.metric == metric].pivot_table(index="age_band", columns="arm", values="mean")
    se = (pb[pb.metric == metric].assign(s=lambda z: z.sd / np.sqrt(z.N)).pivot_table(index="age_band", columns="arm", values="s")).mean(axis=1)
    for arm in [c for c in allarms if c in x and c != "NBA"]:
        put("D1", f"{metric}: RMS of (arm - NBA) yearly change in SE units", arm, float(np.sqrt(np.nanmean(((x[arm] - x["NBA"]) / se) ** 2))), np.nan, "<= PD9U + 1")
# C5 3PA share change, horizon 1
tr = load("three_point_role_diagnostics.csv")
h1 = tr[(tr.horizon == 1) & (tr.stratum == "all") & tr.age_band.isin(["32–34", "35–37"])]
for (arm, band), g in h1.groupby(["arm", "age_band"]):
    put("C5", f"3PA share yearly change {band} (pp)", arm, 100 * np.average(g.mean_rel_tpar, weights=g.n), np.nan, "gap <= PD9U gap", g.n.sum())
# E1 POT exceeded
pc = load("potential_check.csv")
pc = pc[(pc.band == "(18, 22]") & pc.through_29]
for r in pool(pc, ["arm"], "exceeded").itertuples():
    put("E1", "first POT at 19-22 exceeded by 29", r.arm, r.mean, np.sqrt(r.mean * (1 - r.mean) / r.N), ".22-.32", r.N)
T = pd.DataFrame(rows)
T.to_csv(out, index=False)
pd.set_option("display.width", 220)
print(T.pivot_table(index=["item", "measure"], columns="arm", values="value", sort=False).round(4).to_string())
