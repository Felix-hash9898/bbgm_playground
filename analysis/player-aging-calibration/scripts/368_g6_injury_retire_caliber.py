"""Growth round 6, study 68: injury and retirement under one caliber across arms (the modules are frozen, so any
difference is a downstream effect of growth, and the growth comparisons must not be driven by them).

Per arm (mean over the 6 cells), player-seasons with min > 0:
  injury: games missed per player-season, share of seasons with any in-season rating drop (r1 < r0 in OVR),
          mean in-season OVR drop when injured;
  growth with and without the injury drop: offseason change r0[t+1] - r1[t] (the growth rule only) vs the full
          season-to-season change r0[t+1] - r0[t] (growth + in-season injury loss), young (19-24) and 31-35;
  exits: share of players aged 31-35 at t who are absent at t+1 (retired or out of the league), and median
          retirement age of all retirements inside the window;
  failure sample: among real draftees of the window, share never regular (>= 1000 min) by k = 3 (kept in all cohorts).
Output: results/g6/injury_retire_caliber.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    P = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet")).sort_values(["arm", "start", "seed", "pid", "season"])
    rows = []
    for (arm, start, seed), d in P.groupby(["arm", "start", "seed"]):
        on = d[d["min"] > 0]
        nx = d.groupby("pid").shift(-1)
        ok = nx.season == d.season + 1
        off = (nx.ovr0 - d.ovr1)[ok]
        full = (nx.ovr0 - d.ovr0)[ok]
        age = d.age[ok]
        y, v = age.between(19, 24), age.between(31, 35)
        a = d[d.age.between(31, 35) & (d.season < start + 9) & (d["min"] > 0)]
        nxt = set(zip(d.pid, d.season))
        gone = np.mean([(p, s + 1) not in nxt for p, s in zip(a.pid, a.season)])
        ret = d.drop_duplicates("pid")
        ret = ret[ret.retired_year.between(start + 1, start + 10)]
        dr = d[d.real & d.draft_year.between(start - 1, start + 3)]
        first = dr.groupby("pid").apply(lambda g: ((g.season - g.draft_year - 1).le(3) & (g["min"] >= 1000)).any(),
                                        include_groups=False)
        rows.append({"arm": arm, "start": start, "seed": seed,
                     "inj_games": on.inj_games.mean(), "inj_drop_share": (on.ovr1 < on.ovr0).mean(),
                     "inj_drop_mean": (on.ovr0 - on.ovr1)[on.ovr1 < on.ovr0].mean(),
                     "young_off_mean": off[y].mean(), "young_full_mean": full[y].mean(),
                     "young_off_sd": off[y].std(), "young_full_sd": full[y].std(),
                     "vet_off_mean": off[v].mean(), "vet_full_mean": full[v].mean(),
                     "exit_31_35": gone, "ret_age_med": (ret.retired_year - ret.born).median(),
                     "draftee_never_reg_k3": 1 - first.mean()})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/injury_retire_caliber.csv"), index=False)
    pd.set_option("display.width", 250)
    order = ["OLD", "PD8", "PD9", "PD9A", "PD9C", "PD9R"]
    print(T.groupby("arm").mean(numeric_only=True).drop(columns=["start", "seed"]).reindex(order).round(3).to_string())


if __name__ == "__main__":
    main()
