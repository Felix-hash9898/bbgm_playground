"""PD study 32: pair-by-pair growth correlations, four kinds, validated on worlds with known rating truth.

For each box pair (a, b) that maps to a rating pair (A, B) through clean channels (study 20 Jacobian):
  level   : cross-sectional corr of z-levels (>= 800 min)                  -- real box, real-roster ratings at year 0
  annual  : corr of 1-year changes                                        -- includes season noise / context
  lasting : slope-in-h covariance (h = 1..5), corr = slope_ab / sqrt(slope_aa slope_bb)  -- persistent development
  bands   : young 19-24, prime 25-29, veteran 30+ (decline correlation)
In each simulated world (OLD: rating corr ~.87, PD1: block structure, PD3m: PD1 + yearly common shock) the same
lasting estimator is also applied to the matching ratings, giving (rating truth, box reading) points per pair; the real
box value is read against that line only where the line has slope (sensitivity) - otherwise "not identifiable".
Output: results/pd_restart/pair_corr.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAIRS = [("stl36", "blk36", "r_spd", "r_jmp", "spd-jmp (stl-blk)"),
         ("ft_pct", "tp_pct", "r_ft", "r_tp", "ft-tp"),
         ("ft_pct", "fg2_pct", "r_ft", "r_fg", "ft-fg (2P%)"),
         ("tp_pct", "fg2_pct", "r_tp", "r_fg", "tp-fg (2P%)"),
         ("ast36", "ntov", "r_pss", "r_oiq", "pss-oiq (ast,-tov)"),
         ("ast36", "stl36", "r_pss", "r_diq", "pss-diq (ast,stl)"),
         ("trb36", "blk36", "r_reb", "r_jmp", "reb-jmp (trb,blk)"),
         ("ft_pct", "ast36", "r_ft", "r_pss", "ft-pss (shooting-passing)"),
         ("stl36", "ntov", "r_diq", "r_oiq", "diq-oiq (stl,-tov)")]
WORLDS = ["OLD", "PD1", "PD3m"]
BANDS = [("young", 19, 24), ("prime", 25, 29), ("vet", 30, 40)]
rng = np.random.default_rng(7)


def rates(d):
    d = d.copy()
    m = d["min"].clip(lower=1)
    d["ft_pct"] = np.where(d.fta >= 60, d.ft / d.fta.clip(lower=1), np.nan)
    d["tp_pct"] = np.where(d.tpa >= 80, d.tp / d.tpa.clip(lower=1), np.nan)
    f2a = d.fga - d.tpa
    d["fg2_pct"] = np.where(f2a >= 150, (d.fg - d.tp) / f2a.clip(lower=1), np.nan)
    d["ast36"] = d.ast / m * 36
    d["ntov"] = -d.tov / (d.fga + .44 * d.fta + d.tov).clip(lower=1)
    d["stl36"] = d.stl / m * 36
    d["blk36"] = d.blk / m * 36
    d["trb36"] = (d.orb + d.drb) / m * 36
    return d


def zs(d, cols):
    reg = d["min"] >= 800
    for c in cols:
        mu = d[reg].groupby("season")[c].mean()
        d["z_" + c] = (d[c] - d.season.map(mu)) / d.loc[reg, c].std()
    return d


def pair_stats(d, a, b, lo, hi, keys=None):
    reg = d[d["min"] >= 800].set_index(["key", "season"])
    if keys is not None:
        reg = reg[reg.index.get_level_values(0).isin(keys)]
    za, zb = "z_" + a, "z_" + b
    x = reg[[za, zb, "age"]]
    lev = x[x.age.between(lo, hi)][[za, zb]].corr().iloc[0, 1]
    C = []
    ann = np.nan
    for h in range(1, 6):
        y = x[[za, zb]].copy()
        y.index = pd.MultiIndex.from_arrays([y.index.get_level_values(0), y.index.get_level_values(1) - h])
        j = x.join(y, rsuffix="_h", how="inner")
        j = j[j.age.between(lo, hi)]
        da, db = j[za + "_h"] - j[za], j[zb + "_h"] - j[zb]
        ok = da.notna() & db.notna()
        da, db, ag = da[ok], db[ok], j.age[ok]
        da = da - da.groupby(ag.to_numpy()).transform("mean")
        db = db - db.groupby(ag.to_numpy()).transform("mean")
        C.append((np.mean(da * da), np.mean(db * db), np.mean(da * db)))
        if h == 1:
            ann = np.corrcoef(da, db)[0, 1]
    C = np.array(C)
    hs = np.arange(1, 6)
    sa, sb, sab = (np.polyfit(hs, C[:, i], 1)[0] for i in range(3))
    last = sab / np.sqrt(max(sa, 1e-6) * max(sb, 1e-6)) if sa > 0 and sb > 0 else np.nan
    return lev, ann, last


def worlds():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = rates(r[r.season >= 1985])
    r["key"] = r.slug
    W = {"real": r}
    s = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDV.parquet"))
    for arm in WORLDS:
        x = rates(s[s.arm == arm])
        x["key"] = x.league + "/" + x.pid.astype(str)
        x["season"] = x.season + x.league.map({l: i * 1000 for i, l in enumerate(sorted(x.league.unique()))})
        W[arm] = x
    return W


def main():
    W = worlds()
    box = sorted({c for p in PAIRS for c in p[:2]})
    rat = sorted({c for p in PAIRS for c in p[2:4]})
    for w in W:
        W[w] = zs(W[w], box + (rat if w != "real" else []))
    rows = []
    for a, b, A, B, lab in PAIRS:
        for band, lo, hi in BANDS:
            for w, d in W.items():
                lev, ann, last = pair_stats(d, a, b, lo, hi)
                keys = d.key.unique()
                bs = [pair_stats(d, a, b, lo, hi, rng.choice(keys, len(keys) // 2, replace=False))[2] for _ in range(20)]
                row = {"pair": lab, "band": band, "world": w, "box_level": lev, "box_annual": ann, "box_lasting": last,
                       "box_lasting_se": np.nanstd(bs) / np.sqrt(2)}
                if w != "real":
                    rl, ra, rlast = pair_stats(d, A, B, lo, hi)
                    row.update({"rating_level": rl, "rating_lasting": rlast})
                rows.append(row)
            print(lab, band, flush=True)
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/pd_restart/pair_corr.csv"), index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 300)
    v = T.pivot_table(index=["pair", "band"], columns="world", values=["box_lasting", "rating_lasting"])
    v[("se", "real")] = T[T.world == "real"].set_index(["pair", "band"]).box_lasting_se
    print(v.round(2).to_string())
    print(T.pivot_table(index=["pair", "band"], columns="world", values=["box_level", "box_annual"]).round(2).to_string())


if __name__ == "__main__":
    main()
