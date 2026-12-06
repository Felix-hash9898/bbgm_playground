"""PD restart, study 4: how much each ability-related production rate really changes, in units of the between-player
spread (NBA 1998-2025, both seasons >= 800 minutes).

Each rate is a share of opportunities with approximately binomial sampling noise:
  ft  ft/fta; 3p tp/tpa; drb% drb/opp; orb% orb/opp; ast% ast/opp; tov% tov/(fga + .44 fta + tov);
  stl% stl/opp; blk% blk/opp   (opp recovered as count / rate for the Basketball-Reference percentages).
For each, by age band: the mean true change per year, and the lasting (slope in horizon h) and season-specific
(intercept / 2) sd, divided by the between-player sd of the true level among regulars (observed sd with the noise
variance removed). The ratio is unitless, so it can be compared with the spread of ratings without any fitted rating:
lasting rating sd ~ ratio x between-player rating sd, when the GameSim map from rating to rate is roughly linear.
Production rates also move with role, team and teammates; this is an upper bound for the ability change, tightest for
ft (no role effect) and weakest for ast% and tov% (usage-driven).
Output: results/pd_restart/rate_plasticity.csv
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results/pd_restart")
BANDS = [(19, 23, "<=23"), (24, 27, "24-27"), (28, 31, "28-31"), (32, 40, "32+")]


def load():
    d = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    d = d[(d.season >= 1998) & (d["min"] >= 800)].copy()
    out = {}
    def add(name, num, den):
        out[name] = (num, den)
    add("ft", d.ft, d.fta)
    add("3p", d.tp, d.tpa)
    for k, pct in [("drb", "drbp"), ("orb", "orbp"), ("ast", "astp"), ("stl", "stlp"), ("blk", "blkp")]:
        add(k + "%", d[k], d[k] / (d[pct] / 100))
    add("tov%", d.tov, d.fga + .44 * d.fta + d.tov)
    cols = {"slug": d.slug, "season": d.season, "age": d.age, "split": d.split}
    for k, (num, den) in out.items():
        den = den.where(den >= 30)
        p = num / den
        cols["p_" + k] = p
        cols["nv_" + k] = p.clip(1e-4, 1 - 1e-4) * (1 - p.clip(1e-4, 1 - 1e-4)) / den
    return pd.DataFrame(cols), list(out)


def main():
    d, stats = load()
    a = d.set_index(["slug", "season"])
    rows = []
    for k in stats:
        x = d[d["p_" + k].notna()]
        between = x["p_" + k].var() - x["nv_" + k].mean()
        H = []
        for h in range(1, 6):
            b = d.assign(season=d.season - h).set_index(["slug", "season"])
            j = a.join(b, rsuffix="2", how="inner").reset_index()
            j = j[j["p_" + k].notna() & j["p_" + k + "2"].notna()]
            j["dv"] = j["p_" + k + "2"] - j["p_" + k]
            j["nvp"] = j["nv_" + k] + j["nv_" + k + "2"]
            for lo, hi, nm in BANDS + [(19, 40, "all")]:
                y = j[j.age.between(lo, hi)]
                if len(y) < 100:
                    continue
                H.append({"band": nm, "h": h, "n": len(y), "mean": y.dv.mean(), "var": y.dv.var() - y.nvp.mean()})
        H = pd.DataFrame(H)
        for nm, y in H.groupby("band"):
            if len(y) < 4:
                continue
            A = np.c_[np.ones(len(y)), y.h]
            ac, bc = np.linalg.lstsq(A * np.sqrt(y.n.to_numpy())[:, None], y["var"] * np.sqrt(y.n), rcond=None)[0]
            m1 = y[y.h == 1]
            rows.append({"stat": k, "band": nm, "n_h1": int(m1.n.iloc[0]), "between_sd": np.sqrt(between),
                         "mean_change_per_sd": float(m1["mean"].iloc[0]) / np.sqrt(between),
                         "lasting_sd_ratio": np.sqrt(max(bc, 0)) / np.sqrt(between),
                         "seasonal_sd_ratio": np.sqrt(max(ac / 2, 0)) / np.sqrt(between),
                         "one_year_true_sd_ratio": np.sqrt(max(float(m1["var"].iloc[0]), 0)) / np.sqrt(between)})
    R = pd.DataFrame(rows)
    R.to_csv(os.path.join(OUT, "rate_plasticity.csv"), index=False)
    pd.set_option("display.width", 250)
    print(R.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
