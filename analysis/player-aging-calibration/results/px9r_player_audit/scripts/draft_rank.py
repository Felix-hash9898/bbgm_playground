import pandas as pd, numpy as np, sys
pd.set_option("display.width", 250)
tag = sys.argv[1]; yr = int(sys.argv[2])
P = pd.read_pickle(f"data/pool_{tag}.pkl")
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
N["lg"] = "NBA"; N["pid"] = N.slug
def add_rank(df):
    q = df[(df.gp >= 40) & (df.mpg >= 15)].copy()
    q["val"] = q.bpm * q["min"] / 2000  # minutes-weighted value
    q["rk"] = q.groupby(["lg", "season"]).val.rank(ascending=False)
    teams = q.groupby(["lg", "season"]).tid.nunique() if "tid" in q else None
    return df.merge(q[["lg", "pid", "season", "rk"]], on=["lg", "pid", "season"], how="left")
N["tid"] = N.last_team
P = add_rank(P); N = add_rank(N[(N.season >= 1995)])
bands = [0, 3, 10, 20, 30, 60, 999]; labels = ["1-3", "4-10", "11-20", "21-30", "2nd", "undrafted"]
def summ(df, last, name, dmin, dmax):
    df = df.copy()
    df["overall"] = np.where(df.draftRound >= 1, (df.draftRound - 1) * 30 + df.draftPick, 99)
    d = df[(df.draftYear >= dmin) & (df.draftYear + yr <= last)]
    pl = d.groupby(["lg", "pid"]).agg(draftYear=("draftYear", "first"), overall=("overall", "first")).reset_index()
    f = d[d.season == d.draftYear + yr][["lg", "pid", "rk"]]
    m = pl.merge(f, on=["lg", "pid"], how="left")
    m["band"] = pd.cut(m.overall, bands, labels=labels)
    g = m.groupby("band", observed=True)
    return pd.DataFrame({"n": g.size(), "top15": g.rk.apply(lambda x: (x <= 15).mean()),
                         "top50": g.rk.apply(lambda x: (x <= 50).mean()), "top120": g.rk.apply(lambda x: (x <= 120).mean())}).assign(src=name)
out = [summ(N, 2025, "NBA", 1995, 2025)]
for arm in ["OLD", "PX8k", "PX9r"]:
    d = P[P.arm == arm]
    parts = [summ(g, g.start.iloc[0] + g.years.iloc[0] - 1, arm, g.start.iloc[0], 9999) for _, g in d.groupby("lg")]
    s = pd.concat(parts).reset_index()
    agg = s.assign(**{c: s[c] * s.n for c in ["top15", "top50", "top120"]}).groupby("band", observed=True)[["n", "top15", "top50", "top120"]].sum()
    for c in ["top15", "top50", "top120"]: agg[c] = agg[c] / agg.n
    out.append(agg.assign(src=arm))
r = pd.concat(out).reset_index().set_index(["band", "src"]).sort_index()
print(f"Share of draftees ranked (by BPM*min) in league top15/top50/top120 in season draftYear+{yr}")
print(r.round(3).to_string())
