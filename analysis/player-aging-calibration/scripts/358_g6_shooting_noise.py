"""Growth round 6, study 58: true year-to-year change of shooting touch (FT%, 3P%), binomial noise removed.

For consecutive-season pairs h = 1..4 of the same player with >= NA attempts in both seasons:
  true Var(Delta_h) = Var(p_{t+h} - p_t) - mean(p(1-p)/n_t + p(1-p)/n_{t+h})
(league-season mean removed first, so era drift drops out).  Real NBA 1985-2025 vs sim arms (same rule).
In the sim the binomial model is also how makes are drawn, so the same correction applies.  Random walk: true
variance grows linearly in h (slope = annual innovation variance); mean reversion: concave.
Converted to rating points with the sim's own cross-sectional slope of FT% (3P%) on the ft (tp) rating.
Output: results/g6/shooting_noise.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = {"ft": ("ft", "fta", 80), "tp": ("tp", "tpa", 100)}


def pairs(d, key, made, att, na, bands):
    d = d[d[att] >= na].copy()
    d["p"] = d[made] / d[att]
    d["p"] = d.p - d.groupby("season_key").p.transform("mean")
    d["nv"] = (d.p + d.groupby("season_key")[made].transform("sum") / d.groupby("season_key")[att].transform("sum")).clip(0.01, .99)
    d["nv"] = d.nv * (1 - d.nv) / d[att]
    a = d.set_index([key, "season"])[["p", "nv", "age"]]
    out = []
    for h in range(1, 5):
        b = a.copy(); b.index = pd.MultiIndex.from_arrays([b.index.get_level_values(0), b.index.get_level_values(1) - h])
        j = a.join(b, rsuffix="_h", how="inner")
        for name, lo, hi in bands:
            x = j[j.age.between(lo, hi)]
            dv = (x.p_h - x.p)
            out.append({"band": name, "h": h, "n": len(x), "raw_var": dv.var(), "noise": (x.nv + x.nv_h).mean(),
                        "true_var": dv.var() - (x.nv + x.nv_h).mean()})
    return pd.DataFrame(out)


def main():
    bands = [("<=24", 19, 24), ("25-30", 25, 30), ("31+", 31, 40)]
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1985].copy(); r["season_key"] = r.season
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    s["season_key"] = s.run + s.arm + s.start.astype(str) + s.seed.astype(str) + "_" + s.season.astype(str)
    s["key"] = s.start.astype(str) + "_" + s.seed.astype(str) + "_" + s.pid.astype(str)
    rows = []
    for sk, (made, att, na) in SPEC.items():
        T = pairs(r, "slug", made, att, na, bands); T["world"] = "real"; T["skill"] = sk; rows.append(T)
        for arm in sorted(s.arm.unique()):
            x = s[s.arm == arm]
            T = pairs(x, "key", made, att, na, bands); T["world"] = arm; T["skill"] = sk; rows.append(T)
            # sim slope pct per rating point (cross-section, regulars)
            y = x[x[att] >= na]
            b = np.polyfit(y["r0_" + sk], y[made] / y[att], 1)[0]
            rows.append(pd.DataFrame([{"world": arm, "skill": sk, "band": "slope_pct_per_point", "h": 0, "true_var": b}]))
    T = pd.concat(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/shooting_noise.csv"), index=False)
    pd.set_option("display.width", 200)
    v = T[T.h > 0].pivot_table(index=["skill", "band", "h"], columns="world", values="true_var")
    print("true variance of the change (pct^2 x 1e4), noise removed"); print((v * 1e4).round(2).to_string())
    sl = T[T.band == "slope_pct_per_point"].set_index(["skill", "world"]).true_var
    print("sim cross-sectional slope pct per rating point:", sl.round(4).to_dict())
    for sk in SPEC:
        for band in ["<=24", "25-30", "31+"]:
            q = v.loc[(sk, band)]
            inc = {w: np.polyfit(q.index, q[w], 1)[0] for w in q.columns}
            b = sl[(sk, "PD8")]
            print(f"{sk} {band}: annual true innovation sd (pct): " + ", ".join(f"{w} {np.sqrt(max(i, 0)) * 100:.2f}" for w, i in inc.items())
                  + f"  -> in rating points (PD8 slope): real {np.sqrt(max(inc['real'], 0)) / b:.2f}, PD8 {np.sqrt(max(inc['PD8'], 0)) / b:.2f}")


if __name__ == "__main__":
    main()
