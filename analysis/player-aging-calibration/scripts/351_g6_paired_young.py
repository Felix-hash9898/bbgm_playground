"""Growth round 6, study 51: the same real draftees, real NBA careers vs native-sim careers (OLD / PD8 / candidates).

Cohort: real NBA draftees whose real draft year D is in [start-1, start+3] of a historical opening (2011 / 2016 / 2018).
They enter the sim with BBGM's real rookie ratings (identical in every arm, verified in study 50).
Anchor k = 0 is the rookie season D+1; follow-up k = 0..K (K = 6) in both worlds, only seasons that exist in both
(sim end start+10, real data end 2025), so every world sees the same players over the same horizon.

Box measures, z within world-season (sim: per arm/start/seed/season; real: per season), among regulars
(min >= 1000 scaled by season length):
  z = BPM z.  elite = top 5% BPM among players with >= 1500 min (scaled).  starter = >= 1500 min and BPM z >= 0.
Outcomes per player (exits count: absent seasons are not regular / not elite):
  ever_elite, ever_starter (k <= K), fail = top-14 pick with no regular season at k = 3..K,
  peak_z (max z over k = 1..K among regular seasons), final_z (z at k = K if regular),
  dz_k = z_k - z_0 for players regular at both ends (k = 1..6).
Conditional dispersion: residual SD of peak_z after regressing on anchor (rookie) z, real pick band and draft age.
Output: results/g6/paired_young*.csv
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results/g6")
K = int(os.environ.get("K", 6))
ARMS = os.environ.get("ARMS", "OLD,PD8").split(",")


def band(p):
    if pd.isna(p):
        return "undrafted"
    return "1-5" if p <= 5 else "6-14" if p <= 14 else "15-30" if p <= 30 else "31-60"


def zscore(d, keys):
    scale = d["gscale"]
    d["reg"] = d["min"] >= 1000 * scale
    d["big"] = d["min"] >= 1500 * scale
    g = d[d.reg].groupby(keys).bpm.agg(["mean", "std"])
    idx = pd.MultiIndex.from_frame(d[keys])
    d["z"] = (d.bpm - g["mean"].reindex(idx).to_numpy()) / g["std"].reindex(idx).to_numpy()
    q = d[d.big].groupby(keys).bpm.quantile(0.95)
    d["elite"] = d.big & (d.bpm >= q.reindex(idx).to_numpy())
    d["starter"] = d.big & (d.z >= 0)
    return d


def real_world():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 2008].copy()
    r["gscale"] = (r.team_games / 82).clip(0.5, 1).fillna(1)
    r = zscore(r, ["season"])
    r["rdpick"] = np.where((r.draftPick > 0) & (r.draftRound > 0), (r.draftRound - 1) * 30 + r.draftPick, np.nan)
    return r.rename(columns={"slug": "srID"})


def sim_world():
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    s = s[s.arm.isin(ARMS)].copy()
    s["gscale"] = 1.0
    return zscore(s, ["run", "arm", "start", "seed", "season"])


def outcomes(rows, k_ok):
    """rows: one player's seasons with column k; k_ok: the k values that exist in both worlds."""
    rows = rows[rows.k.isin(k_ok)]
    reg = rows[rows.reg]
    z0 = rows.loc[rows.k == 0, "z"]
    z0 = z0.iloc[0] if len(z0) and rows.loc[rows.k == 0, "reg"].iloc[0] else np.nan
    later = reg[reg.k >= 1]
    kmax = max(k_ok)
    fin = rows[(rows.k == kmax) & rows.reg]
    o = {"ever_elite": bool(rows.elite.any()), "ever_starter": bool(rows.starter.any()),
         "reg_late": bool(reg.k.ge(3).any()), "peak_z": later.z.max() if len(later) else np.nan,
         "final_z": fin.z.iloc[0] if len(fin) else np.nan, "z0": z0, "n_reg": int(len(reg))}
    for h in range(1, 7):
        x = reg[reg.k == h]
        o[f"dz{h}"] = x.z.iloc[0] - z0 if len(x) and pd.notna(z0) else np.nan
    return o


def main():
    os.makedirs(OUT, exist_ok=True)
    R = real_world()
    S = sim_world()
    real_by = {k: v for k, v in R.groupby("srID")}
    rows = []
    for (run, arm, start, seed), d in S.groupby(["run", "arm", "start", "seed"]):
        end = start + 10
        coh = d[d.real & d.draft_year.between(start - 1, start + 3) & (d.age <= 30)]  # drafted + undrafted entrants
        for sr, g in coh.groupby("srID"):
            D = int(g.draft_year.iloc[0])
            rk = R.loc[R.srID == sr, "season"]
            if sr not in real_by:
                continue
            rr = real_by[sr].copy()
            rook = D + 1
            k_ok = [k for k in range(K + 1) if rook + k <= min(end, 2025)]
            if len(k_ok) < K + 1:
                continue
            g = g.assign(k=g.season - rook)
            rr = rr.assign(k=rr.season - rook)
            age0 = rook - int(g.born.iloc[0])
            base = {"start": start, "seed": seed, "srID": sr, "name": g.name.iloc[0], "draft_year": D,
                    "rdpick": g.rdpick.iloc[0], "band": band(g.rdpick.iloc[0]), "age0": age0,
                    "ovr_rookie": g.loc[g.k == 0, "ovr0"].iloc[0] if (g.k == 0).any() else np.nan}
            so = outcomes(g, k_ok)
            ro = outcomes(rr, k_ok)
            pk = g[g.k.isin(k_ok)]
            base.update({"peak_ovr": pk.ovr1.max(), "final_ovr": pk.loc[pk.k == K, "ovr0"].max()})
            rows.append({**base, "world": arm, **so})
            rows.append({**base, "world": "real", **ro})
    T = pd.DataFrame(rows)
    # real rows are duplicated once per sim cell; keep them (same weights as the sim) but report n once
    T.to_csv(os.path.join(OUT, "paired_young.csv"), index=False)
    pd.set_option("display.width", 220)
    order = ["1-5", "6-14", "15-30", "31-60"]
    print(f"cohort: real draftees D in [start-1, start+3], K = {K}; players per cell:",
          T[T.world != "real"].groupby(["world", "start", "seed"]).size().to_dict())
    for m in ["ever_elite", "ever_starter", "reg_late"]:
        print(f"== {m} by real pick band")
        print(T.pivot_table(index="band", columns="world", values=m, aggfunc="mean").reindex(order).round(3).to_string())
    f = T[T.band.isin(["1-5", "6-14"])].assign(fail=lambda x: ~x.reg_late)
    print("== top-14 failure (no regular season at k >= 3)")
    print(f.pivot_table(index="band", columns="world", values="fail", aggfunc="mean").round(3).to_string())
    # share of elite players by band (where do the stars come from)
    e = T[T.ever_elite]
    print("== among players ever elite: share by real pick band")
    print(pd.crosstab(e.band, e.world, normalize="columns").reindex(order + ["undrafted"]).round(3).to_string())
    print("== same-player dz_h = z_h - z_0 (regular at both ends): SD by horizon")
    print(T.groupby("world")[[f"dz{h}" for h in range(1, 7)]].std().round(3).to_string())
    print(T.groupby("world")[[f"dz{h}" for h in range(1, 7)]].count().to_string())
    # conditional dispersion of peak_z
    out = []
    for w, x in T.groupby("world"):
        x = x.dropna(subset=["peak_z", "z0"])
        X = pd.get_dummies(x[["band"]], drop_first=True).astype(float)
        X["z0"], X["age0"], X["c"] = x.z0, x.age0, 1.0
        b, *_ = np.linalg.lstsq(X.to_numpy(), x.peak_z.to_numpy(), rcond=None)
        res = x.peak_z.to_numpy() - X.to_numpy() @ b
        out.append({"world": w, "n": len(x), "slope_z0": b[list(X.columns).index("z0")], "resid_sd_peak": res.std(),
                    "sd_peak": x.peak_z.std(), "mean_peak": x.peak_z.mean()})
    print("== peak z (k = 1..K) given rookie z, band, age")
    print(pd.DataFrame(out).round(3).to_string(index=False))
    print("== peak vs final (sim OVR, real-draftee cohort)")
    print(T[T.world != "real"].groupby("world")[["ovr_rookie", "peak_ovr", "final_ovr"]].describe().round(1).T.to_string())


if __name__ == "__main__":
    main()
