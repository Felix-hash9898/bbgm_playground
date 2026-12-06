"""PD study 22: veteran careers by ability type (fixed cohorts, exits included), real NBA vs simulated arms.

Cohort: every player with >= 1000 min at age 28 or 29 (first such season = anchor). Type from the anchor season's box
profile, z within world among >= 1000-min players of that season (same definition in every world, no ratings):
  athletic   = mean z of stl36, blk36, ftr (rim/foul pressure, defensive activity)
  shooter    = mean z of tpar, ft_pct
  playmaker  = z of ast36
  big        = mean z of trb36, blk36, height
Each player gets his top-tercile memberships (a player can be in several) plus quintile of BPM z at the anchor.
Outcomes k = 2, 4, 6 seasons after the anchor, everyone kept (exits count as absent):
  present (any minutes), rotation (>= 1000 min), BPM z among those still >= 500 min, minutes per season (absent = 0).
Comparison is within world by type contrast: (type top tercile) - (rest), at the same anchor BPM quintile mix
(reweighted to the type's quintile distribution), so the contrast is about type, not quality.
Output: results/pd_restart/vet_types.csv
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rates(d):
    d = d.copy()
    m = d["min"].clip(lower=1)
    d["ft_pct"] = np.where(d.fta >= 40, d.ft / d.fta.clip(lower=1), np.nan)
    d["tpar"] = d.tpa / d.fga.clip(lower=1)
    d["ftr"] = d.fta / d.fga.clip(lower=1)
    d["ast36"] = d.ast / m * 36
    d["stl36"] = d.stl / m * 36
    d["blk36"] = d.blk / m * 36
    d["trb36"] = (d.orb + d.drb) / m * 36
    return d


def worlds():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = rates(r[r.season >= 1985])
    r["key"], r["hgt_x"] = r.slug, r.height
    W = {"real": r}
    s = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDU.parquet"))
    for arm in ["OLD", "PD1", "PD1k0", "PD2", "PD3", "PD3m", "PD4"]:
        x = rates(s[s.arm == arm])
        x["key"] = x.league + "/" + x.pid.astype(str)
        x["season"] = x.season + x.league.map({l: i * 1000 for i, l in enumerate(sorted(x.league.unique()))})
        x["hgt_x"] = x.r_hgt
        W[arm] = x
    return W


def analyse(w, d):
    reg = d["min"] >= 1000
    for c in ["stl36", "blk36", "ftr", "tpar", "ft_pct", "ast36", "trb36", "hgt_x", "bpm"]:
        st = d[reg].groupby("season")[c].agg(["mean", "std"])
        d["z_" + c] = (d[c] - d.season.map(st["mean"])) / d.season.map(st["std"])
    a = d[reg & d.age.isin([28, 29])].sort_values("season").drop_duplicates("key")
    a = a.assign(athletic=a[["z_stl36", "z_blk36", "z_ftr"]].mean(1), shooter=a[["z_tpar", "z_ft_pct"]].mean(1),
                 playmaker=a.z_ast36, big=a[["z_trb36", "z_blk36", "z_hgt_x"]].mean(1))
    a["q"] = pd.qcut(a.z_bpm.rank(method="first"), 5, labels=False)
    if w != "real":
        a = a[a.season % 1000 <= (a.season % 1000).max() - 6]   # leave 6 seasons of follow-up in simulated leagues
    else:
        a = a[a.season <= 2019]
    idx = d.set_index(["key", "season"])
    rows = []
    for k in [2, 4, 6]:
        f = idx.reindex(pd.MultiIndex.from_arrays([a.key, a.season + k]))
        o = pd.DataFrame({"present": f["min"].notna().to_numpy() & (f["min"].fillna(0).to_numpy() > 0),
                          "rot": f["min"].fillna(0).to_numpy() >= 1000, "minutes": f["min"].fillna(0).to_numpy(),
                          "bpm_z": np.where(f["min"].fillna(0).to_numpy() >= 500, f["z_bpm"].to_numpy(), np.nan)},
                         index=a.index)
        o["bpm_dz"] = o.bpm_z - a.z_bpm
        for t in ["athletic", "shooter", "playmaker", "big"]:
            top = a[t] >= a[t].quantile(2 / 3)
            wq = a.loc[top, "q"].value_counts(normalize=True)
            rest = a[~top]
            wr = rest.q.map(wq / rest.q.value_counts(normalize=True)).fillna(0)
            for m in ["present", "rot", "minutes", "bpm_dz"]:
                vt = o.loc[top, m].astype(float).mean()
                vr = np.nansum(o.loc[~top, m].astype(float) * wr) / wr[o.loc[~top, m].notna()].sum()
                rows.append({"world": w, "type": t, "k": k, "metric": m, "top": vt, "rest_qmatched": vr, "contrast": vt - vr,
                             "n_top": int(top.sum())})
    return rows


def main():
    W = worlds()
    R = pd.DataFrame(sum((analyse(w, d) for w, d in W.items()), []))
    R.to_csv(os.path.join(ROOT, "results/pd_restart/vet_types.csv"), index=False)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_rows", 200)
    print("type contrast (top tercile minus quality-matched rest), anchor age 28-29")
    print(R.pivot_table(index=["metric", "type", "k"], columns="world", values="contrast").reindex(
        columns=["real", "OLD", "PD1", "PD1k0", "PD2", "PD3", "PD3m", "PD4"]).round(3).to_string())
    print(R[R.k == 4].pivot_table(index=["metric", "type"], columns="world", values="n_top").iloc[:4].to_string())


if __name__ == "__main__":
    main()
