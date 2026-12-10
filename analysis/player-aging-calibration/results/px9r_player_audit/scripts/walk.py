"""Season-by-season walkthrough of one league, as a player would look at it.
usage: walk.py ARM START SEED [kind] [names...]"""
import sys
import pandas as pd
from lib import find, load, player_seasons, team_names, champions

arm, start, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
kind = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4] in ("real", "fd", "shared") else None
d = load(find(arm, start, seed, kind))
df = player_seasons(d)
tn = team_names(d)
ch = champions(d)
aw = {a["season"]: a for a in d["awards"]}
pd.set_option("display.width", 250)
for season in sorted(df.season.unique()):
    if season >= start + d["years"]:
        continue
    s = df[(df.season == season) & (df.gp > 0)]
    a = aw.get(season, {})
    mvp = a.get("mvp", {})
    roy = a.get("roy", {})
    top = s.sort_values("ovr", ascending=False).head(12)
    n70 = (s.ovr >= 70).sum(); n60 = (s.ovr >= 60).sum()
    print(f"\n=== {season}  champ {tn.get(ch.get(season))}  MVP {mvp.get('name')} ({mvp.get('pts', 0):.1f}p)  ROY {roy.get('name')}  "
          f"#ovr>=70 {n70}  >=60 {n60}  league ppg-leader {s.sort_values('ppg', ascending=False).iloc[0]['name']} {s.ppg.max():.1f}")
    print("  top ovr: " + "; ".join(f"{r['name']}({r.age},{r.ovr}/{r.pot},{tn.get(r.tid)},{r.ppg:.0f}p {r.bpm:+.1f})" for _, r in top.iterrows()))
    # youngest good players
    yg = s[(s.age <= 22)].sort_values("ovr", ascending=False).head(6)
    print("  best <=22: " + "; ".join(f"{r['name']}({r.age},{r.ovr}/{r.pot},{r.mpg:.0f}m {r.ppg:.0f}p)" for _, r in yg.iterrows()))
    og = s[(s.age >= 34)].sort_values("ovr", ascending=False).head(6)
    print("  best >=34: " + "; ".join(f"{r['name']}({r.age},{r.ovr},{r.mpg:.0f}m {r.ppg:.0f}p)" for _, r in og.iterrows()))
