"""Growth round 6, study 65: what a player managing a team sees (native leagues, all players, healthy offseasons).

 visible yearly OVR change of young players (age 19-24 at t, r0[t+1] - r1[t]): mean, sd, P(>= +5), P(<= -2);
 veterans (31-35): mean, P(<= -5);
 POT reliability: players 19-21 at season s, OVR at age 27-28 (if still in the league) vs POT shown at s:
   share reaching POT, median OVR - POT;
 Late bloomers: share of players with OVR < 50 at 21 who reach >= 60 by 26 (in the window).
Output: results/g6/experience.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARMS = os.environ.get("ARMS", "OLD,PD8,PD9,PD9A,PD9C,PD9R").split(",")


def main():
    P = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    P = P[P.arm.isin(ARMS)].sort_values(["arm", "start", "seed", "pid", "season"])
    rows = []
    for (arm, start, seed), d in P.groupby(["arm", "start", "seed"]):
        nx = d.groupby("pid").shift(-1)
        ok = nx.season == d.season + 1
        dv = (nx.ovr0 - d.ovr1)[ok]
        age = d.age[ok]
        y = dv[age.between(19, 24)]
        v = dv[age.between(31, 35)]
        rec = {"arm": arm, "start": start, "seed": seed, "young_mean": y.mean(), "young_sd": y.std(),
               "young_p5up": (y >= 5).mean(), "young_p2down": (y <= -2).mean(), "vet_mean": v.mean(),
               "vet_p5down": (v <= -5).mean()}
        # POT reliability
        a = d[d.age.between(19, 21)][["pid", "age", "pot0", "season"]]
        b = d[d.age.between(27, 28)].groupby("pid").ovr0.max()
        j = a.drop_duplicates("pid").join(b, on="pid", how="inner")
        rec["pot_reach"] = (j.ovr0 >= j.pot0).mean() if len(j) else np.nan
        rec["pot_med_gap"] = (j.ovr0 - j.pot0).median() if len(j) else np.nan
        rec["pot_n"] = len(j)
        lo = d[(d.age == 21) & (d.ovr0 < 50)].pid.unique()
        later = d[d.pid.isin(lo) & d.age.between(22, 26)].groupby("pid").ovr0.max()
        rec["late_bloom_60"] = (later >= 60).mean() if len(later) else np.nan
        rec["late_bloom_55"] = (later >= 55).mean() if len(later) else np.nan
        rows.append(rec)
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/experience.csv"), index=False)
    pd.set_option("display.width", 220)
    print(T.groupby("arm").mean(numeric_only=True).drop(columns=["start", "seed"]).reindex(ARMS).round(3).to_string())


if __name__ == "__main__":
    main()
