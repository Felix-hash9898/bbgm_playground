"""Compare arms on one start/seed: league ovr level by season, star careers.
usage: compare.py START SEED kind names..."""
import sys
import pandas as pd
from lib import find, load, player_seasons

start, seed, kind = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
names = sys.argv[4:]
arms = ["OLD", "PX8k", "PX9r"]
pd.set_option("display.width", 250)
dfs = {}
for a in arms:
    try:
        dfs[a] = player_seasons(load(find(a, start, seed, None if kind == "any" else kind)))
    except AssertionError as e:
        print("missing", a, e)
print("season | " + " | ".join(f"{a}: n70 n60 top10 top50 age(top20)" for a in dfs))
for season in sorted(next(iter(dfs.values())).season.unique()):
    parts = []
    for a, df in dfs.items():
        s = df[(df.season == season) & (df.gp > 0)]
        if len(s) == 0:
            continue
        o = s.ovr.sort_values(ascending=False)
        t20 = s.sort_values("ovr", ascending=False).head(20)
        parts.append(f"{a}: {(o>=70).sum():3d} {(o>=60).sum():3d} {o.head(10).mean():5.1f} {o.head(50).mean():5.1f} {t20.age.mean():4.1f}")
    print(season, " | ".join(parts))
for n in names:
    print(f"\n-- {n}: age ovr(mpg ppg bpm)")
    for a, df in dfs.items():
        s = df[df.name == n]
        print(f"  {a:5s} " + " ".join(f"{r.age}:{r.ovr}" + (f"({r.mpg:.0f})" if r.gp > 0 else "(-)") for _, r in s.iterrows()))
