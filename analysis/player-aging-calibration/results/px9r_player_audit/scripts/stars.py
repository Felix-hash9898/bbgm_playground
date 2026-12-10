import pandas as pd, numpy as np, sys
pd.set_option("display.width", 250)
tag = sys.argv[1]
P = pd.read_pickle(f"data/pool_{tag}.pkl")
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
N["lg"] = "NBA"; N["pid"] = N.slug
def ranks(df):
    q = df[(df.gp >= 40) & (df.mpg >= 15)].copy()
    q["val"] = q.bpm * q["min"] / 2000
    q["rk"] = q.groupby(["lg", "season"]).val.rank(ascending=False, method="first")
    return q
def persistence(q, k=10, gap=1):
    top = q[q.rk <= k][["lg", "pid", "season", "age"]]
    nxt = q[["lg", "pid", "season", "rk"]].copy(); nxt["season"] -= gap
    m = top.merge(nxt, on=["lg", "pid", "season"], how="left")
    return (m.rk <= k).mean(), len(m)
def runs(q, k=5):
    # longest streak of consecutive top-k seasons per player
    t = q[q.rk <= k].sort_values(["lg", "pid", "season"])
    t["brk"] = (t.groupby(["lg", "pid"]).season.diff() != 1).cumsum()
    s = t.groupby(["lg", "pid", "brk"]).size()
    return s
Nq = ranks(N[(N.season >= 1990) & (N.season <= 2025)])
print("NBA 1990-2025 P(top10 -> top10 next yr) %.2f  P(top10 -> top10 in 3 yrs) %.2f" % (persistence(Nq)[0], persistence(Nq, gap=3)[0]))
s = runs(Nq); print("   top5 streak len dist:", s.value_counts().sort_index().to_dict())
print("   mean age of top10:", Nq[Nq.rk <= 10].age.mean().round(1), " share of top10 aged>=33:", (Nq[Nq.rk <= 10].age >= 33).mean().round(3), " aged>=35:", (Nq[Nq.rk <= 10].age >= 35).mean().round(3))
for arm in ["OLD", "PX8k", "PX9r"]:
    q = ranks(P[(P.arm == arm) & (P.season >= P.start + 2)])
    s = runs(q)
    print(f"{arm}: P(top10->top10 next) {persistence(q)[0]:.2f}  3yrs {persistence(q, gap=3)[0]:.2f}  mean age top10 {q[q.rk<=10].age.mean():.1f}  top10 aged>=33 {(q[q.rk<=10].age>=33).mean():.3f} >=35 {(q[q.rk<=10].age>=35).mean():.3f}")
    print("   top5 streak len dist (per run):", (s.value_counts().sort_index() / P[P.arm == arm].lg.nunique()).round(2).to_dict())
# year-to-year ovr volatility for prime-age regulars (sim only)
print("\nsd of yearly ovr change, players with mpg>=25 previous season, by age (sim, seasons>=start+1):")
for arm in ["OLD", "PX8k", "PX9r"]:
    d = P[P.arm == arm].sort_values(["lg", "pid", "season"])
    d["dovr"] = d.groupby(["lg", "pid"]).ovr.diff()
    d["pmpg"] = d.groupby(["lg", "pid"]).mpg.shift()
    d["pseason"] = d.groupby(["lg", "pid"]).season.shift()
    d = d[(d.pmpg >= 25) & (d.season - d.pseason == 1)]
    g = d.groupby(pd.cut(d.age, [18, 21, 23, 26, 29, 32, 35, 38, 45]))
    print(f"  {arm} mean:", {str(k): round(v, 2) for k, v in g.dovr.mean().items()})
    print(f"  {arm} sd  :", {str(k): round(v, 2) for k, v in g.dovr.std().items()})
