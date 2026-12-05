"""PD restart, study 11 scoring: controlled one-season interventions (run id argument).

For each scenario and seed: the intervention group's pooled 2021 box production (per 36, min-weighted), minutes,
team-relative usage, and next-season status (2022 preseason snapshot: rostered / free agent / retired).
Effects are paired by seed against the zero-change scenario (V0 for veterans, Y0 for young) and expressed in
league-season sd of the rate among >= 800-min players of the paired V0/Y0 league (z units, as the real benchmark).
Real benchmark: same-player 3-year change in z (league-season standardised, both seasons >= 800 min) for the
same age bands (30-36 and <= 23 at the start) - this includes role/context and selection, the interventions do not.
Output: results/pd_restart/iv_effects.csv
"""
import glob
import gzip
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RATES = ["min_pp", "rot500", "ft_pct", "tp_pct", "pts36", "use36", "ts", "ast36", "tov_r", "fta36", "rim36", "tpa36", "stl36", "blk36",
         "trb36", "pf36", "bpm", "ws48", "rostered", "retired"]
Z_RATES = ["ft_pct", "tp_pct", "pts36", "use36", "ts", "ast36", "tov_r", "fta36", "rim36", "tpa36", "stl36", "blk36", "trb36", "pf36", "bpm",
           "ws48"]


def rates(df):
    m = df["min"].clip(lower=1)
    o = pd.DataFrame(index=df.index)
    o["ft_pct"] = df.ft / df.fta.clip(lower=1) if "ft" in df else np.nan
    o["tp_pct"] = df.tp / df.tpa.clip(lower=1) if "tp" in df else np.nan
    o["pts36"] = df.pts / m * 36
    o["use36"] = (df.fga + .44 * df.fta + df.tov) / m * 36
    o["ts"] = df.pts / (2 * (df.fga + .44 * df.fta)).clip(lower=1)
    o["ast36"] = df.ast / m * 36
    o["tov_r"] = df.tov / (df.fga + .44 * df.fta + df.tov).clip(lower=1)
    o["fta36"] = df.fta / m * 36
    o["rim36"] = df.fgaAtRim / m * 36
    o["tpa36"] = df.tpa / m * 36
    o["stl36"] = df.stl / m * 36
    o["blk36"] = df.blk / m * 36
    o["trb36"] = (df.orb + df.drb) / m * 36
    o["pf36"] = df.pf / m * 36
    o["bpm"] = (df.obpm + df.dbpm) if "obpm" in df else np.nan
    o["ws48"] = (df.ows + df.dws) / m * 48
    return o


def load(run):
    rows, league_sd = [], {}
    for f in sorted(glob.glob(os.path.join(ROOT, f"results/pd_restart/iv_{run}/IV_*/s*/full__*.json.gz"))):
        sc = f.split("/IV_")[1].split("/")[0]
        d = json.load(gzip.open(f))
        seed = d["seed"]
        spec = json.load(open(os.path.join(ROOT, f"cloud/pd/iv/IV_{sc}.json")))
        group = {int(k) for k in spec["deltas"]}
        nxt = {m[0]: m[1] for m in d["snapshots"][0]["market"]}
        recs = []
        for p in d["players"]:
            st = [s for s in p["stats"] if s["season"] == 2021]
            if not st:
                tot = {k: 0.0 for k in ["min", "pts", "ft", "tp", "fga", "fta", "tov", "ast", "fgaAtRim", "tpa", "stl", "blk", "orb",
                                        "drb", "pf", "ows", "dws"]}
                tot["obpm"] = tot["dbpm"] = np.nan
            else:
                tot = {k: sum(s[k] for s in st) for k in ["min", "pts", "ft", "tp", "fga", "fta", "tov", "ast", "fgAtRim",
                                                           "fgaAtRim", "tpa", "stl", "blk", "orb", "drb", "pf", "ows",
                                                           "dws"]}
                mm = sum(s["min"] for s in st) or 1
                tot["obpm"] = sum(s["obpm"] * s["min"] for s in st) / mm
                tot["dbpm"] = sum(s["dbpm"] * s["min"] for s in st) / mm
            t = nxt.get(p["pid"])
            recs.append({"pid": p["pid"], "in_group": p["pid"] in group, **tot,
                         "rostered": t is not None and t >= 0, "retired": t is None or t < -1,
                         "rostered0": any(m[0] == p["pid"] and m[1] >= 0 for m in d["openingMarket"])})
        P = pd.DataFrame(recs)
        P = pd.concat([P, rates(P)], axis=1)
        reg = P[P["min"] >= 800]
        league_sd[(sc, seed)] = reg[Z_RATES].std()
        G = P[P.in_group & P.rostered0]
        w = G["min"].clip(lower=0)
        tot = G[["min", "pts", "ft", "tp", "fga", "fta", "tov", "ast", "fgaAtRim", "tpa", "stl", "blk", "orb", "drb", "pf", "ows",
                 "dws"]].sum()
        pooled = rates(pd.DataFrame([tot])).iloc[0].to_dict()
        pooled["bpm"] = float(np.nansum(G.bpm * w) / w.sum())
        rows.append({"scenario": sc, "group": spec["group"], "seed": seed, "n": len(G),
                     "min_pp": G["min"].mean(), "rot500": (G["min"] >= 500).mean(),
                     "rostered": G.rostered.mean(), "retired": G.retired.mean(), **pooled})
    return pd.DataFrame(rows), league_sd


def real_bench():
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    d = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    d = d[d.season >= 2000].copy()
    d["fgaAtRim"] = np.nan
    m = d["min"].clip(lower=1)
    o = pd.DataFrame({"pts36": d.pts / m * 36, "use36": (d.fga + .44 * d.fta + d.tov) / m * 36,
                      "ts": d.pts / (2 * (d.fga + .44 * d.fta)).clip(lower=1), "ast36": d.ast / m * 36,
                      "tov_r": d.tov / (d.fga + .44 * d.fta + d.tov).clip(lower=1), "fta36": d.fta / m * 36,
                      "tpa36": d.tpa / m * 36, "stl36": d.stl / m * 36, "blk36": d.blk / m * 36,
                      "trb36": (d.orb + d.drb) / m * 36, "pf36": d.pf / m * 36, "bpm": d.bpm})
    d = pd.concat([d[["slug", "season", "age", "min", "mpg"]], o], axis=1)
    reg = d["min"] >= 800
    cols = [c for c in o.columns]
    for c in cols:
        st = d[reg].groupby("season")[c].agg(["mean", "std"])
        d["z_" + c] = (d[c] - d.season.map(st["mean"])) / d.season.map(st["std"])
    a = d[reg].set_index(["slug", "season"])
    b = a.copy()
    b.index = pd.MultiIndex.from_arrays([b.index.get_level_values(0), b.index.get_level_values(1) - 3])
    j = a.join(b, rsuffix="_3", how="inner")
    out = {}
    for lab, lo, hi in [("vet", 30, 36), ("young", 0, 23)]:
        x = j[j.age.between(lo, hi)]
        out[lab] = {c: (x[f"z_{c}_3"] - x[f"z_{c}"]).mean() for c in cols}
        out[lab]["mpg"] = (x.mpg_3 - x.mpg).mean()
    return out


def main(run):
    R, sd = load(run)
    R.to_csv(os.path.join(ROOT, f"results/pd_restart/iv_raw_{run}.csv"), index=False)
    eff = []
    for g, base in [("vet", "V0"), ("young", "Y0")]:
        B = R[R.scenario == base].set_index("seed")
        for sc, x in R[R.group == g].groupby("scenario"):
            x = x.set_index("seed")
            row = {"scenario": sc, "group": g, "seeds": len(x)}
            for c in RATES:
                dif = (x[c] - B[c].reindex(x.index))
                if c in Z_RATES:
                    dif = dif / pd.Series({s: sd[(base, s)][c] for s in x.index})
                row[c] = dif.mean()
                row[c + "_se"] = dif.std(ddof=1) / np.sqrt(len(dif)) if len(dif) > 1 else np.nan
            eff.append(row)
    E = pd.DataFrame(eff)
    bench = real_bench()
    for g in ["vet", "young"]:
        row = {"scenario": "REAL_3y", "group": g}
        row.update({c: bench[g].get(c, np.nan) for c in Z_RATES})
        eff.append(row)
    E = pd.DataFrame(eff)
    E.to_csv(os.path.join(ROOT, "results/pd_restart/iv_effects.csv"), index=False)
    pd.set_option("display.width", 320)
    pd.set_option("display.max_columns", 40)
    show = ["scenario", "seeds", "min_pp", "rot500", "rostered", "retired"] + Z_RATES
    for g in ["vet", "young"]:
        print(f"== {g}: paired effect vs zero change (z units of league sd for rates; minutes per player; shares)")
        print(E[E.group == g][show].round(3).to_string(index=False))
        se = E[E.group == g][["scenario"] + [c + "_se" for c in ["min_pp", "rostered", "bpm", "use36", "ts"]]]
        print(se.round(3).to_string(index=False))
    print("real 3-year mpg change: vet", round(bench["vet"]["mpg"], 2), "young", round(bench["young"]["mpg"], 2))


if __name__ == "__main__":
    main(sys.argv[1])
