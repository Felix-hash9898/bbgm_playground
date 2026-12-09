"""Growth round 8, study 33: is the young upper tail short?  Same real players, simulated vs real five-season peak BPM.

usage: 733_g7_young_tail.py REPLAY_DIR OUT_CSV ARM [ARM ...]
REPLAY_DIR holds study 714's per-arm five_season_careers.csv (opening-roster players matched to their real careers).
For opening-roster players aged 19-21 and 22-23: share whose five-season peak BPM reaches 4 / 6 / 8 / 10, the 90th and
97th percentiles, and the correlation of simulated with real peak.  Then, for each real player whose real peak is 7+,
the share of seeds in which the simulated player also reaches 7 and 5.
"""
import sys
from pathlib import Path

import pandas as pd

rep, out, arms = Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
t = pd.concat([pd.read_csv(rep / a / "five_season_careers.csv", low_memory=False) for a in arms])
y = t[(t.cohort == "opening_roster") & (t.age <= 23) & t.nba_matched.astype(bool)]
rows = []
for lo, hi in ((19, 21), (22, 23)):
    s = y[(y.age >= lo) & (y.age <= hi)]
    real = s[s.arm == arms[0]].drop_duplicates(["slug", "start"]).nba_peak_bpm.dropna()
    for who, v in [("NBA", real)] + [(a, s[s.arm == a].peak_bpm.dropna()) for a in arms]:
        r = {"band": f"{lo}-{hi}", "arm": who, "n": len(v), "q90": v.quantile(.9), "q97": v.quantile(.97)}
        r.update({f"ge{x}": (v >= x).mean() for x in (4, 6, 8, 10)})
        if who != "NBA":
            g = s[s.arm == who].dropna(subset=["peak_bpm", "nba_peak_bpm"])
            r["corr_with_real"] = g.peak_bpm.corr(g.nba_peak_bpm)
        rows.append(r)
res = pd.DataFrame(rows)
res.to_csv(out, index=False)
pd.set_option("display.width", 200)
print(res.round(3).to_string(index=False))
top = y[y.nba_peak_bpm >= 7]
print("\nreal five-season peak 7+: share of seeds reaching 7 / 5, median simulated peak")
print(top.groupby(["name", "arm"]).peak_bpm.agg(
    lambda v: f"{(v >= 7).mean():.2f}/{(v >= 5).mean():.2f} med {v.median():.1f}").unstack().to_string())
